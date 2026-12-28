"""
Seating plan for one exam slot.

Two students writing the same paper should not sit next to each other (left,
right, front or back). Halls are filled column by column. For every seat we
take a student from the paper that has the most students still waiting, using a
max-heap, but only if that paper is not in the seat in front or on the left.
The seats behind and on the right are checked when their own turn comes.

Complexity: O(S log C) for S seats and C papers in the slot.
"""
import heapq


class NotEnoughSeats(Exception):
    pass


class Hall:
    def __init__(self, hall_no, rows, cols):
        self.hall_no = hall_no
        self.rows = rows
        self.cols = cols

    @property
    def capacity(self):
        return self.rows * self.cols


def take_course(heap, avoid):
    """Pop the biggest waiting paper that is not in `avoid`. None if there isn't one."""
    skipped = []
    chosen = None
    while heap:
        entry = heapq.heappop(heap)
        if entry[1] in avoid:
            skipped.append(entry)
        else:
            chosen = entry[1]
            break
    for entry in skipped:
        heapq.heappush(heap, entry)
    return chosen


def plan_seating(students_by_course, halls, shift=0):
    """
    students_by_course: {course: [roll numbers]}
    shift: begin with a later roll number, so that nobody gets the same seat in every exam
    Returns a list of (hall_no, row, col, roll_no, course). Rows and columns start at 1.
    """
    waiting = {}
    for course, rolls in students_by_course.items():
        if rolls:
            rolls = sorted(rolls)
            start = shift % len(rolls)
            # reversed, so that pop() from the end gives the first student
            waiting[course] = (rolls[start:] + rolls[:start])[::-1]
    total = sum(len(rolls) for rolls in waiting.values())
    capacity = sum(h.capacity for h in halls)
    if total > capacity:
        raise NotEnoughSeats(f"{total} students are writing but there are only {capacity} seats.")

    heap = [(-len(rolls), course) for course, rolls in waiting.items()]
    heapq.heapify(heap)

    seats = []
    empty = []
    # biggest hall first, so that fewer halls are opened
    for hall in sorted(halls, key=lambda h: (-h.capacity, h.hall_no)):
        if not heap:
            break
        grid = {}
        for col in range(1, hall.cols + 1):
            for row in range(1, hall.rows + 1):
                avoid = {grid.get((row - 1, col)), grid.get((row, col - 1))}
                course = take_course(heap, avoid)
                if course is None:
                    empty.append((hall.hall_no, row, col))
                    continue
                grid[(row, col)] = course
                seats.append((hall.hall_no, row, col, waiting[course].pop(), course))
                if waiting[course]:
                    heapq.heappush(heap, (-len(waiting[course]), course))

    # only happens when one paper is too big for the halls: use the gaps we left
    for course, rolls in waiting.items():
        while rolls:
            hall_no, row, col = empty.pop(0)
            seats.append((hall_no, row, col, rolls.pop(), course))
    return seats


def same_paper_pairs(seats):
    """Number of neighbouring seats (side by side or front and back) with the same paper."""
    paper = {(hall, row, col): course for hall, row, col, _, course in seats}
    pairs = 0
    for (hall, row, col), course in paper.items():
        if paper.get((hall, row + 1, col)) == course:
            pairs += 1
        if paper.get((hall, row, col + 1)) == course:
            pairs += 1
    return pairs
