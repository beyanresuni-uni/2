"""طبقة منطق العمل: القواعد والتحقق، بدون أي اعتماد على Flask."""
import re
import sqlite3
import unicodedata
from datetime import date, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from database import IntegrityError, get_db

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ServiceError(Exception):
    """خطأ يُعرض للمستخدم برسالة مفهومة."""


# ---------- القراءة ----------
def list_plans():
    with get_db() as db:
        rows = db.execute("SELECT * FROM plans ORDER BY price").fetchall()
    return [{**dict(r), "features": r["features"].split("|")} for r in rows]


def list_trainers():
    with get_db() as db:
        return db.execute("SELECT * FROM trainers").fetchall()


def list_classes():
    with get_db() as db:
        return db.execute(
            """SELECT c.*, COUNT(b.id) AS booked FROM classes c
               LEFT JOIN bookings b ON b.class_id = c.id GROUP BY c.id""").fetchall()


# ---------- الأعضاء ----------
def _clean_member(name, phone, email):
    """تحقق مشترك بين التسجيل وتعديل الإدارة."""
    name, phone, email = name.strip(), phone.strip(), email.strip().lower()
    if len(name) < 3:
        raise ServiceError("الاسم يجب أن يكون 3 أحرف على الأقل.")
    if not phone.isdigit() or len(phone) < 8:
        raise ServiceError("رقم الهاتف غير صحيح.")
    if not EMAIL_RE.match(email):
        raise ServiceError("البريد الإلكتروني غير صحيح.")
    return name, phone, email


def register_member(name, phone, email, plan_id, password):
    name, phone, email = _clean_member(name, phone, email)
    if len(password) < 8:
        raise ServiceError("كلمة المرور يجب أن تكون 8 أحرف على الأقل.")
    _require_plan(plan_id)
    try:
        with get_db() as db:
            return db.execute("INSERT INTO members(name,phone,email,plan_id,password_hash) VALUES(?,?,?,?,?)",
                              (name, phone, email, plan_id, generate_password_hash(password))).lastrowid
    except IntegrityError:
        raise ServiceError("هذا البريد مسجّل مسبقًا.")


def _require_plan(plan_id):
    with get_db() as db:
        if not db.execute("SELECT 1 FROM plans WHERE id=?", (plan_id,)).fetchone():
            raise ServiceError("الاشتراك غير موجود.")


def find_member(email):
    with get_db() as db:
        return db.execute("SELECT * FROM members WHERE email=?", (email.strip().lower(),)).fetchone()


def login_member(email, password):
    m = find_member(email)
    if not m or not m["password_hash"] or not check_password_hash(m["password_hash"], password):
        raise ServiceError("البريد أو كلمة المرور غير صحيحة.")
    return m


def get_member(member_id):
    with get_db() as db:
        return db.execute(
            """SELECT m.*, p.name AS plan_name, p.price FROM members m
               LEFT JOIN plans p ON p.id = m.plan_id WHERE m.id=?""", (member_id,)).fetchone()


# ---------- الحجوزات ----------
def book_class(member_id, class_id):
    require_active(member_id)
    with get_db() as db:
        cls = db.execute(
            """SELECT c.id, c.capacity, COUNT(b.id) AS booked FROM classes c
               LEFT JOIN bookings b ON b.class_id=c.id WHERE c.id=? GROUP BY c.id""",
            (class_id,)).fetchone()
        if not cls:
            raise ServiceError("الحصة غير موجودة.")
        if cls["booked"] >= cls["capacity"]:
            raise ServiceError("الحصة مكتملة العدد.")
        try:
            db.execute("INSERT INTO bookings(member_id,class_id) VALUES(?,?)", (member_id, class_id))
        except IntegrityError:
            raise ServiceError("أنت محجوز في هذه الحصة بالفعل.")


def cancel_booking(member_id, class_id):
    with get_db() as db:
        n = db.execute("DELETE FROM bookings WHERE member_id=? AND class_id=?",
                       (member_id, class_id)).rowcount
    if not n:
        raise ServiceError("لا يوجد حجز لإلغائه.")


def member_bookings(member_id):
    with get_db() as db:
        return db.execute(
            """SELECT c.* FROM bookings b JOIN classes c ON c.id=b.class_id
               WHERE b.member_id=?""", (member_id,)).fetchall()


