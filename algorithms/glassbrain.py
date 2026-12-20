"""
glassbrain.py - See inside a search while it runs: a brain made of glass.

GlassBrain runs any of our four searches ONE expansion at a time and
explains, at every moment:

    * the CURRENT tile: the one just taken out of the frontier and expanded
    * the CLOSED list: every tile expanded so far, in order
    * the OPEN list (frontier): every tile waiting to be expanded, in the
      exact order the algorithm will take them, with g, h and f for each
    * the final PATH once the goal is reached

    g = cost of the best known way from the start to the tile
    h = heuristic estimate of the cost from the tile to the goal (Manhattan)
    f = g + h

The order of the open list is what makes each algorithm different:

    BFS     Queue      the front of the queue first (discovered earliest)
    DFS     Stack      the top of the stack first (discovered latest)
    Greedy  MinHeap    the smallest h first
    A*      MinHeap    the smallest f first (ties: the smaller h)

Stale entries
-------------
DFS can push the same tile more than once, and A* pushes a tile again when
it finds a cheaper way to it (lazy deletion).  The old copies stay in the
stack or heap until they come out, and then the algorithm skips them.
GlassBrain marks these copies as STALE, so you can actually watch lazy
deletion happen.

This file has no Pygame in it.  It produces plain data (a BrainView) that
the viewer (tools/glassbrain_viewer.py) draws and the tests check.

    brain = GlassBrain(astar, graph, start, goal)
    while brain.step():
        view = brain.view(limit=10)
        print(view.current, [entry.tile for entry in view.frontier])
"""

from dataclasses import dataclass

from algorithms.data_structures import MinHeap
from algorithms.search_core import manhattan

EPSILON = 1e-9

RULES = {
    "BFS": "front of the queue first",
    "DFS": "top of the stack first",
    "Greedy": "smallest h first",
    "A*": "smallest f = g + h first",
}


@dataclass(frozen=True)
class FrontierEntry:
    """One tile waiting in the open list."""
    tile: tuple
    g: float               # cost of the way to this tile that this entry stands for
    h: float               # heuristic: estimated cost from the tile to the goal
    f: float               # g + h
    stale: bool = False    # an old copy the algorithm will skip


@dataclass
class BrainView:
    """Everything GlassBrain can show about the search at one moment."""
    algorithm: str
    rule: str                    # how the algorithm picks the next tile
    start: tuple
    goal: tuple
    current: tuple | None        # the tile expanded in the last step
    closed: list                 # tiles expanded so far, in order
    frontier: list               # FrontierEntry, in the order they will be taken
    frontier_size: int           # every entry in the frontier, stale ones included
    nodes_expanded: int
    finished: bool
    path: list | None            # the final path (None until found, or if none exists)
    path_cost: float | None

    @property
    def next_tile(self):
        """The tile the algorithm will expand next (skipping stale entries)."""
        for entry in self.frontier:
            if not entry.stale:
                return entry.tile
        return None

    @property
    def stale_count(self):
        return sum(1 for entry in self.frontier if entry.stale)


class GlassBrain:
    """Runs one search step by step and describes what it is doing."""

    def __init__(self, algorithm, graph, start, goal, heuristic=manhattan):
        """
        algorithm   one of the modules bfs, dfs, greedy, astar
        graph       the GridGraph to search
        """
        self.algorithm = algorithm
        self.graph = graph
        self.start = start
        self.goal = goal
        self.heuristic = heuristic
        if algorithm.NAME in ("Greedy", "A*"):
            self._steps = algorithm.search(graph, start, goal, heuristic)
        else:
            self._steps = algorithm.search(graph, start, goal)
        self._last = None                 # the most recent SearchStep
        self.closed = []                  # tiles expanded so far, in order
        self._closed_set = set()
        self.finished = False

    # ------------------------------------------------------------------
    # Moving the search forward
    # ------------------------------------------------------------------
    def step(self):
        """
        Let the search expand ONE more tile.

        Returns True if something happened, False if the search was already
        over, so 'while brain.step():' runs it to the end.
        """
        if self.finished:
            return False
        try:
            self._last = next(self._steps)
        except StopIteration:
            self.finished = True
            return False
        current = self._last.current
        if current is not None and current not in self._closed_set:
            self.closed.append(current)
            self._closed_set.add(current)
        if self._last.finished:
            self.finished = True
        return True

    def run_to_end(self):
        while self.step():
            pass
        return self.view()

    # ------------------------------------------------------------------
    # Describing the current moment
    # ------------------------------------------------------------------
    def view(self, limit=None):
        """A BrainView of the search right now (at most 'limit' frontier entries)."""
        entries = self._frontier_entries()
        path = self._last.path if self._last is not None else None
        return BrainView(
            algorithm=self.algorithm.NAME,
            rule=RULES.get(self.algorithm.NAME, ""),
            start=self.start,
            goal=self.goal,
            current=self._last.current if self._last is not None else None,
            closed=list(self.closed),
            frontier=entries if limit is None else entries[:limit],
            frontier_size=len(entries),
            nodes_expanded=self._last.nodes_expanded if self._last is not None else 0,
            finished=self.finished,
            path=path,
            path_cost=self.graph.path_cost(path) if path else None,
        )

    def _frontier_entries(self):
        """The open list in the order the algorithm will take it."""
        if self._last is None:                       # nothing has happened yet
            h = self.heuristic(self.start, self.goal)
            return [FrontierEntry(self.start, 0.0, h, h)]

        frontier = self._last.frontier
        best_g = self._g_values()
        entries = []

        if isinstance(frontier, MinHeap):
            for item in sorted(frontier):            # smallest priority first
                tile = item[-1]
                if len(item) == 4:                   # A*: (f, h, order, tile)
                    f, h = item[0], item[1]
                    g = f - h
                    stale = tile in self._closed_set or g > best_g.get(tile, g) + EPSILON
                else:                                # Greedy: (h, order, tile)
                    h = item[0]
                    g = best_g.get(tile, 0.0)
                    stale = tile in self._closed_set
                entries.append(FrontierEntry(tile, g, h, g + h, stale))
        else:                                        # Queue (front first) or Stack (top first)
            listed = set()
            for tile in frontier:
                g = best_g.get(tile, 0.0)
                h = self.heuristic(tile, self.goal)
                stale = tile in self._closed_set or tile in listed
                listed.add(tile)
                entries.append(FrontierEntry(tile, g, h, g + h, stale))
        return entries

    def _g_values(self):
        """g for every discovered tile: the search's own costs, or path depth."""
        if self._last.cost_so_far is not None:
            return self._last.cost_so_far
        came_from = self._last.came_from
        depth = {}
        for tile in came_from:
            chain = []
            while tile is not None and tile not in depth:
                chain.append(tile)
                tile = came_from[tile]
            base = depth[tile] if tile is not None else -1
            for step_back in reversed(chain):
                base += 1
                depth[step_back] = float(base)
        return depth
