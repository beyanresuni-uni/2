"""طبقة العرض: مسارات Flask فقط، وتستدعي الخدمات."""
import hmac
import os
import secrets
from datetime import date
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for

import services
from database import init_db
from markupsafe import Markup

app = Flask(__name__)
app.jinja_env.globals['member_status'] = services.member_status
# بدون GYM_SECRET_KEY يُولَّد مفتاح عشوائي، فتنتهي الجلسات عند إعادة التشغيل
app.secret_key = os.environ.get("GYM_SECRET_KEY") or secrets.token_hex(32)
ADMIN_PASSWORD = os.environ.get("GYM_ADMIN_PASSWORD", "")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


def csrf_field():
    token = session.setdefault("csrf", secrets.token_hex(16))
    return Markup('<input type="hidden" name="csrf" value="%s">') % token


app.jinja_env.globals["csrf_field"] = csrf_field


@app.before_request
def check_csrf():
    """يرفض أي طلب POST لا يحمل رمز الجلسة (حماية من CSRF)."""
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not sent or not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()):
            abort(400)


@app.errorhandler(400)
@app.errorhandler(404)
def error_page(e):
    return render_template("error.html", code=e.code), e.code


def trainer_photo(trainer_id):
    """يرجع رابط صورة المدرب إن وُجدت في static/trainers/<id>.jpg|png|webp وإلا None."""
    for ext in ("jpg", "jpeg", "png", "webp"):
        name = "trainers/%d.%s" % (trainer_id, ext)
        if os.path.exists(os.path.join(app.static_folder, name)):
            return url_for("static", filename=name)
    return None


app.jinja_env.globals["trainer_photo"] = trainer_photo


def member_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if "member_id" not in session:
            flash("سجّل الدخول أولًا.", "err")
            return redirect(url_for("login"))
        return f(*a, **k)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*a, **k):
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        return f(*a, **k)
    return wrapper


@app.context_processor
def inject_user():
    return {"logged_in": "member_id" in session, "is_admin": session.get("admin")}


@app.route("/")
def home():
    return render_template("index.html", plans=services.list_plans(),
                           trainers=services.list_trainers(), stats=services.stats(),
                           ratings=services.ratings_summary("trainer"))


@app.route("/classes")
def classes():
    mine = set()
    if "member_id" in session:
        mine = {c["id"] for c in services.member_bookings(session["member_id"])}
    return render_template("classes.html", classes=services.list_classes(), mine=mine,
                           ratings=services.ratings_summary("class"))


@app.route("/trainers")
def trainers():
    return render_template("trainers.html", trainers=services.list_trainers(),
                           ratings=services.ratings_summary("trainer"),
                           today=date.today().isoformat(),
                           hours=services.SESSION_HOURS)


@app.route("/join", methods=["GET", "POST"])
def join():
    if request.method == "POST":
        try:
            session["member_id"] = services.register_member(
                request.form["name"], request.form["phone"],
                request.form["email"], int(request.form["plan_id"]), request.form["password"])
            flash("تم التسجيل! ادفع لتفعيل اشتراكك.", "ok")
            return redirect(url_for("pay"))
        except (services.ServiceError, ValueError, KeyError) as e:
            flash(str(e) if isinstance(e, services.ServiceError) else "بيانات غير صحيحة.", "err")
    return render_template("join.html", plans=services.list_plans(),
                           selected=request.args.get("plan", type=int))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            member = services.login_member(request.form["email"], request.form["password"])
            session.clear()
            session["member_id"] = member["id"]
            return redirect(url_for("account"))
        except services.ServiceError as e:
            flash(str(e), "err")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/account")
@member_required
def account():
    mid = session["member_id"]
    m = services.get_member(mid)
    days = services.attendance_days(mid)
    return render_template("account.html", m=m, active=services.is_active(m),
                           bookings=services.member_bookings(mid),
                           sessions=services.member_sessions(mid),
                           notes=services.notifications(mid), visits=len(days),
                           checked=date.today().isoformat() in days)


@app.post("/book/<int:class_id>")
@member_required
def book(class_id):
    try:
        services.book_class(session["member_id"], class_id)
        flash("تم حجز مكانك في الحصة.", "ok")
    except services.ServiceError as e:
        flash(str(e), "err")
    return redirect(url_for("classes"))


@app.post("/cancel/<int:class_id>")
@member_required
def cancel(class_id):
    try:
        services.cancel_booking(session["member_id"], class_id)
        flash("تم إلغاء الحجز.", "ok")
    except services.ServiceError as e:
        flash(str(e), "err")
    return redirect(url_for("account"))


@app.route("/bmi", methods=["GET", "POST"])
def bmi():
    result = None
    if request.method == "POST":
        try:
            result = services.bmi(float(request.form["weight"]), float(request.form["height"]))
        except (services.ServiceError, ValueError):
            flash("أدخل قيمًا صحيحة للوزن والطول.", "err")
    return render_template("bmi.html", result=result)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if not ADMIN_PASSWORD:
            flash("اضبط متغير GYM_ADMIN_PASSWORD ثم أعد تشغيل الموقع.", "err")
        elif hmac.compare_digest(request.form["password"].encode(), ADMIN_PASSWORD.encode()):
            session["admin"] = True
            return redirect(url_for("admin"))
        else:
            flash("كلمة المرور خاطئة.", "err")
    return render_template("admin_login.html")


@app.route("/admin")
@admin_required
def admin():
    return render_template("admin/dashboard.html", **services.admin_dashboard())


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin", None)
    return redirect(url_for("home"))


