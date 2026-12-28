"""Pages for the exam cell."""
import re
import sqlite3
from datetime import date

from flask import (Blueprint, abort, flash, jsonify, redirect, render_template, request,
                   url_for)
from werkzeug.security import generate_password_hash

import config
import planner
from auth import login_required
from colouring import colour
from db import get_db
from scheduler import NoSlotError
from seating import NotEnoughSeats

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.before_request
@login_required("admin")
def only_admin():
    """Every page in this file needs the exam cell login."""


def explain(error):
    """Turn a database error into something the user understands."""
    text = str(error)
    if text.startswith("UNIQUE"):
        return "This entry already exists."
    if text.startswith("FOREIGN KEY"):
        return "This entry is used somewhere else, or it does not exist any more."
    if text.startswith("CHECK") or text.startswith("NOT NULL"):
        return "One of the values is missing or not allowed."
    return text         # message from one of our own triggers


def save(change, success):
    """Run `change(db)` as one transaction and show the result as a message."""
    db = get_db()
    try:
        with db:                    # commits at the end, rolls back on an error
            change(db)
    except sqlite3.IntegrityError as e:
        flash(explain(e), "error")
    except (NoSlotError, NotEnoughSeats) as e:
        flash(str(e), "error")
    else:
        flash(success, "success")


def departments():
    return get_db().execute("SELECT * FROM departments ORDER BY dept_code").fetchall()


# ---------- dashboard ----------

@bp.route("/")
def dashboard():
    db = get_db()
    counts = {}
    for table in ("students", "courses", "registrations", "halls"):
        counts[table] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    slots = db.execute("""
        SELECT exam_date, session, COUNT(*) AS papers, SUM(strength) AS students
        FROM v_timetable GROUP BY slot_id ORDER BY exam_date, session DESC""").fetchall()
    seats = sum(h.capacity for h in planner.load_halls(db))
    return render_template("dashboard.html", counts=counts, slots=slots, seats=seats,
                           check=planner.check_timetable(db), settings=planner.get_settings(db))


# ---------- courses ----------

@bp.route("/courses", methods=["GET", "POST"])
def courses():
    if request.method == "POST":
        code = request.form.get("course_code", "").strip().upper()
        title = request.form.get("title", "").strip()
        if not re.fullmatch(r"[A-Z0-9]{4,10}", code) or not title:
            flash("Enter a title and a course code of 4 to 10 letters and digits.", "error")
        else:
            save(lambda db: db.execute("INSERT INTO courses VALUES (?, ?, ?, ?)",
                                       (code, title, request.form.get("dept_code"),
                                        request.form.get("semester", type=int))),
                 f"{code} added. Register students for it, then generate the timetable again.")
        return redirect(url_for("admin.courses"))
    rows = get_db().execute("SELECT * FROM v_course_strength ORDER BY semester, course_code")
    return render_template("courses.html", courses=rows.fetchall(), departments=departments())


@bp.route("/courses/<code>/delete", methods=["POST"])
def delete_course(code):
    save(lambda db: db.execute("DELETE FROM courses WHERE course_code = ?", (code,)),
         f"{code} deleted.")
    return redirect(url_for("admin.courses"))


# ---------- students ----------

@bp.route("/students", methods=["GET", "POST"])
def students():
    if request.method == "POST":
        roll = request.form.get("roll_no", "").strip().upper()
        name = request.form.get("name", "").strip()

        def add(db):
            db.execute("INSERT INTO students VALUES (?, ?, ?, ?)",
                       (roll, name, request.form.get("dept_code"),
                        request.form.get("semester", type=int)))
            db.execute("INSERT INTO accounts VALUES (?, ?, 'student', ?)",
                       (roll, generate_password_hash(config.DEFAULT_PASSWORD), roll))

        if not re.fullmatch(r"\d{2}[A-Z]{3}\d{3}", roll) or not name:
            flash("Enter a name and a roll number like 25CSE001.", "error")
            return redirect(url_for("admin.students"))
        save(add, f"{roll} added. Now register the student for courses.")
        return redirect(url_for("admin.students"))
    rows = get_db().execute("""
        SELECT s.*, COUNT(r.course_code) AS courses,
               COALESCE(SUM(r.reg_type = 'Arrear'), 0) AS arrears
        FROM students s LEFT JOIN registrations r ON r.roll_no = s.roll_no
        GROUP BY s.roll_no ORDER BY s.roll_no""")
    return render_template("students.html", students=rows.fetchall(), departments=departments())


