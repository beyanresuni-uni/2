<div dir="rtl">

# 🏋️ GRIT — نظام إدارة نادي رياضي

تطبيق ويب بـ Flask لإدارة نادٍ رياضي: العضويات والاشتراكات وحجز الحصص والمدربين ومتابعة تقدّم الأعضاء، مع لوحة إدارة.

![الصفحة الرئيسية](docs/screenshots/home.png)

| لوحة الإدارة | نسخة الجوال |
|---|---|
| ![لوحة الإدارة](docs/screenshots/admin.png) | <img src="docs/screenshots/mobile.png" width="250" alt="الجوال"> |

## ✨ المزايا
- **الأعضاء:** تسجيل ودخول بكلمة مرور، حجز الحصص وإلغاؤها، جلسات شخصية، تسجيل الحضور، التقييمات، تتبع القياسات، خطة تدريب وغذاء، حاسبة BMI.
- **الدفع:** محاكاة فقط (شهري وفصلي وسنوي) ولا يُخزَّن إلا آخر 4 أرقام من البطاقة.
- **الإدارة:** إحصائيات، وإدارة الأعضاء والأنشطة والحجوزات والاشتراكات.
- **الأمان:** تجزئة كلمات المرور، حماية CSRF، استعلامات بمعاملات، وضع التطوير مغلق افتراضيًا.

## 🧱 التقنيات والبنية
Python · Flask · SQLite / MySQL · HTML / CSS / JavaScript · pytest · GitHub Actions

| الطبقة | الملفات |
|---|---|
| العرض | `app.py`، `templates/`، `static/` |
| منطق العمل | `services.py` |
| البيانات | `database.py`، `config.py` |
| الاختبارات | `tests/` |

## 🚀 التشغيل (Windows CMD)

```bat
py -m pip install -r requirements.txt
set GYM_ADMIN_PASSWORD=choose-a-strong-password
py seed_members.py
py app.py
```

الموقع: `http://127.0.0.1:5000` والإدارة: `/admin`.
`seed_members.py` اختياري، ويضيف أعضاء تجريبيين (مثل `noura@example.com`) بكلمة المرور `demo12345`.

**الاختبارات:** `py -m pytest`

**MySQL (اختياري):** شغّل MySQL ثم `set GYM_USE_MYSQL=1`. السكربت الكامل للتقرير في `grit_gym_mysql.sql`.

## 👥 فريق العمل
- ماريا الابراهيم
- بيان رسلان
- إشراف: المهندس حسن حجار

</div>
