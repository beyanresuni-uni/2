-- ============================================================
-- GRIT Gym — سكربت MySQL (جداول + علاقات + بيانات تجريبية)
-- شغّله في MySQL Workbench أو phpMyAdmin (تبويب SQL) أو: mysql -u root < grit_gym_mysql.sql
-- ============================================================
CREATE DATABASE IF NOT EXISTS grit_gym CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE grit_gym;

-- جداول نظام GRIT على MySQL (InnoDB + utf8mb4 لدعم العربية)
CREATE TABLE IF NOT EXISTS plans(
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    price INT NOT NULL,
    features TEXT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS trainers(
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    specialty VARCHAR(100),
    bio TEXT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS classes(
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    trainer VARCHAR(100) NOT NULL,
    day VARCHAR(20) NOT NULL,
    time VARCHAR(5) NOT NULL,
    capacity INT NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS members(
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    plan_id INT,
    expires VARCHAR(10),
    goal VARCHAR(20) DEFAULT 'fitness',
    password_hash VARCHAR(255),
    FOREIGN KEY (plan_id) REFERENCES plans(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS bookings(
    id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    class_id INT NOT NULL,
    UNIQUE KEY uq_booking (member_id, class_id),
    FOREIGN KEY (member_id) REFERENCES members(id),
    FOREIGN KEY (class_id) REFERENCES classes(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS sessions(
    id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    trainer_id INT NOT NULL,
    day VARCHAR(10) NOT NULL,
    time VARCHAR(5) NOT NULL,
    UNIQUE KEY uq_session (trainer_id, day, time),
    FOREIGN KEY (member_id) REFERENCES members(id),
    FOREIGN KEY (trainer_id) REFERENCES trainers(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS progress(
    id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    day VARCHAR(10) NOT NULL,
    weight DOUBLE,
    waist DOUBLE,
    chest DOUBLE,
    FOREIGN KEY (member_id) REFERENCES members(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS attendance(
    id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    day VARCHAR(10) NOT NULL,
    UNIQUE KEY uq_attendance (member_id, day),
    FOREIGN KEY (member_id) REFERENCES members(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS payments(
    id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    amount INT NOT NULL,
    period VARCHAR(20),
    card_last4 VARCHAR(4),
    day VARCHAR(10),
    FOREIGN KEY (member_id) REFERENCES members(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS ratings(
    id INT AUTO_INCREMENT PRIMARY KEY,
    member_id INT NOT NULL,
    kind VARCHAR(10) NOT NULL,
    target_id INT NOT NULL,
    stars INT NOT NULL,
    comment TEXT,
    UNIQUE KEY uq_rating (member_id, kind, target_id),
    FOREIGN KEY (member_id) REFERENCES members(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ================= بيانات تجريبية =================
INSERT INTO plans (name, price, features) VALUES
  ('أساسي', 150, 'دخول الصالة|خزانة شخصية|تقييم لياقة مجاني'),
  ('متقدم', 250, 'كل مزايا الأساسي|حصص جماعية غير محدودة|مدرب مرة شهريًا'),
  ('نخبة', 400, 'كل مزايا المتقدم|مدرب شخصي أسبوعيًا|برنامج تغذية|ساونا');
INSERT INTO trainers (name, specialty, bio) VALUES
  ('أحمد', 'كروس فيت وقوة', 'بطل إقليمي سابق، 8 سنوات خبرة في بناء القوة.'),
  ('سارة', 'يوغا ومرونة', 'مدربة معتمدة، تركّز على التوازن والتنفس.'),
  ('خالد', 'ملاكمة', 'مدرب ملاكمة للمبتدئين والمحترفين.'),
  ('ليلى', 'سبينينج وكارديو', 'تصنع حصصًا مليئة بالطاقة والإيقاع.');
INSERT INTO classes (title, trainer, day, time, capacity) VALUES
  ('كروس فيت', 'أحمد', 'السبت', '18:00', 12),
  ('يوغا', 'سارة', 'الأحد', '09:00', 15),
  ('ملاكمة', 'خالد', 'الاثنين', '19:30', 10),
  ('سبينينج', 'ليلى', 'الثلاثاء', '07:00', 20);
INSERT INTO members (name, phone, email, plan_id, expires, goal) VALUES
  ('محمد علي', '0501234567', 'mohammed@example.com', 2, '2027-01-15', 'muscle'),
  ('سارة أحمد', '0509876543', 'sara@example.com', 1, '2026-12-20', 'lose'),
  ('خالد يوسف', '0505551234', 'khaled@example.com', 3, '2027-06-01', 'fitness');
INSERT INTO payments (member_id, amount, period, card_last4, day) VALUES
  (1, 675, 'quarterly', '4242', '2026-10-17'),
  (2, 150, 'monthly', '4242', '2026-11-20'),
  (3, 3600, 'yearly', '4242', '2026-06-06');
INSERT INTO bookings (member_id, class_id) VALUES
  (1, 1),
  (1, 3),
  (2, 2),
  (3, 4);
INSERT INTO sessions (member_id, trainer_id, day, time) VALUES
  (1, 1, '2026-12-20', '10:00');
INSERT INTO attendance (member_id, day) VALUES
  (1, '2026-12-14'),
  (1, '2026-12-15'),
  (2, '2026-12-14');
INSERT INTO progress (member_id, day, weight, waist, chest) VALUES
  (1, '2026-12-01', 82.5, 90, 104),
  (1, '2026-12-15', 81.8, 89, 104.5);
INSERT INTO ratings (member_id, kind, target_id, stars, comment) VALUES
  (1, 'trainer', 1, 5, ''),
  (2, 'class', 2, 4, '');

-- ================= أمثلة استعلامات =================
-- الأعضاء مع اشتراكاتهم:
SELECT m.name, p.name AS plan, m.expires FROM members m JOIN plans p ON p.id = m.plan_id;
-- عدد المحجوزين في كل حصة:
SELECT c.title, c.capacity, COUNT(b.id) AS booked FROM classes c LEFT JOIN bookings b ON b.class_id = c.id GROUP BY c.id;
-- إجمالي الإيرادات:
SELECT SUM(amount) AS revenue FROM payments;
