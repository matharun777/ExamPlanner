"""Tests for the database rules and the web pages, using the sample data."""
import re
import sqlite3

import pytest

import planner
from app import create_app
from db import connect
from seed import seed


@pytest.fixture
def path(tmp_path):
    path = str(tmp_path / "test.db")
    seed(path).close()
    return path


@pytest.fixture
def db(path):
    db = connect(path)
    yield db
    db.close()


@pytest.fixture
def client(path):
    return create_app(path).test_client()


def read_token(client):
    page = client.get("/password", follow_redirects=True).get_data(as_text=True)
    return re.search(r'name="token" value="(\w+)"', page).group(1)


def post(client, url, **data):
    data["token"] = read_token(client)
    return client.post(url, data=data, follow_redirects=True).get_data(as_text=True)


def login(client, username, password):
    return post(client, "/login", username=username, password=password)


def clashing_pair(db):
    """Two courses with a common student."""
    graph, _ = planner.load_graph(db)
    a = graph.courses()[0]
    return a, sorted(graph.neighbours(a))[0]


def slot_of(db, course):
    return db.execute("SELECT slot_id FROM exams WHERE course_code = ?", (course,)).fetchone()[0]


# ---------- database rules ----------

def test_sample_timetable_passes_the_checks(db):
    check = planner.check_timetable(db)
    assert check["exams"] == 26
    assert check["unscheduled"] == check["clashes"] == check["unseated"] == 0


def test_trigger_stops_moving_a_paper_into_a_clash(db):
    a, b = clashing_pair(db)
    db.execute("DELETE FROM seats")
    with pytest.raises(sqlite3.IntegrityError, match="already has another exam"):
        db.execute("UPDATE exams SET slot_id = ? WHERE course_code = ?", (slot_of(db, b), a))


def test_trigger_stops_a_registration_that_would_clash(db):
    # find a student and a course that is held at the same time as one of the student's papers
    row = db.execute("""
        SELECT r.roll_no, e2.course_code
        FROM registrations r
        JOIN exams e1 ON e1.course_code = r.course_code
        JOIN exams e2 ON e2.slot_id = e1.slot_id AND e2.course_code <> e1.course_code
        LIMIT 1""").fetchone()
    with pytest.raises(sqlite3.IntegrityError, match="same slot"):
        db.execute("INSERT INTO registrations VALUES (?, ?, 'Arrear')", tuple(row))


def test_one_seat_cannot_be_given_to_two_students(db):
    seats = db.execute("SELECT * FROM seats LIMIT 2").fetchall()
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("""UPDATE seats SET hall_no = ?, seat_row = ?, seat_col = ?
                      WHERE roll_no = ? AND slot_id = ?""",
                   (seats[0]["hall_no"], seats[0]["seat_row"], seats[0]["seat_col"],
                    seats[1]["roll_no"], seats[1]["slot_id"]))


def test_dropping_a_course_frees_the_seat(db):
    seat = db.execute("SELECT roll_no, course_code FROM seats LIMIT 1").fetchone()
    db.execute("DELETE FROM registrations WHERE roll_no = ? AND course_code = ?", tuple(seat))
    assert db.execute("SELECT COUNT(*) FROM seats WHERE roll_no = ? AND course_code = ?",
                      tuple(seat)).fetchone()[0] == 0


# ---------- login ----------

def test_wrong_password_is_refused(client):
    assert "Wrong username or password" in login(client, "admin", "wrong")


def test_pages_need_a_login(client):
    assert client.get("/admin/").headers["Location"] == "/login"
    assert client.get("/my-exams").headers["Location"] == "/login"


def test_student_cannot_open_admin_pages(client):
    login(client, "25CSE001", "student123")
    assert client.get("/admin/students").status_code == 403


def test_form_without_token_is_refused(client):
    login(client, "admin", "admin123")
    assert client.post("/admin/timetable/generate").status_code == 400


def test_change_password(client):
    login(client, "25CSE001", "student123")
    assert "at least 8" in post(client, "/password", current="student123", new="short", again="short")
    assert "Password changed" in post(client, "/password", current="student123",
                                      new="new-password", again="new-password")
    post(client, "/logout")
    assert "25CSE001" in login(client, "25CSE001", "new-password")


# ---------- exam cell ----------

@pytest.mark.parametrize("url", ["/admin/", "/admin/timetable", "/admin/seating", "/admin/clashes",
                                 "/admin/students", "/admin/students/25CSE001", "/admin/courses",
                                 "/admin/halls", "/admin/period", "/password"])
def test_admin_pages_open(client, url):
    login(client, "admin", "admin123")
    assert client.get(url).status_code == 200


def test_paper_moves_only_to_an_allowed_slot(client, db):
    login(client, "admin", "admin123")
    options = client.get("/admin/timetable/options/23CSE202").get_json()
    allowed = next(o for o in options if o["allowed"])
    blocked = next(o for o in options if "busy" in o["reason"])

    assert "moved" in post(client, "/admin/timetable/move", course_code="23CSE202",
                           slot_id=allowed["slot_id"])
    assert slot_of(db, "23CSE202") == allowed["slot_id"]
    check = planner.check_timetable(db)
    assert check["clashes"] == check["unseated"] == 0

    assert "already has another exam" in post(client, "/admin/timetable/move",
                                              course_code="23CSE202", slot_id=blocked["slot_id"])
    assert slot_of(db, "23CSE202") == allowed["slot_id"]
    assert planner.check_timetable(db)["unseated"] == 0


def test_new_student_gets_a_seat(client, db):
    login(client, "admin", "admin123")
    post(client, "/admin/students", roll_no="25cse099", name="Test Student", dept_code="CSE",
         semester=3)
    post(client, "/admin/students/25CSE099/register", course_code="23CSE203", reg_type="Regular")
    assert db.execute("SELECT COUNT(*) FROM seats WHERE roll_no = '25CSE099'").fetchone()[0] == 1
    assert "already exists" in post(client, "/admin/students", roll_no="25CSE099", name="Again",
                                    dept_code="CSE", semester=3)


def test_hall_is_kept_when_the_other_seats_are_not_enough(client, db):
    login(client, "admin", "admin123")
    assert "deleted" in post(client, "/admin/halls/A101/delete")
    assert "deleted" in post(client, "/admin/halls/A102/delete")
    assert "only 72 seats" in post(client, "/admin/halls/C301/delete")
    assert db.execute("SELECT COUNT(*) FROM halls").fetchone()[0] == 3
    assert planner.check_timetable(db)["unseated"] == 0


def test_too_few_days_keeps_the_old_timetable(client, db):
    login(client, "admin", "admin123")
    post(client, "/admin/period", exam_name="Short", start_date="2027-01-04", num_days=2)
    assert "No free slot" in post(client, "/admin/timetable/generate")
    assert planner.check_timetable(db)["exams"] == 26


# ---------- students ----------

def test_student_sees_exams_only_after_publishing(client):
    login(client, "25CSE001", "student123")
    assert "not published yet" in client.get("/my-exams").get_data(as_text=True)
    post(client, "/logout")

    login(client, "admin", "admin123")
    assert "Published" in post(client, "/admin/timetable/publish")
    post(client, "/logout")

    page = login(client, "25CSE001", "student123")
    assert "Next paper" in page and "Data Structures and Algorithms" in page
