"""Tests for the colouring, timetable and seating algorithms (no database needed)."""
import random
from datetime import date

import pytest

from colouring import ClashGraph, colour
from scheduler import NoSlotError, Slot, Timetable, working_days
from seating import Hall, NotEnoughSeats, plan_seating, same_paper_pairs


def random_registrations(seed, students=150, courses=24, per_student=5):
    rng = random.Random(seed)
    codes = [f"C{i:02d}" for i in range(courses)]
    return [rng.sample(codes, per_student) for _ in range(students)]


def make_graph(registrations):
    graph = ClashGraph()
    strength = {}
    for courses in registrations:
        graph.add_student(courses)
        for c in courses:
            strength[c] = strength.get(c, 0) + 1
    return graph, strength


def make_slots(days):
    slots = []
    for d in working_days(date(2027, 1, 4), days):
        for session in ("FN", "AN"):
            slots.append(Slot(len(slots) + 1, d, session))
    return slots


# ---------- graph ----------

def test_edges_count_common_students():
    graph, _ = make_graph([["A", "B"], ["A", "B", "C"], ["C"]])
    assert graph.common_students("A", "B") == 2
    assert graph.common_students("B", "C") == 1
    assert graph.edge_count() == 3
    assert graph.density() == 1.0


@pytest.mark.parametrize("seed", range(10))
def test_neighbours_never_share_a_colour(seed):
    graph, _ = make_graph(random_registrations(seed, students=60, per_student=3))
    colours = colour(graph)
    assert set(colours) == set(graph.courses())
    for a in graph.courses():
        for b in graph.neighbours(a):
            assert colours[a] != colours[b]
    # a clique of size k always needs at least k colours
    assert max(colours.values()) + 1 >= len(graph.largest_clique())


def test_even_cycle_needs_two_colours():
    graph, _ = make_graph([["A", "B"], ["B", "C"], ["C", "D"], ["D", "A"]])
    assert max(colour(graph).values()) + 1 == 2


# ---------- timetable ----------

def test_sundays_and_holidays_are_skipped():
    # 4 Jan 2027 is a Monday
    days = working_days(date(2027, 1, 4), 7, {date(2027, 1, 6)})
    assert date(2027, 1, 6) not in days
    assert date(2027, 1, 10) not in days
    assert days[-1] == date(2027, 1, 12)


@pytest.mark.parametrize("seed", range(10))
def test_timetable_has_no_clash_and_fits_the_halls(seed):
    registrations = random_registrations(seed, students=60, per_student=3)
    graph, strength = make_graph(registrations)
    table = Timetable(graph, strength, make_slots(12), seats=40)
    slot_of = table.build()
    assert set(slot_of) == set(strength)
    for courses in registrations:
        assert len({slot_of[c] for c in courses}) == len(courses)
    assert max(table.load) <= 40


def test_improve_does_not_make_it_worse():
    graph, strength = make_graph(random_registrations(3, students=80, per_student=4))
    table = Timetable(graph, strength, make_slots(15), seats=200)
    table.build()
    before = table.total_penalty()
    table.improve()
    assert table.total_penalty() <= before


def test_error_when_there_are_too_few_slots():
    graph, strength = make_graph([["A", "B", "C"]])
    with pytest.raises(NoSlotError):
        Timetable(graph, strength, make_slots(1), seats=50).build()


def test_error_when_course_is_bigger_than_halls():
    graph, strength = make_graph([["A"]] * 30)
    with pytest.raises(NoSlotError, match="Add a hall"):
        Timetable(graph, strength, make_slots(3), seats=20).build()


# ---------- seating ----------

def rolls(prefix, n):
    return [f"{prefix}{i:03d}" for i in range(1, n + 1)]


def test_everyone_gets_one_seat_and_no_same_paper_neighbours():
    papers = {"DBMS": rolls("A", 30), "Calculus": rolls("B", 25), "Signals": rolls("C", 18)}
    seats = plan_seating(papers, [Hall("H1", 8, 6), Hall("H2", 6, 6)])
    assert sorted(s[3] for s in seats) == sorted(sum(papers.values(), []))
    assert len({s[:3] for s in seats}) == len(seats)
    assert same_paper_pairs(seats) == 0


def test_single_paper_is_spread_out_when_there_is_space():
    seats = plan_seating({"DBMS": rolls("A", 18)}, [Hall("H1", 6, 6)])
    assert len(seats) == 18
    assert same_paper_pairs(seats) == 0


def test_gaps_are_used_when_a_paper_is_too_big():
    seats = plan_seating({"DBMS": rolls("A", 36)}, [Hall("H1", 6, 6)])
    assert len({s[:3] for s in seats}) == 36
    assert same_paper_pairs(seats) > 0


def test_shift_gives_other_seats():
    papers = {"DBMS": rolls("A", 20), "Calculus": rolls("B", 15)}
    halls = [Hall("H1", 8, 6)]
    first = {s[3]: s[:3] for s in plan_seating(papers, halls)}
    second = {s[3]: s[:3] for s in plan_seating(papers, halls, shift=7)}
    assert first.keys() == second.keys()
    assert first["A001"] != second["A001"]


def test_error_when_seats_are_not_enough():
    with pytest.raises(NotEnoughSeats):
        plan_seating({"DBMS": rolls("A", 10)}, [Hall("H1", 3, 3)])