@bp.route("/students/<roll>")
def student(roll):
    db = get_db()
    row = db.execute("SELECT * FROM students WHERE roll_no = ?", (roll,)).fetchone()
    if row is None:
        abort(404)
    registered = db.execute("""
        SELECT c.course_code, c.title, c.semester, r.reg_type, v.exam_date, v.session
        FROM registrations r
        JOIN courses c ON c.course_code = r.course_code
        LEFT JOIN v_timetable v ON v.course_code = r.course_code
        WHERE r.roll_no = ? ORDER BY v.exam_date, v.session DESC""", (roll,)).fetchall()
    others = db.execute("""
        SELECT course_code, title FROM courses
        WHERE course_code NOT IN (SELECT course_code FROM registrations WHERE roll_no = ?)
        ORDER BY course_code""", (roll,)).fetchall()
    return render_template("student.html", student=row, registered=registered, others=others)


@bp.route("/students/<roll>/register", methods=["POST"])
def register(roll):
    code = request.form.get("course_code")

    def add(db):
        db.execute("INSERT INTO registrations VALUES (?, ?, ?)",
                   (roll, code, request.form.get("reg_type")))
        exam = db.execute("SELECT slot_id FROM exams WHERE course_code = ?", (code,)).fetchone()
        if exam:
            planner.save_seating(db, [exam["slot_id"]])     # the new student needs a seat

    save(add, f"Registered for {code}.")
    return redirect(url_for("admin.student", roll=roll))


@bp.route("/students/<roll>/drop", methods=["POST"])
def drop(roll):
    code = request.form.get("course_code")
    save(lambda db: db.execute("DELETE FROM registrations WHERE roll_no = ? AND course_code = ?",
                               (roll, code)), f"{code} dropped.")
    return redirect(url_for("admin.student", roll=roll))


@bp.route("/students/<roll>/delete", methods=["POST"])
def delete_student(roll):
    save(lambda db: db.execute("DELETE FROM students WHERE roll_no = ?", (roll,)),
         f"{roll} deleted.")
    return redirect(url_for("admin.students"))


# ---------- halls ----------

@bp.route("/halls", methods=["GET", "POST"])
def halls():
    if request.method == "POST":
        hall_no = request.form.get("hall_no", "").strip().upper()
        block = request.form.get("block", "").strip()
        if not re.fullmatch(r"[A-Z0-9]{2,8}", hall_no) or not block:
            flash("Enter a block and a hall number of 2 to 8 letters and digits.", "error")
        else:
            save(lambda db: db.execute("INSERT INTO halls VALUES (?, ?, ?, ?)",
                                       (hall_no, block, request.form.get("seat_rows", type=int),
                                        request.form.get("seat_cols", type=int))),
                 f"Hall {hall_no} added.")
        return redirect(url_for("admin.halls"))
    rows = get_db().execute("SELECT *, seat_rows * seat_cols AS seats FROM halls ORDER BY hall_no")
    return render_template("halls.html", halls=rows.fetchall())


@bp.route("/halls/<hall_no>/delete", methods=["POST"])
def delete_hall(hall_no):
    def remove(db):
        db.execute("DELETE FROM halls WHERE hall_no = ?", (hall_no,))
        planner.save_seating(db)        # seat everyone again; undone if the seats are not enough

    save(remove, f"Hall {hall_no} deleted and the seating plan made again.")
    return redirect(url_for("admin.halls"))


# ---------- exam period ----------

@bp.route("/period", methods=["GET", "POST"])
def period():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("exam_name", "").strip()
        try:
            start = date.fromisoformat(request.form.get("start_date", ""))
        except ValueError:
            start = None
        if not name or start is None:
            flash("Enter the exam name and the first day.", "error")
        else:
            save(lambda db: db.execute(
                "UPDATE settings SET exam_name = ?, start_date = ?, num_days = ?",
                (name, start.isoformat(), request.form.get("num_days", type=int))),
                "Saved. Generate the timetable again to use the new dates.")
        return redirect(url_for("admin.period"))
    holidays = db.execute("SELECT * FROM holidays ORDER BY holiday_date").fetchall()
    return render_template("period.html", settings=planner.get_settings(db), holidays=holidays,
                           days=planner.exam_days(db))


@bp.route("/holidays", methods=["POST"])
def add_holiday():
    reason = request.form.get("reason", "").strip()
    try:
        day = date.fromisoformat(request.form.get("holiday_date", ""))
    except ValueError:
        day = None
    if not reason or day is None:
        flash("Enter the date and the reason.", "error")
    else:
        save(lambda db: db.execute("INSERT INTO holidays VALUES (?, ?)", (day.isoformat(), reason)),
             "Holiday added. Generate the timetable again to use it.")
    return redirect(url_for("admin.period"))