# ---------- الإدارة ----------
def stats():
    with get_db() as db:
        one = lambda q: db.execute(q).fetchone()[0]
        return {
            "members": one("SELECT COUNT(*) FROM members"),
            "active": one("SELECT COUNT(*) FROM members WHERE expires >= '%s'" % date.today().isoformat()),
            "bookings": one("SELECT COUNT(*) FROM bookings"),
            "classes": one("SELECT COUNT(*) FROM classes"),
            "revenue": one("SELECT COALESCE(SUM(amount),0) FROM payments"),
            "today": one("SELECT COUNT(*) FROM attendance WHERE day='%s'" % date.today().isoformat()),
        }


def list_members():
    with get_db() as db:
        return db.execute(
            """SELECT m.*, p.name AS plan_name FROM members m
               LEFT JOIN plans p ON p.id=m.plan_id ORDER BY m.id DESC""").fetchall()


def add_class(title, trainer, day, time, capacity):
    if not title.strip() or not trainer.strip():
        raise ServiceError("أدخل اسم الحصة والمدرب.")
    if capacity < 1:
        raise ServiceError("السعة يجب أن تكون 1 على الأقل.")
    with get_db() as db:
        db.execute("INSERT INTO classes(title,trainer,day,time,capacity) VALUES(?,?,?,?,?)",
                   (title.strip(), trainer.strip(), day, time, capacity))


# ---------- حاسبة BMI ----------
def bmi(weight_kg, height_cm):
    if weight_kg <= 0 or height_cm <= 0:
        raise ServiceError("أدخل قيمًا صحيحة للوزن والطول.")
    value = round(weight_kg / (height_cm / 100) ** 2, 1)
    if value < 18.5:
        label = "نحافة"
    elif value < 25:
        label = "وزن طبيعي"
    elif value < 30:
        label = "زيادة وزن"
    else:
        label = "سمنة"
    return value, label


# ================= الاشتراكات والدفع الإلكتروني (محاكاة) =================
PERIODS = {"monthly": (1, 1.0, "شهري"), "quarterly": (3, 2.7, "فصلي (خصم 10%)"),
           "yearly": (12, 9.0, "سنوي (خصم 25%)")}
