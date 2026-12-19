"""
Tests for GlassBrain (algorithms/glassbrain.py).

Run from the project folder with:
    python -m unittest discover -s tests -v

The key idea: GlassBrain must show the TRUTH.  So for every algorithm we
check, at every single step, that the first non-stale entry of the open list
GlassBrain shows is exactly the tile the algorithm expands next.  We also
check that each algorithm's open list is in the right order (queue order,
smallest h, smallest f) and that lazy deletion shows up as stale entries.
"""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from environment.vault import Vault
from algorithms import ALGORITHMS, astar, bfs, dfs, greedy
from algorithms.glassbrain import GlassBrain
from algorithms.grid_graph import GridGraph
from algorithms.search_core import run_search

START, KEY, EXIT = (2, 13), (2, 2), (26, 14)


def weighted_graph():
    """The real level with random extra costs, so A* has to correct itself."""
    vault = Vault()
    rng = random.Random(3)
    risk = {tile: rng.choice([0, 0, 0, 2, 5]) for tile in GridGraph(vault).nodes}
    return GridGraph(vault, extra_cost=lambda tile: risk[tile])


class TestGlassBrain(unittest.TestCase):
    def watch(self, algorithm, graph, start, goal):
        """Run the whole search, returning the view seen before every step."""
        brain = GlassBrain(algorithm, graph, start, goal)
        views = []
        while True:
            before = brain.view()
            if not brain.step():
                break
            views.append((before, brain.view()))
        return brain, views

    # ---------------- it predicts the next move ----------------
    def test_predicts_every_next_expansion_for_all_four_algorithms(self):
        graph = GridGraph(Vault())
        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm.NAME):
                _brain, views = self.watch(algorithm, graph, START, KEY)
                for before, after in views:
                    self.assertEqual(after.current, before.next_tile)

    def test_predicts_correctly_with_lazy_deletion(self):
        graph = weighted_graph()
        stale_seen = 0
        for start, goal in [(START, EXIT), (KEY, (26, 8)), ((14, 3), (5, 12))]:
            _brain, views = self.watch(astar, graph, start, goal)
            for before, after in views:
                self.assertEqual(after.current, before.next_tile)
                stale_seen = max(stale_seen, before.stale_count)
        self.assertGreater(stale_seen, 0, "lazy deletion should leave stale copies")

    # ---------------- it agrees with the real search ----------------
    def test_same_path_and_work_as_the_search_itself(self):
        graph = GridGraph(Vault())
        for algorithm in ALGORITHMS:
            with self.subTest(algorithm=algorithm.NAME):
                view = GlassBrain(algorithm, graph, START, EXIT).run_to_end()
                result = run_search(algorithm.NAME, algorithm.search(graph, START, EXIT), graph)
                self.assertTrue(view.finished)
                self.assertEqual(view.path, result.path)
                self.assertEqual(view.nodes_expanded, result.nodes_expanded)
                self.assertEqual(len(view.closed), result.nodes_expanded)
                self.assertEqual(len(view.closed), len(set(view.closed)))
                self.assertEqual(view.path_cost, result.path_cost)

    # ---------------- the open list is in the right order ----------------
    def test_bfs_open_list_is_sorted_by_depth(self):
        _brain, views = self.watch(bfs, GridGraph(Vault()), START, EXIT)
        for before, _after in views:
            depths = [entry.g for entry in before.frontier]
            self.assertEqual(depths, sorted(depths))
            if depths:
                self.assertLessEqual(depths[-1] - depths[0], 1)    # at most two rings

    def test_greedy_open_list_is_sorted_by_h(self):
        _brain, views = self.watch(greedy, GridGraph(Vault()), START, EXIT)
        for before, _after in views:
            hs = [entry.h for entry in before.frontier]
            self.assertEqual(hs, sorted(hs))

    def test_astar_open_list_is_sorted_by_f_and_f_is_g_plus_h(self):
        _brain, views = self.watch(astar, weighted_graph(), START, EXIT)
        for before, _after in views:
            keys = [(entry.f, entry.h) for entry in before.frontier]
            self.assertEqual(keys, sorted(keys))
            for entry in before.frontier:
                self.assertAlmostEqual(entry.f, entry.g + entry.h)

    def test_dfs_shows_old_copies_as_stale(self):
        _brain, views = self.watch(dfs, GridGraph(Vault()), START, EXIT)
        self.assertGreater(max(before.stale_count for before, _ in views), 0)

    # ---------------- small details ----------------
    def test_before_the_first_step_only_the_start_is_waiting(self):
        view = GlassBrain(astar, GridGraph(Vault()), START, KEY).view()
        self.assertEqual([entry.tile for entry in view.frontier], [START])
        self.assertEqual(view.closed, [])
        self.assertIsNone(view.current)
        self.assertFalse(view.finished)

    def test_limit_shortens_the_list_but_not_the_size(self):
        brain = GlassBrain(bfs, GridGraph(Vault()), START, EXIT)
        for _ in range(30):
            brain.step()
        view = brain.view(limit=5)
        self.assertEqual(len(view.frontier), 5)
        self.assertGreater(view.frontier_size, 5)

    def test_no_path_finishes_with_none(self):
        vault = Vault()
        view = GlassBrain(astar, GridGraph(vault), START, (20, 3)).run_to_end()  # locked vault
        self.assertTrue(view.finished)
        self.assertIsNone(view.path)
        self.assertIsNone(view.path_cost)

    def test_step_returns_false_once_finished(self):
        brain = GlassBrain(astar, GridGraph(Vault()), START, KEY)
        brain.run_to_end()
        self.assertFalse(brain.step())


if __name__ == "__main__":
    unittest.main()
