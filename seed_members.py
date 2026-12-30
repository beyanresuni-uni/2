"""يضيف 15 عميلًا تجريبيًا مع اشتراكات وحجوزات بمواعيد مختلفة.

التشغيل (مرة واحدة من مجلد المشروع):  py seed_members.py
إعادة التشغيل لا تكرّر العملاء (يتم التعرّف عليهم بالبريد).
"""
import os
from datetime import date, timedelta

os.chdir(os.path.dirname(os.path.abspath(__file__)))

from werkzeug.security import generate_password_hash

import services
from database import get_db, init_db

# (الاسم، البريد، رقم الخطة 0-2، المدة، دفع قبل كم يوم، أرقام الحصص 0-3)
CLIENTS = [
    ("محمد العتيبي", "mohammed", 1, "monthly", 2, [0, 2]),
    ("نورة القحطاني", "noura", 2, "quarterly", 5, [1]),
    ("فهد الدوسري", "fahad", 0, "monthly", 8, [2]),
    ("ريم الشهري", "reem", 1, "yearly", 40, [1, 3]),
    ("عبدالله الحربي", "abdullah", 2, "monthly", 12, [0, 3]),
    ("هند المطيري", "hind", 0, "quarterly", 20, [1]),
    ("سلطان الزهراني", "sultan", 1, "monthly", 1, [2, 0]),
    ("لمى الغامدي", "lama", 2, "yearly", 75, [3, 1]),
    ("يوسف السبيعي", "yousef", 0, "monthly", 15, [0]),
    ("دانة العنزي", "dana", 1, "quarterly", 33, [3]),
    ("تركي الشمري", "turki", 1, "monthly", 25, [2]),
    ("أمل البقمي", "amal", 0, "monthly", 27, [1]),
    ("ماجد الرشيدي", "majed", 2, "quarterly", 60, [0, 2]),
    ("شهد المالكي", "shahad", 1, "monthly", 10, [1]),
    ("بدر العسيري", "bader", 0, "monthly", 3, [3]),
]

DEMO_PASSWORD = "demo12345"  # للحسابات التجريبية فقط


def seed(today=None):
    today = today or date.today()
    init_db()
    plans = services.list_plans()
    classes = sorted(services.list_classes(), key=lambda c: c["id"])
    added = 0
    for i, (name, user, plan, period, ago, picks) in enumerate(CLIENTS):
        email = user + "@example.com"
        try:
            member_id = services.register_member(name, "05000000%02d" % (i + 1), email, plans[plan]["id"], DEMO_PASSWORD)
            added += 1
        except services.ServiceError:  # مسجّل مسبقًا: نفعّل اشتراكه إن لم يكن فعّالًا
            member = services.find_member(email)
            if not member["password_hash"]:
                with get_db() as db:
                    db.execute("UPDATE members SET password_hash=? WHERE id=?",
                               (generate_password_hash(DEMO_PASSWORD), member["id"]))
            if services.is_active(member, today):
                continue
            member_id = member["id"]
        paid = today - timedelta(days=ago)
        months = services.PERIODS[period][0]
        expires = paid + timedelta(days=30 * months)
        with get_db() as db:
            db.execute("UPDATE members SET expires=? WHERE id=?", (expires.isoformat(), member_id))
            db.execute("INSERT INTO payments(member_id,amount,period,card_last4,day) VALUES(?,?,?,?,?)",
                       (member_id, services.price_for(plans[plan]["price"], period), period,
                        "0000", paid.isoformat()))
        for n in picks:
            if n < len(classes):
                try:
                    services.book_class(member_id, classes[n]["id"])
                except services.ServiceError:
                    pass  # الحصة مكتملة
    return added


if __name__ == "__main__":
    print("تمت إضافة %d عميل." % seed())
    print("إجمالي الأعضاء الآن: %d" % services.stats()["members"])
