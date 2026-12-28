# ExamPlanner: Exam Timetable and Seating Planner

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg) ![Python](https://img.shields.io/badge/Python-3.9%2B-blue) ![Flask](https://img.shields.io/badge/Flask-Web%20App-lightgrey)

ExamPlanner is a web application for a college exam cell. It makes an exam timetable in which no student
has two papers at the same time, and a seating plan in which neighbours write different papers.

![Moving a paper on the timetable](docs/screenshots/timetable.png)

---

## Problem Statement

Students of one semester do not all write the same papers. Electives, common first-year courses and arrear
papers mix the groups, so a timetable made by hand easily gives some student two papers in one slot.
After that, every student still needs a hall and a seat, away from others with the same question paper.

## Features

### Exam cell
- Generates the complete timetable and seating plan with one click
- **Click a paper to see where it can move.** Every slot shows "Move here" or the reason why not
- Check list for clashes, missing seats and students with two papers on one day
- Clash table that shows how many students any two courses have in common
- Seating plan for each hall, with one colour for each paper
- Students, courses, halls, registrations (regular and arrear), exam dates and holidays
- Draft and Published states, and print layouts for the notice board

### Students
- Date, time, hall and seat of every paper, after the timetable is published
- The next paper is shown at the top
- Works on phones

## Screenshots

| Dashboard | Clash table |
|-----------|-------------|
| ![](docs/screenshots/dashboard.png) | ![](docs/screenshots/clashes.png) |

| Seating plan | Student page |
|--------------|--------------|
| ![](docs/screenshots/seating.png) | ![](docs/screenshots/my_exams.png) |

## Installation and Usage

You need **Python 3.9 or above**.

```bash
git clone https://github.com/matharun777/ExamPlanner.git
cd ExamPlanner
pip install -r requirements.txt

python seed.py      # creates the database with sample data
python app.py
```

Open **http://127.0.0.1:5000** in the browser.

| Role | Username | Password |
|------|----------|----------|
| Exam cell | `admin` | `admin123` |
| Student | any roll number, e.g. `25CSE001` | `student123` |

Students see their exams only after the exam cell clicks **Publish** on the timetable page.

> The students, roll numbers and halls are made-up sample data. Running `python seed.py` again resets
> everything. The passwords above are only for the demo.

## How the Timetable is Made

**1. Clash graph.** Every course is a vertex. Two courses are joined by an edge if some student takes both,
and the weight of the edge is the number of such students.

**2. Graph colouring.** A slot is a colour, and neighbours must get different colours. Finding the minimum
number of colours is NP-hard, so the project uses the **DSATUR** heuristic: always take the course whose
neighbours already use the most different slots, because it has the fewest choices left. A max-heap finds
that course quickly.

**3. Choosing the slot.** Among the slots without a clash and with enough seats, the course gets the one
with the lowest penalty:

```
penalty = 10 × students who already have a paper on that day
        +  1 × students who have a paper on the day before or after
```

**4. Improving.** One course at a time is moved to a better slot while that lowers the total penalty
(hill climbing). It stops when no single move helps, so the result is good but not always the best possible.

For the sample data (26 courses, 160 students, 916 registrations) there are 150 clashing pairs. Ten of the
courses all clash with each other, so at least 10 slots are needed. The timetable uses 17 of the 20
available slots to give the students gaps, and it has no clashes.

## How the Seats are Given

Halls are filled column by column. For each seat, a max-heap gives the paper with the most students still
waiting, unless the seat in front or on the left already has that paper. If a slot has only one big paper,
seats are left empty between the students. Every slot starts with a different roll number, so students do
not get the same seat every time.

| Part | Time |
|------|------|
| Building the graph (S students with up to k papers) | O(S·k²) |
| Placing C courses in T slots | O(C²·T) |
| Seating for N seats and P papers in a slot | O(N·log P) |

## Syllabus Mapping

| Course | Where it is used |
|--------|------------------|
| 23CSE101 Computational Problem Solving | Python functions, dictionaries, sets and files |
| 23MAT116 Discrete Mathematics | Relation between students and courses, graph theory |
| 23CSE203 Data Structures and Algorithms | `colouring.py`, `scheduler.py`, `seating.py`: graph, heap, hash tables, greedy algorithms |
| 23CSE202 Database Management Systems | `schema.sql`: normal forms, constraints, views, triggers, indexes, transactions. See [docs/DATABASE.md](docs/DATABASE.md) |
| 23CSE113 User Interface Design | `templates/`, `style.css`, `main.js`: responsive layout, form validation, DOM events, accessibility |

## Running the Tests

```bash
python -m pytest -v
```

The 56 tests check the algorithms on random data, the database rules, login and access control, and the pages.

## Project Structure

```
ExamPlanner/
├── app.py            # creates the Flask app
├── config.py         # settings
├── schema.sql        # tables, views, triggers, indexes
├── db.py             # SQLite connection
├── seed.py           # sample data
├── colouring.py      # clash graph and DSATUR
├── scheduler.py      # builds and improves the timetable
├── seating.py        # seating plan
├── planner.py        # connects the database with the algorithms
├── auth.py           # login, password, form token
├── admin.py          # pages of the exam cell
├── student.py        # page of the student
├── templates/        # HTML (Jinja2)
├── static/           # CSS and JavaScript
├── tests/            # pytest
└── docs/             # database design and screenshots
```

## Future Scope
- Import students and registrations from an Excel sheet
- Invigilator duty list
- Separate slots for practical exams
- E-mail to students when the timetable is published

## Author

**M.A. Tharun**, B.Tech Computer Science and Engineering, Amrita Vishwa Vidyapeetham, Coimbatore
([GitHub](https://github.com/matharun777) · [LinkedIn](https://www.linkedin.com/in/m-a-tharun-380266229/))

## License

This project is licensed under the [MIT License](LICENSE).