@app.route("/admin/members")
@admin_required
def admin_members():
    return render_template("admin/members.html", members=services.list_members(), plans=services.list_plans())


@app.post("/admin/members/add")
@admin_required
def admin_member_add():
    f = request.form
    return _run(lambda: services.register_member(f["name"], f["phone"], f["email"], int(f["plan_id"]), f["password"]),
                "تمت إضافة العضو.", "admin_members")


@app.post("/admin/members/<int:member_id>/edit")
@admin_required
def admin_member_edit(member_id):
    f = request.form
    return _run(lambda: services.update_member(member_id, f["name"], f["phone"], f["email"], int(f["plan_id"])),
                "تم حفظ التعديلات.", "admin_members")


@app.post("/admin/members/<int:member_id>/delete")
@admin_required
def admin_member_delete(member_id):
    return _run(lambda: services.delete_member(member_id), "تم حذف العضو.", "admin_members")


@app.route("/admin/classes")
@admin_required
def admin_classes():
    return render_template("admin/classes.html", classes=services.list_classes(), days=services.DAYS)


@app.post("/admin/classes/add")
@admin_required
def admin_class_add():
    f = request.form
    return _run(lambda: services.add_class(f["title"], f["trainer"], f["day"], f["time"], int(f["capacity"])),
                "تمت إضافة النشاط.", "admin_classes")


@app.post("/admin/classes/<int:class_id>/edit")
@admin_required
def admin_class_edit(class_id):
    f = request.form
    return _run(lambda: services.update_class(class_id, f["title"], f["trainer"], f["day"], f["time"],
                                              int(f["capacity"])), "تم حفظ التعديلات.", "admin_classes")


@app.post("/admin/classes/<int:class_id>/delete")
@admin_required
def admin_class_delete(class_id):
    return _run(lambda: services.delete_class(class_id), "تم حذف النشاط.", "admin_classes")


@app.route("/admin/bookings")
@admin_required
def admin_bookings():
    return render_template("admin/bookings.html", bookings=services.all_bookings(), week=services.schedule())


@app.post("/admin/bookings/cancel")
@admin_required
def admin_booking_cancel():
    f = request.form
    return _run(lambda: services.cancel_booking(int(f["member_id"]), int(f["class_id"])),
                "تم إلغاء الحجز.", "admin_bookings")


@app.route("/admin/subscriptions")
@admin_required
def admin_subs():
    return render_template("admin/subscriptions.html", plans=services.subscriptions_overview(),
                           members=services.list_members())


def _run(action, ok_msg, target):
    try:
        action()
        flash(ok_msg, "ok")
    except (services.ServiceError, ValueError, KeyError) as e:
        flash(str(e) or "بيانات غير صحيحة.", "err")
    return redirect(url_for(target))


@app.route("/schedule")
def schedule():
    return render_template("schedule.html", week=services.schedule())


@app.route("/pay", methods=["GET", "POST"])
@member_required
def pay():
    if request.method == "POST":
        try:
            amount = services.pay_subscription(
                session["member_id"], int(request.form["plan_id"]), request.form["period"],
                request.form["card"], request.form["expiry"], request.form["cvv"])
            flash("تم الدفع (%d ر.س) وتفعيل اشتراكك." % amount, "ok")
            return redirect(url_for("account"))
        except (services.ServiceError, ValueError) as e:
            flash(str(e) or "بيانات غير صحيحة.", "err")
    return render_template("pay.html", plans=services.list_plans(), periods=services.PERIODS,
                           m=services.get_member(session["member_id"]))


@app.post("/checkin")
@member_required
def checkin():
    return _run(lambda: services.check_in(session["member_id"]), "تم تسجيل حضورك. بالتوفيق! 💪", "account")


@app.post("/trainers/<int:trainer_id>/book")
@member_required
def book_session(trainer_id):
    return _run(lambda: services.book_session(session["member_id"], trainer_id,
                                              request.form["day"], request.form["time"]),
                "تم حجز الجلسة.", "trainers")


@app.route("/progress", methods=["GET", "POST"])
@member_required
def progress():
    if request.method == "POST":
        try:
            services.add_progress(session["member_id"], float(request.form["weight"]),
                                  float(request.form["waist"]), float(request.form["chest"]))
            flash("تم تسجيل قياساتك.", "ok")
        except (services.ServiceError, ValueError) as e:
            flash(str(e) or "أدخل أرقامًا صحيحة.", "err")
        return redirect(url_for("progress"))
    return render_template("progress.html", rows=services.list_progress(session["member_id"]))


@app.route("/plans", methods=["GET", "POST"])
@member_required
def plans():
    mid = session["member_id"]
    if request.method == "POST":
        try:
            services.set_goal(mid, request.form["goal"])
        except services.ServiceError as e:
            flash(str(e), "err")
        return redirect(url_for("plans"))
    m = services.get_member(mid)
    rows = services.list_progress(mid)
    return render_template("plans.html", goals=services.GOALS, goal=m["goal"],
                           workout=services.workout_plan(m["goal"]),
                           food=services.nutrition_plan(m["goal"], rows[0]["weight"] if rows else None))


@app.post("/rate")
@member_required
def rate():
    back = "trainers" if request.form.get("kind") == "trainer" else "classes"
    return _run(lambda: services.rate(session["member_id"], request.form["kind"],
                                      int(request.form["target_id"]), int(request.form["stars"])),
                "شكرًا على تقييمك!", back)


if __name__ == "__main__":
    init_db()
    app.run(debug=os.environ.get("GYM_DEBUG") == "1")
