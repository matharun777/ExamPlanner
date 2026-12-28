"""
Builds the exam timetable.

Hard rules (never broken)
  - two courses with a common student are not in the same slot
  - the students writing in a slot are not more than the seats available
Soft rules (kept as low as possible)
  - a student should not have two exams on the same day
  - a student should get a gap day between exams

Steps
  1. Take courses one by one in DSATUR order (see colouring.py) and put each
     one in the free slot with the lowest penalty.
  2. Keep moving single courses to a better slot while that lowers the total
     penalty (hill climbing).

Complexity: with C courses and S slots, step 1 is O(C * S * C) in the worst case.
"""
from datetime import timedelta

from colouring import SaturationQueue

SAME_DAY = 10     # penalty for every student with two exams on one day
NEXT_DAY = 1      # penalty for every student with exams on two days in a row


class NoSlotError(Exception):
    """A course could not be placed in any slot."""


class Slot:
    def __init__(self, slot_id, exam_date, session):
        self.slot_id = slot_id
        self.exam_date = exam_date      # datetime.date
        self.session = session          # 'FN' or 'AN'


def working_days(start, count, holidays=()):
    """The first `count` exam dates from `start`, without Sundays and holidays."""
    days = []
    current = start
    while len(days) < count:
        if current.weekday() != 6 and current not in holidays:
            days.append(current)
        current += timedelta(days=1)
    return days


class Timetable:
    def __init__(self, graph, strength, slots, seats):
        self.graph = graph
        self.strength = strength            # course -> number of students
        self.slots = slots                  # list of Slot in date order
        self.seats = seats                  # total seats in all halls
        self.slot_of = {}                   # course -> index in self.slots
        self.load = [0] * len(slots)        # students writing in each slot

    # ----- checks -----
    def can_place(self, course, index):
        if self.load[index] + self.strength[course] > self.seats:
            return False
        return all(self.slot_of.get(other) != index
                   for other in self.graph.neighbours(course))

    def penalty(self, course, index):
        """Soft rule penalty if this course is held in this slot."""
        day = self.slots[index].exam_date
        total = 0
        for other, common in self.graph.neighbours(course).items():
            if other not in self.slot_of:
                continue
            gap = abs((self.slots[self.slot_of[other]].exam_date - day).days)
            if gap == 0:
                total += SAME_DAY * common
            elif gap == 1:
                total += NEXT_DAY * common
        return total

    def total_penalty(self):
        # every pair is counted from both sides, so divide by 2
        return sum(self.penalty(c, i) for c, i in self.slot_of.items()) // 2

    # ----- changes -----
    def place(self, course, index):
        self.slot_of[course] = index
        self.load[index] += self.strength[course]

    def remove(self, course):
        index = self.slot_of.pop(course)
        self.load[index] -= self.strength[course]
        return index

    def best_slot(self, course):
        choices = [i for i in range(len(self.slots)) if self.can_place(course, i)]
        if not choices:
            if self.strength[course] > self.seats:
                raise NoSlotError(f"{course} has {self.strength[course]} students but the "
                                  f"halls have only {self.seats} seats. Add a hall.")
            raise NoSlotError(f"No free slot is left for {course}. "
                              "Add more exam days or more halls.")
        # cheapest slot, then the least crowded one, then the earliest
        return min(choices, key=lambda i: (self.penalty(course, i), self.load[i], i))

    # ----- algorithm -----
    def build(self):
        queue = SaturationQueue(self.graph)
        course = queue.pop()
        while course is not None:
            index = self.best_slot(course)
            self.place(course, index)
            queue.placed(course, index)
            course = queue.pop()
        self.improve()
        return self.slot_of

    def improve(self, max_rounds=50):
        """Move one course at a time while it helps. The old slot is always allowed."""
        for _ in range(max_rounds):
            moved = False
            for course in self.graph.courses():
                old = self.remove(course)
                new = self.best_slot(course)
                if self.penalty(course, new) < self.penalty(course, old):
                    self.place(course, new)
                    moved = True
                else:
                    self.place(course, old)
            if not moved:
                break
