-- ExamPlanner database (SQLite)
-- Created by db.init_db(). The design and normal forms are explained in docs/DATABASE.md

DROP VIEW IF EXISTS v_same_day;
DROP VIEW IF EXISTS v_timetable;
DROP VIEW IF EXISTS v_course_strength;
DROP TABLE IF EXISTS seats;
DROP TABLE IF EXISTS exams;
DROP TABLE IF EXISTS slots;
DROP TABLE IF EXISTS accounts;
DROP TABLE IF EXISTS registrations;
DROP TABLE IF EXISTS students;
DROP TABLE IF EXISTS courses;
DROP TABLE IF EXISTS departments;
DROP TABLE IF EXISTS halls;
DROP TABLE IF EXISTS holidays;
DROP TABLE IF EXISTS settings;

-- ---------- master data ----------

CREATE TABLE departments (
    dept_code   TEXT PRIMARY KEY,
    dept_name   TEXT NOT NULL UNIQUE
);

CREATE TABLE courses (
    course_code TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    dept_code   TEXT NOT NULL REFERENCES departments(dept_code),
    semester    INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8)
);

CREATE TABLE students (
    roll_no     TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    dept_code   TEXT NOT NULL REFERENCES departments(dept_code),
    semester    INTEGER NOT NULL CHECK (semester BETWEEN 1 AND 8)
);

-- many-to-many: which student writes which course
CREATE TABLE registrations (
    roll_no     TEXT NOT NULL REFERENCES students(roll_no) ON DELETE CASCADE,
    course_code TEXT NOT NULL REFERENCES courses(course_code) ON DELETE CASCADE,
    reg_type    TEXT NOT NULL DEFAULT 'Regular' CHECK (reg_type IN ('Regular', 'Arrear')),
    PRIMARY KEY (roll_no, course_code)
);

CREATE TABLE halls (
    hall_no     TEXT PRIMARY KEY,
    block       TEXT NOT NULL,
    seat_rows   INTEGER NOT NULL CHECK (seat_rows BETWEEN 1 AND 20),
    seat_cols   INTEGER NOT NULL CHECK (seat_cols BETWEEN 1 AND 12)
);

CREATE TABLE holidays (
    holiday_date TEXT PRIMARY KEY,
    reason       TEXT NOT NULL
);

-- only one row is allowed in this table
CREATE TABLE settings (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    exam_name   TEXT NOT NULL,
    start_date  TEXT NOT NULL,
    num_days    INTEGER NOT NULL CHECK (num_days BETWEEN 1 AND 30),
    published   INTEGER NOT NULL DEFAULT 0 CHECK (published IN (0, 1))
);

CREATE TABLE accounts (
    username      TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'student')),
    roll_no       TEXT UNIQUE REFERENCES students(roll_no) ON DELETE CASCADE,
    CHECK ((role = 'student') = (roll_no IS NOT NULL))
);

-- ---------- timetable and seating ----------

CREATE TABLE slots (
    slot_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    exam_date   TEXT NOT NULL,
    session     TEXT NOT NULL CHECK (session IN ('FN', 'AN')),
    UNIQUE (exam_date, session)
);

CREATE TABLE exams (
    course_code TEXT PRIMARY KEY REFERENCES courses(course_code) ON DELETE CASCADE,
    slot_id     INTEGER NOT NULL REFERENCES slots(slot_id) ON DELETE CASCADE,
    UNIQUE (course_code, slot_id)
);

-- slot_id is repeated here on purpose so that the primary key can stop two
-- students getting the same seat. The composite foreign key keeps it correct.
CREATE TABLE seats (
    slot_id     INTEGER NOT NULL,
    hall_no     TEXT NOT NULL REFERENCES halls(hall_no) ON DELETE CASCADE,
    seat_row    INTEGER NOT NULL,
    seat_col    INTEGER NOT NULL,
    roll_no     TEXT NOT NULL,
    course_code TEXT NOT NULL,
    PRIMARY KEY (slot_id, hall_no, seat_row, seat_col),
    UNIQUE (slot_id, roll_no),
    FOREIGN KEY (course_code, slot_id) REFERENCES exams(course_code, slot_id) ON DELETE CASCADE,
    FOREIGN KEY (roll_no, course_code) REFERENCES registrations(roll_no, course_code) ON DELETE CASCADE
);

CREATE INDEX idx_reg_course ON registrations(course_code);
CREATE INDEX idx_exam_slot  ON exams(slot_id);
CREATE INDEX idx_seat_roll  ON seats(roll_no);

-- ---------- views ----------

CREATE VIEW v_course_strength AS
SELECT c.course_code, c.title, c.dept_code, c.semester, COUNT(r.roll_no) AS strength
FROM courses c
LEFT JOIN registrations r ON r.course_code = c.course_code
GROUP BY c.course_code;

CREATE VIEW v_timetable AS
SELECT s.slot_id, s.exam_date, s.session,
       v.course_code, v.title, v.dept_code, v.semester, v.strength
FROM exams e
JOIN slots s ON s.slot_id = e.slot_id
JOIN v_course_strength v ON v.course_code = e.course_code;

-- students who have two exams on one day (allowed, but we try to avoid it)
CREATE VIEW v_same_day AS
SELECT r.roll_no, s.exam_date, COUNT(*) AS exams_that_day
FROM registrations r
JOIN exams e ON e.course_code = r.course_code
JOIN slots s ON s.slot_id = e.slot_id
GROUP BY r.roll_no, s.exam_date
HAVING COUNT(*) > 1;

-- ---------- triggers: the database itself refuses a clash ----------

CREATE TRIGGER trg_exam_insert_clash
BEFORE INSERT ON exams
WHEN EXISTS (
    SELECT 1
    FROM registrations mine
    JOIN registrations other ON other.roll_no = mine.roll_no
                            AND other.course_code <> mine.course_code
    JOIN exams e ON e.course_code = other.course_code
    WHERE mine.course_code = NEW.course_code AND e.slot_id = NEW.slot_id
)
BEGIN
    SELECT RAISE(ABORT, 'A student already has another exam in this slot.');
END;

CREATE TRIGGER trg_exam_move_clash
BEFORE UPDATE OF slot_id ON exams
WHEN EXISTS (
    SELECT 1
    FROM registrations mine
    JOIN registrations other ON other.roll_no = mine.roll_no
                            AND other.course_code <> mine.course_code
    JOIN exams e ON e.course_code = other.course_code
    WHERE mine.course_code = NEW.course_code AND e.slot_id = NEW.slot_id
)
BEGIN
    SELECT RAISE(ABORT, 'A student already has another exam in this slot.');
END;

CREATE TRIGGER trg_registration_clash
BEFORE INSERT ON registrations
WHEN EXISTS (
    SELECT 1
    FROM exams new_exam
    JOIN exams old_exam ON old_exam.slot_id = new_exam.slot_id
    JOIN registrations r ON r.course_code = old_exam.course_code
    WHERE new_exam.course_code = NEW.course_code
      AND r.roll_no = NEW.roll_no
      AND r.course_code <> NEW.course_code
)
BEGIN
    SELECT RAISE(ABORT, 'This course is in the same slot as another exam of the student.');
END;
