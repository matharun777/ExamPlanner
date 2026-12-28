"""Pages for students."""
from datetime import date

from flask import Blueprint, g, render_template

import planner
from auth import login_required
from db import get_db

bp = Blueprint("student", __name__)


@bp.route("/my-exams")
@login_required("student")
def my_exams():
    db = get_db()
    settings = planner.get_settings(db)
    student = db.execute("""
        SELECT s.*, d.dept_name FROM students s
        JOIN departments d ON d.dept_code = s.dept_code
        WHERE s.roll_no = ?""", (g.user["roll_no"],)).fetchone()
    exams = []
    if settings["published"]:
        exams = db.execute("""
            SELECT v.exam_date, v.session, v.course_code, v.title, r.reg_type,
                   h.hall_no, h.block, t.seat_row, t.seat_col
            FROM registrations r
            JOIN v_timetable v ON v.course_code = r.course_code
            LEFT JOIN seats t ON t.roll_no = r.roll_no AND t.course_code = r.course_code
            LEFT JOIN halls h ON h.hall_no = t.hall_no
            WHERE r.roll_no = ?
            ORDER BY v.exam_date, v.session DESC""", (g.user["roll_no"],)).fetchall()
    today = date.today().isoformat()
    upcoming = next((e for e in exams if e["exam_date"] >= today), None)
    return render_template("my_exams.html", student=student, settings=settings, exams=exams,
                           upcoming=upcoming)
