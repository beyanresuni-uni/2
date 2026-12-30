"""طبقة البيانات: SQLite + إنشاء الجداول + بيانات أولية."""
import os
import sqlite3

import config

DB_PATH = os.environ.get("GYM_DB", "gym.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS plans(id INTEGER PRIMARY KEY, name TEXT, price INTEGER, features TEXT);
CREATE TABLE IF NOT EXISTS trainers(id INTEGER PRIMARY KEY, name TEXT, specialty TEXT, bio TEXT);
CREATE TABLE IF NOT EXISTS classes(id INTEGER PRIMARY KEY, title TEXT, trainer TEXT, day TEXT, time TEXT, capacity INTEGER);
CREATE TABLE IF NOT EXISTS members(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, email TEXT UNIQUE,
    plan_id INTEGER REFERENCES plans(id), expires TEXT, goal TEXT DEFAULT 'fitness', password_hash TEXT);
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES members(id),
    class_id INTEGER REFERENCES classes(id), UNIQUE(member_id, class_id));
CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES members(id),
    trainer_id INTEGER REFERENCES trainers(id), day TEXT, time TEXT, UNIQUE(trainer_id, day, time));
CREATE TABLE IF NOT EXISTS progress(id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES members(id),
    day TEXT, weight REAL, waist REAL, chest REAL);
CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES members(id),
    day TEXT, UNIQUE(member_id, day));
CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES members(id),
    amount INTEGER, period TEXT, card_last4 TEXT, day TEXT);
CREATE TABLE IF NOT EXISTS ratings(id INTEGER PRIMARY KEY, member_id INTEGER REFERENCES members(id),
    kind TEXT, target_id INTEGER, stars INTEGER, comment TEXT, UNIQUE(member_id, kind, target_id));
"""

PLANS = [
    ("أساسي", 150, "دخول الصالة|خزانة شخصية|تقييم لياقة مجاني"),
    ("متقدم", 250, "كل مزايا الأساسي|حصص جماعية غير محدودة|مدرب مرة شهريًا"),
    ("نخبة", 400, "كل مزايا المتقدم|مدرب شخصي أسبوعيًا|برنامج تغذية|ساونا"),
]
TRAINERS = [
    ("أحمد", "كروس فيت وقوة", "بطل إقليمي سابق، 8 سنوات خبرة في بناء القوة."),
    ("سارة", "يوغا ومرونة", "مدربة معتمدة، تركّز على التوازن والتنفس."),
    ("خالد", "ملاكمة", "مدرب ملاكمة للمبتدئين والمحترفين."),
    ("ليلى", "سبينينج وكارديو", "تصنع حصصًا مليئة بالطاقة والإيقاع."),
]
CLASSES = [
    ("كروس فيت", "أحمد", "السبت", "18:00", 12),
    ("يوغا", "سارة", "الأحد", "09:00", 15),
    ("ملاكمة", "خالد", "الاثنين", "19:30", 10),
    ("سبينينج", "ليلى", "الثلاثاء", "07:00", 20),
]


try:
    import pymysql
    from pymysql.constants import CLIENT
    IntegrityError = (sqlite3.IntegrityError, pymysql.IntegrityError)
except ImportError:          # MySQL غير مستخدم أو المكتبة غير مثبّتة
    pymysql = None
    IntegrityError = (sqlite3.IntegrityError,)


class _Row(dict):
    """صف نتيجة يدعم الوصول بالاسم row["name"] وبالرقم row[0] مثل sqlite3.Row."""
    def __getitem__(self, key):
        return super().__getitem__(key) if isinstance(key, str) else list(self.values())[key]


class _Cursor:
    def __init__(self, cur):
        self._cur = cur
        self.rowcount, self.lastrowid = cur.rowcount, cur.lastrowid

    def fetchone(self):
        row = self._cur.fetchone()
        return _Row(row) if row else None

    def fetchall(self):
        return [_Row(r) for r in self._cur.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


def _translate(sql, has_args):
    """يحوّل صياغة SQLite المستخدمة في المشروع إلى MySQL: ? -> %s و INSERT OR REPLACE -> REPLACE."""
    if has_args:
        sql = sql.replace("%", "%%").replace("?", "%s")
    stripped = sql.lstrip()
    if stripped.upper().startswith("INSERT OR REPLACE"):
        sql = "REPLACE" + stripped[len("INSERT OR REPLACE"):]
    return sql


class _MySQL:
    """اتصال MySQL بنفس واجهة sqlite3 المستخدمة في الخدمات: execute / executemany / with."""
    def __init__(self, **cfg):
        self._conn = pymysql.connect(charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor,
                                     client_flag=CLIENT.FOUND_ROWS, **cfg)

    def execute(self, sql, args=()):
        cur = self._conn.cursor()
        cur.execute(_translate(sql, bool(args)), tuple(args) or None)
        return _Cursor(cur)

    def executemany(self, sql, rows):
        cur = self._conn.cursor()
        cur.executemany(_translate(sql, True), [tuple(r) for r in rows])
        return _Cursor(cur)

    def executescript(self, script):
        lines = [l for l in script.splitlines() if not l.strip().startswith("--")]
        for stmt in "\n".join(lines).split(";"):
            if stmt.strip():
                self.execute(stmt)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        (self._conn.rollback if exc_type else self._conn.commit)()
        self._conn.close()


def get_db():
    if config.USE_MYSQL:
        return _MySQL(**config.MYSQL)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _ensure_mysql_database():
    """ينشئ قاعدة البيانات نفسها (grit_gym) إن لم تكن موجودة، مع رسالة واضحة عند فشل الاتصال."""
    if pymysql is None:
        raise RuntimeError("مكتبة MySQL غير مثبّتة. نفّذ: py -m pip install -r requirements.txt")
    cfg = dict(config.MYSQL)
    name = cfg.pop("database")
    try:
        conn = pymysql.connect(charset="utf8mb4", **cfg)
    except Exception as e:
        raise RuntimeError("تعذّر الاتصال بخادم MySQL. تأكد أنه يعمل وأن بيانات الدخول في config.py صحيحة. (%s)" % e)
    with conn.cursor() as cur:
        cur.execute("CREATE DATABASE IF NOT EXISTS `%s` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci" % name)
    conn.commit()
    conn.close()


def _schema():
    if not config.USE_MYSQL:
        return SCHEMA
    with open(os.path.join(os.path.dirname(__file__), "mysql_schema.sql"), encoding="utf-8") as f:
        return f.read()


def init_db():
    if config.USE_MYSQL:
        _ensure_mysql_database()
    with get_db() as db:
        db.executescript(_schema())
        try:  # ترقية قواعد البيانات القديمة
            db.execute("SELECT password_hash FROM members LIMIT 1")
        except Exception:
            db.execute("ALTER TABLE members ADD COLUMN password_hash VARCHAR(255)")
        if not db.execute("SELECT 1 FROM plans").fetchone():
            db.executemany("INSERT INTO plans(name,price,features) VALUES(?,?,?)", PLANS)
            db.executemany("INSERT INTO classes(title,trainer,day,time,capacity) VALUES(?,?,?,?,?)", CLASSES)
        if not db.execute("SELECT 1 FROM trainers").fetchone():
            db.executemany("INSERT INTO trainers(name,specialty,bio) VALUES(?,?,?)", TRAINERS)
