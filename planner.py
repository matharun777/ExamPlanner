"""
Connects the database with the algorithms in colouring.py, scheduler.py and seating.py.

The functions that change something do not commit on their own. They are called inside
a `with db:` block, so a change is saved completely or not at all.
"""
from datetime import date

import config
from colouring import ClashGraph
from scheduler import Slot, Timetable, working_days
from seating import Hall, plan_seating, same_paper_pairs


# ---------- reading ----------

def load_graph(db):
    """Clash graph and strength of all courses that have at least one student."""
    graph = ClashGraph()
    strength = {}
    by_student = {}
    for r in db.execute("SELECT roll_no, course_code FROM registrations"):
        by_student.setdefault(r["roll_no"], []).append(r["course_code"])
        strength[r["course_code"]] = strength.get(r["course_code"], 0) + 1
    for courses in by_student.values():
        graph.add_student(courses)
    return graph, strength


def load_halls(db):
    return [Hall(r["hall_no"], r["seat_rows"], r["seat_cols"])
            for r in db.execute("SELECT * FROM halls")]


def get_settings(db):
    return db.execute("SELECT * FROM settings WHERE id = 1").fetchone()


def exam_days(db):
    settings = get_settings(db)
    holidays = {date.fromisoformat(r["holiday_date"])
                for r in db.execute("SELECT holiday_date FROM holidays")}
    return working_days(date.fromisoformat(settings["start_date"]), settings["num_days"], holidays)


def timetable_days(db):
    """{date: {session: {"slot_id": .., "exams": [rows]}}} in date order."""
    days = {}
    # FN comes after AN in the alphabet, so DESC puts the morning first
    for s in db.execute("SELECT * FROM slots ORDER BY exam_date, session DESC"):
        days.setdefault(s["exam_date"], {})[s["session"]] = {"slot_id": s["slot_id"], "exams": []}
    for e in db.execute("SELECT * FROM v_timetable ORDER BY dept_code, course_code"):
        days[e["exam_date"]][e["session"]]["exams"].append(e)
    return days


def check_timetable(db):
    """Numbers for the check list on the dashboard."""
    def count(sql):
        return db.execute(sql).fetchone()[0]

    pairs = 0
    by_slot = {}
    for t in db.execute("SELECT * FROM seats"):
        by_slot.setdefault(t["slot_id"], []).append(
            (t["hall_no"], t["seat_row"], t["seat_col"], t["roll_no"], t["course_code"]))
    for seats in by_slot.values():
        pairs += same_paper_pairs(seats)

    return {
        "exams": count("SELECT COUNT(*) FROM exams"),
        "unscheduled": count("""
            SELECT COUNT(*) FROM v_course_strength v
            WHERE v.strength > 0
              AND NOT EXISTS (SELECT 1 FROM exams e WHERE e.course_code = v.course_code)"""),
        "clashes": count("""
            SELECT COUNT(*) FROM (
                SELECT r.roll_no FROM registrations r
                JOIN exams e ON e.course_code = r.course_code
                GROUP BY r.roll_no, e.slot_id HAVING COUNT(*) > 1)"""),
        "unseated": count("""
            SELECT COUNT(*) FROM registrations r
            JOIN exams e ON e.course_code = r.course_code
            LEFT JOIN seats t ON t.roll_no = r.roll_no AND t.course_code = r.course_code
            WHERE t.roll_no IS NULL"""),
        "same_day": count("SELECT COUNT(DISTINCT roll_no) FROM v_same_day"),
        "side_by_side": pairs,
    }


def slot_options(db, course_code):
    """For every slot: can this course move there, and if not, why?"""
    graph, strength = load_graph(db)
    graph.add_course(course_code)                   # it may have lost all its students
    needed = strength.get(course_code, 0)
    seats = sum(h.capacity for h in load_halls(db))
    in_slot = {}
    current = None
    for e in db.execute("SELECT course_code, slot_id FROM exams"):
        if e["course_code"] == course_code:
            current = e["slot_id"]
        else:
            in_slot.setdefault(e["slot_id"], []).append(e["course_code"])

    options = []
    for s in db.execute("SELECT slot_id FROM slots"):
        others = in_slot.get(s["slot_id"], [])
        common = sum(graph.common_students(course_code, other) for other in others)
        left = seats - sum(strength.get(other, 0) for other in others)
        reason = ""
        if s["slot_id"] == current:
            reason = "Current slot"
        elif common:
            reason = f"{common} student{'s' if common > 1 else ''} already busy"
        elif left < needed:
            reason = f"Only {left} seats left"
        options.append({"slot_id": s["slot_id"], "allowed": reason == "", "reason": reason})
    return options


# ---------- changing ----------

def save_seating(db, slot_ids=None):
    """Make the seating plan again for the given slots, or for all of them."""
    halls = load_halls(db)
    if slot_ids is None:
        slot_ids = [r["slot_id"] for r in db.execute("SELECT DISTINCT slot_id FROM exams")]
    for slot_id in slot_ids:
        db.execute("DELETE FROM seats WHERE slot_id = ?", (slot_id,))
        papers = {}
        for r in db.execute("""
                SELECT r.course_code, r.roll_no
                FROM registrations r JOIN exams e ON e.course_code = r.course_code
                WHERE e.slot_id = ?""", (slot_id,)):
            papers.setdefault(r["course_code"], []).append(r["roll_no"])
        db.executemany("""
            INSERT INTO seats (slot_id, hall_no, seat_row, seat_col, roll_no, course_code)
            VALUES (?, ?, ?, ?, ?, ?)""",
            [(slot_id, *seat) for seat in plan_seating(papers, halls, shift=7 * slot_id)])


def generate_timetable(db):
    """Replace the old timetable and seating plan with new ones."""
    graph, strength = load_graph(db)
    slots = [Slot(None, day, session) for day in exam_days(db) for session in config.SESSIONS]
    seats = sum(h.capacity for h in load_halls(db))
    table = Timetable(graph, strength, slots, seats)
    table.build()                               # raises NoSlotError before anything is changed

    db.execute("DELETE FROM slots")             # exams and seats are removed by ON DELETE CASCADE
    for slot in slots:
        cursor = db.execute("INSERT INTO slots (exam_date, session) VALUES (?, ?)",
                            (slot.exam_date.isoformat(), slot.session))
        slot.slot_id = cursor.lastrowid
    db.executemany("INSERT INTO exams (course_code, slot_id) VALUES (?, ?)",
                   [(course, slots[i].slot_id) for course, i in table.slot_of.items()])
    save_seating(db)
    db.execute("UPDATE settings SET published = 0")


def move_exam(db, course_code, new_slot):
    """The clash trigger in schema.sql stops this if a student is already busy in the new slot."""
    old_slot = db.execute("SELECT slot_id FROM exams WHERE course_code = ?",
                          (course_code,)).fetchone()["slot_id"]
    db.execute("DELETE FROM seats WHERE slot_id IN (?, ?)", (old_slot, new_slot))
    db.execute("UPDATE exams SET slot_id = ? WHERE course_code = ?", (new_slot, course_code))
    save_seating(db, [old_slot, new_slot])
