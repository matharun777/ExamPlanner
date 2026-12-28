"""
Clash graph and graph colouring.

Each course is a vertex. Two courses are joined by an edge when at least one
student has registered for both, so those two exams can never share a slot.
Giving every course a slot is the same as colouring this graph so that two
neighbours never get the same colour (colour = slot).
"""
import heapq
from itertools import combinations


class ClashGraph:
    """Undirected weighted graph stored as an adjacency list (dict of dicts)."""

    def __init__(self):
        self.adj = {}       # course -> {other course: number of common students}

    def add_course(self, course):
        self.adj.setdefault(course, {})

    def add_student(self, courses):
        """Join every pair of courses taken by one student."""
        for course in courses:
            self.add_course(course)
        for a, b in combinations(sorted(set(courses)), 2):
            self.adj[a][b] = self.adj[a].get(b, 0) + 1
            self.adj[b][a] = self.adj[b].get(a, 0) + 1

    def courses(self):
        return sorted(self.adj)

    def neighbours(self, course):
        return self.adj[course]

    def degree(self, course):
        return len(self.adj[course])

    def common_students(self, a, b):
        return self.adj[a].get(b, 0)

    def edge_count(self):
        return sum(len(n) for n in self.adj.values()) // 2

    def density(self):
        """Edges present / edges possible, from 0 to 1."""
        n = len(self.adj)
        if n < 2:
            return 0.0
        return 2 * self.edge_count() / (n * (n - 1))

    def largest_clique(self):
        """
        Greedy search for a group of courses that ALL clash with each other.
        They need one slot each, so the size is a lower bound on the slots needed.
        """
        best = []
        for start in self.courses():
            clique = [start]
            # try the neighbours with many clashes first
            for other in sorted(self.adj[start], key=lambda c: (-self.degree(c), c)):
                if all(other in self.adj[c] for c in clique):
                    clique.append(other)
            if len(clique) > len(best):
                best = clique
        return sorted(best)


class SaturationQueue:
    """
    Priority queue for the DSATUR rule: the next course to place is the one
    whose neighbours already use the most different slots, because it has the
    fewest choices left. Ties go to the course with more clashes.

    heapq cannot change a priority, so a new entry is pushed whenever the
    saturation goes up, and old entries are skipped when they come out.
    """

    def __init__(self, graph):
        self.graph = graph
        self.used = {c: set() for c in graph.courses()}   # slots used by neighbours
        self.done = set()
        self.heap = []
        for course in graph.courses():
            self._push(course)

    def _push(self, course):
        heapq.heappush(self.heap,
                       (-len(self.used[course]), -self.graph.degree(course), course))

    def pop(self):
        """Next course to place, or None when all are done."""
        while self.heap:
            saturation, _, course = heapq.heappop(self.heap)
            if course not in self.done and -saturation == len(self.used[course]):
                self.done.add(course)
                return course
        return None

    def placed(self, course, slot):
        """Tell the neighbours of this course that the slot is now taken."""
        for other in self.graph.neighbours(course):
            if other not in self.done and slot not in self.used[other]:
                self.used[other].add(slot)
                self._push(other)


def colour(graph):
    """Plain DSATUR colouring. Returns {course: colour}, colours start from 0."""
    queue = SaturationQueue(graph)
    colours = {}
    course = queue.pop()
    while course is not None:
        c = 0
        while c in queue.used[course]:
            c += 1
        colours[course] = c
        queue.placed(course, c)
        course = queue.pop()
    return colours