DAYS = ["السبت", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"]
WEEKDAY_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def price_for(plan_price, period):
    if period not in PERIODS:
        raise ServiceError("مدة الاشتراك غير صحيحة.")
    return round(plan_price * PERIODS[period][1])


def luhn_ok(number):
    digits = [int(c) for c in number][::-1]
    total = sum(digits[0::2]) + sum(sum(divmod(d * 2, 10)) for d in digits[1::2])
    return total % 10 == 0


def is_active(member, today=None):
    today = today or date.today()
    return bool(member["expires"]) and date.fromisoformat(member["expires"]) >= today


def require_active(member_id, today=None):
    if not is_active(get_member(member_id), today):
        raise ServiceError("فعّل اشتراكك أولًا من صفحة الدفع.")


def _ascii_digits(text):
    """يحوّل الأرقام العربية (٠١٢...) إلى 0123... ليقبلها التحقق."""
    return "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)


def _check_expiry(expiry, today):
    """يقبل 12/30 و1230 و12-30 و12 / 30 وأي فاصل (حتى 12ظ30 من لوحة عربية)."""
    msg = "تاريخ الانتهاء غير صحيح، اكتبه بالأرقام مثل 12/30 (غيّر لغة الكتابة إلى الإنجليزية)."
    digits = re.sub(r"\D", "", _ascii_digits(expiry))
    if len(digits) not in (3, 4):
        raise ServiceError(msg)
    month, year = int(digits[:-2]), 2000 + int(digits[-2:])
    if not 1 <= month <= 12:
        raise ServiceError(msg)
    last_day = date(year + (month == 12), month % 12 + 1, 1) - timedelta(days=1)
    if last_day < today:
        raise ServiceError("البطاقة منتهية الصلاحية.")


def pay_subscription(member_id, plan_id, period, card, expiry, cvv, today=None):
    """دفع وهمي: لا نخزّن إلا آخر 4 أرقام من البطاقة."""
    today = today or date.today()
    card = _ascii_digits(card).replace(" ", "")
    if not (card.isdigit() and 13 <= len(card) <= 19 and luhn_ok(card)):
        raise ServiceError("رقم البطاقة غير صحيح.")
    _check_expiry(expiry, today)
    cvv = _ascii_digits(cvv.strip())
    if not (cvv.isdigit() and len(cvv) in (3, 4)):
        raise ServiceError("رمز CVV غير صحيح.")
    with get_db() as db:
        plan = db.execute("SELECT * FROM plans WHERE id=?", (plan_id,)).fetchone()
        if not plan:
            raise ServiceError("الاشتراك غير موجود.")
        amount = price_for(plan["price"], period)
        m = db.execute("SELECT expires FROM members WHERE id=?", (member_id,)).fetchone()
        start = today
        if m["expires"] and date.fromisoformat(m["expires"]) > today:
            start = date.fromisoformat(m["expires"])  # تجديد مبكر يُضاف للمدة الحالية
        new_exp = (start + timedelta(days=30 * PERIODS[period][0])).isoformat()
        db.execute("UPDATE members SET plan_id=?, expires=? WHERE id=?", (plan_id, new_exp, member_id))
        db.execute("INSERT INTO payments(member_id,amount,period,card_last4,day) VALUES(?,?,?,?,?)",
                   (member_id, amount, period, card[-4:], today.isoformat()))
    return amount


# ================= الجدول الأسبوعي =================
def schedule():
    out = {d: [] for d in DAYS}
    for c in sorted(list_classes(), key=lambda c: c["time"]):
        out.setdefault(c["day"], []).append(c)
    return out


# ================= المدربون الشخصيون =================
SESSION_HOURS = ["%02d:00" % h for h in range(8, 21)]


def book_session(member_id, trainer_id, day, time, today=None):
    require_active(member_id, today)
    today = today or date.today()
    try:
        d = date.fromisoformat(day)
    except ValueError:
        raise ServiceError("التاريخ غير صحيح.")
    if d < today:
        raise ServiceError("لا يمكن الحجز في تاريخ سابق.")
    if time not in SESSION_HOURS:
        raise ServiceError("الوقت غير متاح.")
    with get_db() as db:
        if not db.execute("SELECT 1 FROM trainers WHERE id=?", (trainer_id,)).fetchone():
            raise ServiceError("المدرب غير موجود.")
    try:
        with get_db() as db:
            db.execute("INSERT INTO sessions(member_id,trainer_id,day,time) VALUES(?,?,?,?)",
                       (member_id, trainer_id, day, time))
    except IntegrityError:
        raise ServiceError("المدرب محجوز في هذا الوقت، اختر وقتًا آخر.")


def member_sessions(member_id):
    with get_db() as db:
        return db.execute(
            """SELECT s.*, t.name AS trainer FROM sessions s JOIN trainers t ON t.id=s.trainer_id
               WHERE s.member_id=? ORDER BY s.day, s.time""", (member_id,)).fetchall()


# ================= تتبع التقدم =================
def add_progress(member_id, weight, waist, chest, today=None):
    if weight <= 0 or waist <= 0 or chest <= 0:
        raise ServiceError("أدخل قيمًا صحيحة أكبر من صفر.")
    with get_db() as db:
        db.execute("INSERT INTO progress(member_id,day,weight,waist,chest) VALUES(?,?,?,?,?)",
                   (member_id, (today or date.today()).isoformat(), weight, waist, chest))


def list_progress(member_id):
    with get_db() as db:
        return db.execute("SELECT * FROM progress WHERE member_id=? ORDER BY day DESC, id DESC",
                          (member_id,)).fetchall()


# ================= الخطط التدريبية والغذائية (قائمة على قواعد) =================
GOALS = {"lose": "خسارة الوزن", "muscle": "بناء العضلات", "fitness": "لياقة عامة"}
WORKOUTS = {
    "lose": ["السبت: كارديو 40 دقيقة", "الاثنين: تمارين جسم كامل (دوائر)",
             "الأربعاء: HIIT 25 دقيقة + تمارين بطن", "الجمعة: مشي سريع أو سباحة 45 دقيقة"],
    "muscle": ["السبت: صدر وترايسبس", "الاثنين: ظهر وبايسبس",
               "الأربعاء: أرجل وأكتاف", "الجمعة: جسم علوي + بطن"],
    "fitness": ["السبت: كارديو خفيف 30 دقيقة", "الاثنين: تمارين مقاومة للجسم كامل",
                "الأربعاء: يوغا ومرونة", "الجمعة: حصة جماعية حسب رغبتك"],
}
MEALS = {
    "lose": (-500, ["الفطور: شوفان مع حليب قليل الدسم وفاكهة", "الغداء: دجاج مشوي مع سلطة وأرز بني",
                    "العشاء: بيض أو تونة مع خضار", "خفيفة: زبادي يوناني ومكسرات"]),
    "muscle": (400, ["الفطور: 3 بيضات مع خبز كامل ومكسرات", "الغداء: لحم أو دجاج مع أرز وخضار",
                     "بعد التمرين: بروتين وموزة", "العشاء: سلمون أو دجاج مع بطاطا"]),
    "fitness": (0, ["الفطور: بيض وخبز كامل وفاكهة", "الغداء: سمك أو دجاج مع أرز وسلطة",
                    "العشاء: شوربة وخضار وبروتين خفيف", "خفيفة: فاكهة ومكسرات"]),
}


def set_goal(member_id, goal):
    if goal not in GOALS:
        raise ServiceError("هدف غير صحيح.")
    with get_db() as db:
        db.execute("UPDATE members SET goal=? WHERE id=?", (goal, member_id))


def workout_plan(goal):
    return WORKOUTS.get(goal, WORKOUTS["fitness"])


def nutrition_plan(goal, weight=None):
    """تقدير تقريبي: وزن × 33 سعرة للمحافظة، ثم تعديل حسب الهدف (ليس نصيحة طبية)."""
    delta, meals = MEALS.get(goal, MEALS["fitness"])
    return {"calories": round((weight or 70) * 33 + delta), "meals": meals}


# ================= الحضور =================
def check_in(member_id, today=None):
    require_active(member_id, today)
    try:
        with get_db() as db:
            db.execute("INSERT INTO attendance(member_id,day) VALUES(?,?)",
                       (member_id, (today or date.today()).isoformat()))
    except IntegrityError:
        raise ServiceError("سجّلت حضورك اليوم بالفعل.")


def attendance_days(member_id):
    with get_db() as db:
        return [r["day"] for r in db.execute(
            "SELECT day FROM attendance WHERE member_id=? ORDER BY day DESC", (member_id,))]


# ================= الإشعارات (تُحسب عند الطلب) =================
def notifications(member_id, today=None):
    today = today or date.today()
    today_name = WEEKDAY_AR[today.weekday()]
    tomorrow = today + timedelta(days=1)
    tomorrow_name = WEEKDAY_AR[tomorrow.weekday()]
    m, out = get_member(member_id), []
    if not m["expires"]:
        out.append("اشتراكك غير مفعّل. ادفع لتفعيله.")
    else:
        left = (date.fromisoformat(m["expires"]) - today).days
        if left < 0:
            out.append("انتهى اشتراكك. جدّده للاستمرار.")
        elif left <= 7:
            out.append("ينتهي اشتراكك خلال %d يومًا." % left)
    for c in member_bookings(member_id):
        if c["day"] == today_name:
            out.append("لديك حصة %s اليوم الساعة %s." % (c["title"], c["time"]))
        elif c["day"] == tomorrow_name:
            out.append("لديك حصة %s غدًا الساعة %s." % (c["title"], c["time"]))
    for s in member_sessions(member_id):
        if s["day"] in (today.isoformat(), tomorrow.isoformat()):
            when = "اليوم" if s["day"] == today.isoformat() else "غدًا"
            out.append("جلسة مع المدرب %s %s الساعة %s." % (s["trainer"], when, s["time"]))
    return out


# ================= التقييمات =================
def rate(member_id, kind, target_id, stars, comment=""):
    if kind not in ("trainer", "class"):
        raise ServiceError("نوع التقييم غير صحيح.")
    if not 1 <= stars <= 5:
        raise ServiceError("التقييم من 1 إلى 5.")
    if kind == "class" and target_id not in {c["id"] for c in member_bookings(member_id)}:
        raise ServiceError("يمكنك تقييم الحصص التي حجزتها فقط.")
    with get_db() as db:
        db.execute("INSERT OR REPLACE INTO ratings(member_id,kind,target_id,stars,comment) VALUES(?,?,?,?,?)",
                   (member_id, kind, target_id, stars, comment.strip()))


def ratings_summary(kind):
    with get_db() as db:
        rows = db.execute("SELECT target_id, AVG(stars) a, COUNT(*) n FROM ratings WHERE kind=? GROUP BY target_id",
                          (kind,)).fetchall()
    return {r["target_id"]: (round(r["a"], 1), r["n"]) for r in rows}


# ================= لوحة الإدارة =================
def member_status(member, today=None):
    if not member["expires"]:
        return "غير مفعّل"
    return "فعّال" if is_active(member, today) else "منتهي"


def _pct(rows):
    rows = [dict(r) for r in rows]
    top = max([r["value"] for r in rows] or [1]) or 1
    for r in rows:
        r["pct"] = round(r["value"] / top * 100)
    return rows


def admin_dashboard(today=None):
    today = today or date.today()
    day_name = WEEKDAY_AR[today.weekday()]
    with get_db() as db:
        one = lambda q, a=(): db.execute(q, a).fetchone()[0]
        stats = {
            "members": one("SELECT COUNT(*) FROM members"),
            "active": one("SELECT COUNT(*) FROM members WHERE expires >= ?", (today.isoformat(),)),
            "trainers": one("SELECT COUNT(*) FROM trainers"),
            "bookings_today": one("""SELECT COUNT(*) FROM bookings b JOIN classes c ON c.id=b.class_id
                                     WHERE c.day=?""", (day_name,)),
        }
        by_plan = db.execute("""SELECT p.name label, COUNT(m.id) value FROM plans p
                                LEFT JOIN members m ON m.plan_id=p.id GROUP BY p.id ORDER BY p.price""").fetchall()
        by_class = db.execute("""SELECT c.title label, COUNT(b.id) value FROM classes c
                                 LEFT JOIN bookings b ON b.class_id=c.id GROUP BY c.id""").fetchall()
    return {"stats": stats, "plan_chart": _pct(by_plan), "class_chart": _pct(by_class), "day_name": day_name}


def update_member(member_id, name, phone, email, plan_id):
    name, phone, email = _clean_member(name, phone, email)
    _require_plan(plan_id)
    try:
        with get_db() as db:
            n = db.execute("UPDATE members SET name=?, phone=?, email=?, plan_id=? WHERE id=?",
                           (name, phone, email, plan_id, member_id)).rowcount
    except IntegrityError:
        raise ServiceError("هذا البريد مستخدم لعضو آخر.")
    if not n:
        raise ServiceError("العضو غير موجود.")


def delete_member(member_id):
    with get_db() as db:
        for table in ("bookings", "sessions", "progress", "attendance", "payments", "ratings"):
            db.execute("DELETE FROM %s WHERE member_id=?" % table, (member_id,))
        if not db.execute("DELETE FROM members WHERE id=?", (member_id,)).rowcount:
            raise ServiceError("العضو غير موجود.")


def update_class(class_id, title, trainer, day, time, capacity):
    if not title.strip() or not trainer.strip():
        raise ServiceError("أدخل اسم النشاط والمدرب.")
    with get_db() as db:
        booked = db.execute("SELECT COUNT(*) FROM bookings WHERE class_id=?", (class_id,)).fetchone()[0]
        if capacity < max(1, booked):
            raise ServiceError("السعة لا يمكن أن تقل عن عدد المحجوزين الحاليين (%d)." % booked)
        db.execute("UPDATE classes SET title=?, trainer=?, day=?, time=?, capacity=? WHERE id=?",
                   (title.strip(), trainer.strip(), day, time, capacity, class_id))


def delete_class(class_id):
    with get_db() as db:
        db.execute("DELETE FROM bookings WHERE class_id=?", (class_id,))
        db.execute("DELETE FROM ratings WHERE kind='class' AND target_id=?", (class_id,))
        if not db.execute("DELETE FROM classes WHERE id=?", (class_id,)).rowcount:
            raise ServiceError("النشاط غير موجود.")


def all_bookings():
    with get_db() as db:
        return db.execute(
            """SELECT m.id AS member_id, m.name, m.email, c.id AS class_id, c.title, c.day, c.time
               FROM bookings b JOIN members m ON m.id=b.member_id JOIN classes c ON c.id=b.class_id
               ORDER BY c.day, c.time""").fetchall()


def subscriptions_overview():
    with get_db() as db:
        plans = db.execute("""SELECT p.*, COUNT(m.id) AS members FROM plans p
                              LEFT JOIN members m ON m.plan_id=p.id GROUP BY p.id ORDER BY p.price""").fetchall()
    return [{**dict(p), "features": p["features"].split("|")} for p in plans]
