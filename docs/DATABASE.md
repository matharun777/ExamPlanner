# Database Design

ExamPlanner uses SQLite. The complete schema is in [schema.sql](../schema.sql).

## ER Diagram

```mermaid
erDiagram
    DEPARTMENTS ||--o{ COURSES : conducts
    DEPARTMENTS ||--o{ STUDENTS : has
    STUDENTS ||--o{ REGISTRATIONS : makes
    COURSES ||--o{ REGISTRATIONS : "is chosen in"
    STUDENTS ||--o| ACCOUNTS : "logs in with"
    COURSES ||--o| EXAMS : "is examined in"
    SLOTS ||--o{ EXAMS : holds
    REGISTRATIONS ||--o| SEATS : gets
    EXAMS ||--o{ SEATS : needs
    HALLS ||--o{ SEATS : contains
```

`registrations` resolves the many-to-many relationship between students and courses.
`holidays` and `settings` stand alone. `settings` has a `CHECK (id = 1)` so it can hold only one row.

## From One Sheet to Tables

An exam cell often keeps everything in one sheet:

`(roll_no, name, dept_code, dept_name, course_code, title, exam_date, session, hall_no, block, seat)`

| Step | Problem | What was done |
|------|---------|---------------|
| 1NF | "seat" holds a hall, a row and a column together | Split into `hall_no`, `seat_row`, `seat_col` |
| 2NF | The key is (`roll_no`, `course_code`), but `name` depends only on `roll_no` and `title` only on `course_code` | `students`, `courses` and `registrations` |
| 3NF | `roll_no → dept_code → dept_name` and `hall_no → block` are transitive | `departments` and `halls` |
| BCNF | `course_code → (exam_date, session)`, because a course is examined once | `slots` and `exams` |

## Functional Dependencies

| Table | Keys | Dependencies | Normal form |
|-------|------|--------------|-------------|
| `departments` | `dept_code`, `dept_name` | key → rest | BCNF |
| `courses` | `course_code` | `course_code → title, dept_code, semester` | BCNF |
| `students` | `roll_no` | `roll_no → name, dept_code, semester` | BCNF |
| `registrations` | (`roll_no`, `course_code`) | key → `reg_type` | BCNF |
| `halls` | `hall_no` | `hall_no → block, seat_rows, seat_cols` | BCNF |
| `slots` | `slot_id`, (`exam_date`, `session`) | key → rest | BCNF |
| `exams` | `course_code` | `course_code → slot_id` | BCNF |
| `seats` | (`slot_id`, `hall_no`, `seat_row`, `seat_col`), (`slot_id`, `roll_no`), (`roll_no`, `course_code`) | keys → rest, and `course_code → slot_id` | **3NF** |

### Why `seats` is not in BCNF

`course_code → slot_id` holds inside `seats`, and `course_code` is not a key there, so the table is not
in BCNF. It is still in 3NF, because `slot_id` is part of a key.

Removing `slot_id` would give BCNF, but then no key could say "one seat is used only once in a slot".
Keeping it lets the primary key enforce that rule. The repeated value cannot become wrong, because of
the composite foreign key `(course_code, slot_id) → exams(course_code, slot_id)`.

## Rules Kept by the Database

| Rule | How |
|------|-----|
| No student has two exams in one slot | Triggers `trg_exam_insert_clash` and `trg_exam_move_clash` |
| A late registration cannot create a clash | Trigger `trg_registration_clash` |
| One student per seat | Primary key of `seats` |
| One seat per student in a slot | `UNIQUE (slot_id, roll_no)` |
| A seat exists only for a registered student | Foreign key to `registrations` with `ON DELETE CASCADE` |
| A student account always belongs to a student | `CHECK ((role = 'student') = (roll_no IS NOT NULL))` |

## Views

- `v_course_strength`: every course with its number of students
- `v_timetable`: exams joined with their slot and strength, used on most pages
- `v_same_day`: students with two papers on one day (`GROUP BY` with `HAVING`)

## Transactions

Each change runs in one transaction. For example, deleting a hall also removes its seats and makes the
seating plan again. If the other halls are too small, the whole change is rolled back and the hall stays.

## Indexes

| Index | Used for |
|-------|----------|
| `idx_reg_course` on `registrations(course_code)` | Finding all students of a course; the primary key starts with `roll_no`, so it cannot help here |
| `idx_exam_slot` on `exams(slot_id)` | Finding the papers of a slot, also inside the triggers |
| `idx_seat_roll` on `seats(roll_no)` | The "My exams" page |
