"""
route_preview.py - Runs a REAL search from the thief to the current objective.

Used by the Algorithm Race screen to show a planned path and its numbers.  It
is a single static plan: it moves nobody and ignores guards and cameras.
"""

from algorithms.grid_graph import GridGraph
from algorithms.search_core import run_search
from environment.mission import current_objective, objective_target


class RoutePreview:
    def __init__(self, objective, target, result):
        self.objective = objective      # e.g. "Find the key"
        self.target = target            # the goal tile
        self.result = result            # algorithms.search_core.SearchResult


def planning_graph(game, target):
    """The map as a graph.  A locked door is passable only if it is the goal."""
    return GridGraph(game.vault,
                     through_locked_doors=game.vault.is_locked_door(*target))


def preview_route(game, algorithm):
    """
    algorithm is a search module (bfs, greedy, astar ...).
    Returns a RoutePreview, or None if there is no objective left.
    """
    target = objective_target(game)
    if target is None:
        return None
    graph = planning_graph(game, target)
    steps = algorithm.search(graph, game.thief.position, target)
    result = run_search(algorithm.NAME, steps, graph)
    return RoutePreview(current_objective(game), target, result)
