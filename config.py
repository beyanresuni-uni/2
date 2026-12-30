"""إعدادات قاعدة البيانات. لاستخدام MySQL غيّر USE_MYSQL إلى True ثم شغّل المشروع."""
import os

# False = SQLite (ملف gym.db بدون تثبيت أي شيء)  |  True = MySQL
USE_MYSQL = False   # <<< غيّرها إلى True لاستخدام MySQL
if os.environ.get("GYM_USE_MYSQL"):
    USE_MYSQL = os.environ["GYM_USE_MYSQL"] == "1"

# إعدادات XAMPP الافتراضية: المستخدم root وبدون كلمة مرور
MYSQL = dict(
    host=os.environ.get("GYM_MYSQL_HOST", "localhost"),
    port=int(os.environ.get("GYM_MYSQL_PORT", "3306")),
    user=os.environ.get("GYM_MYSQL_USER", "root"),
    password=os.environ.get("GYM_MYSQL_PASSWORD", ""),
    database=os.environ.get("GYM_MYSQL_DB", "grit_gym"),
)
