"""
Creates the database and fills it with sample data. Running it again resets everything.
All names and roll numbers are made up.
"""
import random
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

import config
from db import init_db
from planner import check_timetable, generate_timetable

DEPARTMENTS = [
    ("CSE", "Computer Science and Engineering"),
    ("ECE", "Electronics and Communication Engineering"),
    ("MEE", "Mechanical Engineering"),
]

# CSE courses are from semesters 1 and 3 of the 2023 curriculum. The rest are only examples.
COURSES = [
    ("23MAT107", "Calculus", "CSE", 1),
    ("23ENG101", "Technical Communication", "CSE", 1),
    ("23CSE101", "Computational Problem Solving", "CSE", 1),
    ("23CSE102", "Computer Hardware Essentials", "CSE", 1),
    ("23EEE104", "Introduction to Electrical and Electronics Engineering", "CSE", 1),
    ("22ADM101", "Foundations of Indian Heritage", "CSE", 1),
    ("23MAT206", "Optimization Techniques", "CSE", 3),
    ("23CSE201", "Procedural Programming using C", "CSE", 3),
    ("23CSE202", "Database Management Systems", "CSE", 3),
    ("23CSE203", "Data Structures and Algorithms", "CSE", 3),
    ("23CSE205", "Digital Electronics", "CSE", 3),
    ("ECE101", "Electronic Devices", "ECE", 1),
    ("ECE102", "Circuit Theory", "ECE", 1),
    ("ECE201", "Signals and Systems", "ECE", 3),
    ("ECE202", "Analog Circuits", "ECE", 3),
    ("ECE203", "Digital System Design", "ECE", 3),
    ("ECE204", "Electromagnetic Theory", "ECE", 3),
    ("MEE101", "Engineering Mechanics", "MEE", 1),
    ("MEE102", "Materials Science", "MEE", 1),
    ("MEE201", "Thermodynamics", "MEE", 3),
    ("MEE202", "Fluid Mechanics", "MEE", 3),
    ("MEE203", "Strength of Materials", "MEE", 3),
    ("MAT201", "Transforms and Numerical Methods", "ECE", 3),
    ("OEL301", "Introduction to Drones", "ECE", 3),
    ("OEL302", "Financial Accounting", "MEE", 3),
    ("OEL303", "Web Design", "CSE", 3),
]

COMMON = ["23MAT107", "23ENG101", "22ADM101"]
CORE = {
    ("CSE", 1): COMMON + ["23CSE101", "23CSE102", "23EEE104"],
    ("ECE", 1): COMMON + ["ECE101", "ECE102"],
    ("MEE", 1): COMMON + ["MEE101", "MEE102"],
    ("CSE", 3): ["23MAT206", "23CSE201", "23CSE202", "23CSE203", "23CSE205"],
    ("ECE", 3): ["MAT201", "ECE201", "ECE202", "ECE203", "ECE204"],
    ("MEE", 3): ["MAT201", "MEE201", "MEE202", "MEE203"],
}
ELECTIVES = ["OEL301", "OEL302", "OEL303"]
CLASS_SIZE = {"CSE": 36, "ECE": 24, "MEE": 20}

HALLS = [
    ("A101", "A Block, ground floor", 8, 6),
    ("A102", "A Block, ground floor", 8, 6),
    ("B201", "B Block, first floor", 6, 6),
    ("B202", "B Block, first floor", 6, 6),
    ("C301", "C Block, second floor", 10, 6),
]

FIRST_NAMES = ["Aarav", "Aditi", "Akash", "Ananya", "Arjun", "Bhavya", "Deepak", "Divya", "Farhan",
               "Gayathri", "Harish", "Ishita", "Karthik", "Kavya", "Lakshmi", "Manoj", "Meera",
               "Nikhil", "Nisha", "Pranav", "Priya", "Rahul", "Riya", "Rohan", "Sahana", "Sanjay",
               "Sneha", "Suresh", "Tanvi", "Varun", "Vignesh", "Yamini"]
LAST_NAMES = ["Balan", "Das", "George", "Iyer", "Joseph", "Khan", "Krishnan", "Kumar", "Menon",
              "Nair", "Pillai", "Rao", "Reddy", "Sharma", "Subramanian", "Varma"]


def next_monday(after_days):
    day = date.today() + timedelta(days=after_days)
    return day + timedelta(days=(7 - day.weekday()) % 7)


def seed(path=config.DATABASE):
    rng = random.Random(2026)       # fixed, so that everybody gets the same sample data
    db = init_db(path)
    start = next_monday(7)
    names = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]
    rng.shuffle(names)
    password = generate_password_hash(config.DEFAULT_PASSWORD)

    with db:
        db.executemany("INSERT INTO departments VALUES (?, ?)", DEPARTMENTS)
        db.executemany("INSERT INTO courses VALUES (?, ?, ?, ?)", COURSES)
        db.executemany("INSERT INTO halls VALUES (?, ?, ?, ?)", HALLS)
        db.execute("INSERT INTO settings VALUES (1, ?, ?, 10, 0)",
                   ("Odd Semester Examination", start.isoformat()))
        db.execute("INSERT INTO holidays VALUES (?, ?)",
                   ((start + timedelta(days=3)).isoformat(), "Local holiday"))
        db.execute("INSERT INTO accounts VALUES ('admin', ?, 'admin', NULL)",
                   (generate_password_hash("admin123"),))

        for (dept, semester), core in CORE.items():
            batch = 26 if semester == 1 else 25
            for number in range(1, CLASS_SIZE[dept] + 1):
                roll = f"{batch}{dept}{number:03d}"
                db.execute("INSERT INTO students VALUES (?, ?, ?, ?)",
                           (roll, names.pop(), dept, semester))
                db.execute("INSERT INTO accounts VALUES (?, ?, 'student', ?)",
                           (roll, password, roll))
                courses = [(c, "Regular") for c in core]
                if semester == 3:
                    courses.append((rng.choice(ELECTIVES), "Regular"))
                    # about one in four seniors has to write a first semester paper again
                    if rng.random() < 0.25:
                        for c in rng.sample(CORE[(dept, 1)], rng.choice([1, 1, 2])):
                            courses.append((c, "Arrear"))
                db.executemany("INSERT INTO registrations VALUES (?, ?, ?)",
                               [(roll, c, kind) for c, kind in courses])
        generate_timetable(db)
    return db


if __name__ == "__main__":
    db = seed()
    result = check_timetable(db)
    print(f"Database ready: {result['exams']} papers scheduled, {result['clashes']} clashes, "
          f"{result['same_day']} students with two exams on one day.")
    print("Exam cell login: admin / admin123")
    print("Student login:   25CSE001 / student123")