@bp.route("/holidays/<day>/delete", methods=["POST"])
def delete_holiday(day):
    save(lambda db: db.execute("DELETE FROM holidays WHERE holiday_date = ?", (day,)),
         "Holiday removed.")
    return redirect(url_for("admin.period"))


# ---------- timetable ----------

@bp.route("/timetable")
def timetable():
    db = get_db()
    return render_template("timetable.html", days=planner.timetable_days(db),
                           settings=planner.get_settings(db), check=planner.check_timetable(db))


@bp.route("/timetable/generate", methods=["POST"])
def generate():
    save(planner.generate_timetable, "New timetable and seating plan are ready. Check them and "
                                     "publish when they are final.")
    return redirect(url_for("admin.timetable"))


@bp.route("/timetable/options/<code>")
def options(code):
    """Used by main.js when a paper is clicked on the timetable."""
    db = get_db()
    if db.execute("SELECT 1 FROM exams WHERE course_code = ?", (code,)).fetchone() is None:
        abort(404)
    return jsonify(planner.slot_options(db, code))


@bp.route("/timetable/move", methods=["POST"])
def move():
    code = request.form.get("course_code", "")
    slot = request.form.get("slot_id", type=int)
    if get_db().execute("SELECT 1 FROM exams WHERE course_code = ?", (code,)).fetchone() is None:
        abort(404)
    save(lambda db: planner.move_exam(db, code, slot),
         f"{code} moved. The seating plan of both slots was made again.")
    return redirect(url_for("admin.timetable"))


@bp.route("/timetable/publish", methods=["POST"])
def publish():
    db = get_db()
    if planner.get_settings(db)["published"]:
        save(lambda db: db.execute("UPDATE settings SET published = 0"),
             "The timetable is a draft again. Students cannot see it now.")
        return redirect(url_for("admin.timetable"))
    check = planner.check_timetable(db)
    if not check["exams"] or check["unscheduled"] or check["clashes"] or check["unseated"]:
        flash("Not published. Generate the timetable first, so that every paper has a slot and "
              "every student has a seat.", "error")
    else:
        save(lambda db: db.execute("UPDATE settings SET published = 1"),
             "Published. Students can now see their exams and seats.")
    return redirect(url_for("admin.timetable"))


@bp.route("/clashes")
def clashes():
    graph, strength = planner.load_graph(get_db())
    colours = colour(graph)
    # courses with the same colour are placed together, so the empty blocks are easy to see
    order = sorted(graph.courses(), key=lambda c: (colours[c], c))
    titles = {r["course_code"]: r["title"] for r in get_db().execute("SELECT * FROM courses")}
    return render_template("clashes.html", graph=graph, order=order, colours=colours,
                           strength=strength, titles=titles, clique=graph.largest_clique(),
                           slots_needed=max(colours.values(), default=-1) + 1)


# ---------- seating ----------

@bp.route("/seating")
def seating():
    db = get_db()
    slots = db.execute("""
        SELECT slot_id, exam_date, session, COUNT(*) AS papers, SUM(strength) AS students
        FROM v_timetable GROUP BY slot_id ORDER BY exam_date, session DESC""").fetchall()
    slot_id = request.args.get("slot", type=int)
    slot = next((s for s in slots if s["slot_id"] == slot_id), slots[0] if slots else None)
    if slot is None:
        return render_template("seating.html", slot=None)
    papers = db.execute("""
        SELECT course_code, title, strength FROM v_timetable
        WHERE slot_id = ? ORDER BY strength DESC, course_code""", (slot["slot_id"],)).fetchall()
    halls = db.execute("""
        SELECT h.*, COUNT(*) AS seated FROM seats t JOIN halls h ON h.hall_no = t.hall_no
        WHERE t.slot_id = ? GROUP BY h.hall_no ORDER BY h.hall_no""",
        (slot["slot_id"],)).fetchall()
    seats = {}
    for t in db.execute("SELECT * FROM seats WHERE slot_id = ?", (slot["slot_id"],)):
        seats[(t["hall_no"], t["seat_row"], t["seat_col"])] = t
    shade = {p["course_code"]: i % 6 + 1 for i, p in enumerate(papers)}
    return render_template("seating.html", slots=slots, slot=slot, papers=papers, halls=halls,
                           seats=seats, shade=shade)
