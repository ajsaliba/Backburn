"""Driving on the road network: the engines (SIM-V2 Phase 4d, D100; the hand crews' transport later).

A vehicle on the map is always on a drivable road cell (`src/units/roadgraph.py`). To go somewhere it drives the
quickest road route to the PARK CELL: the road cell it can reach (burning cells cut the road) that lies closest to
the target. Off the map (an off-map station or water point) it drives a straight leg at `roads.offmap_speed_kmh`
(🔴, the roads outside the window are not loaded) to or from the drivable cell of the window edge nearest to it.

The route is planned once per goal cell and planned again only if a cell on it becomes blocked (re-route when a
road burns, D100; the engine passes the burning cells, or the fire's safety zone). Speeds: each step takes half a step at each cell's class speed (the road graph's cost).
"""

from __future__ import annotations

import numpy as np

from src.contract import CELL_SIZE_M
from src.units.base import Unit, cell_center, on_map
from src.units.roadgraph import RoadGraph


class RoadTrip:
    """The current road trip of one vehicle (its planned cells and where they lead)."""

    def __init__(self, offmap_speed_m_min: float):
        self.offmap_speed = offmap_speed_m_min
        self.cells: list[tuple[int, int]] = []  # remaining route cells (centres), next first
        self.goal: tuple[int, int] | None = None  # the target cell the route was planned for
        self.reaches = True  # False when the park cell is not the target's own cell

    def reset(self) -> None:
        self.cells, self.goal = [], None

    def drive(
        self, unit: Unit, roads: RoadGraph, burning: np.ndarray, tx: float, ty: float, budget: float
    ) -> tuple[bool, float]:
        """Drive `unit` towards (tx, ty) for up to `budget` minutes. Returns (at the park point, minutes left).

        'At the park point' = at the target itself when it is a reachable road cell or off the map, else at the
        reachable road cell nearest to it (`self.reaches` tells which)."""
        n = roads.rows
        for _ in range(4):  # off-map leg → on-map route → off-map leg can all happen in one minute
            if budget <= 1e-9:
                return False, 0.0
            here_on, there_on = on_map(unit.x, unit.y, n), on_map(tx, ty, n)
            if not here_on:
                if not there_on:  # both off the map: one straight leg
                    return unit.move_towards(tx, ty, self.offmap_speed, budget)
                entry = roads.nearest_edge_cell(unit.x, unit.y)
                if entry is None:
                    return False, 0.0  # no road enters the window
                arrived, budget = unit.move_towards(*cell_center(*entry), self.offmap_speed, budget)
                if not arrived:
                    return False, 0.0
                self.reset()
                continue
            here = (int(unit.y // CELL_SIZE_M), int(unit.x // CELL_SIZE_M))
            if roads.speed[here] <= 0:
                # On the map but off the road (only if a start point was not snapped): the shortest straight leg
                # to the nearest road cell, at the off-map speed; from there the truck stays on the network.
                road = roads.nearest_road_cell(*here)
                if road is None:
                    return False, 0.0
                arrived, budget = unit.move_towards(*cell_center(*road), self.offmap_speed, budget)
                if not arrived:
                    return False, 0.0
                self.reset()
                continue
            if not there_on:
                exit_cell = roads.nearest_edge_cell(tx, ty)
                if exit_cell is None:
                    return False, 0.0
                if here == exit_cell:  # at the edge: the straight leg out
                    return unit.move_towards(tx, ty, self.offmap_speed, budget)
                goal = exit_cell
            else:
                goal = (int(ty // CELL_SIZE_M), int(tx // CELL_SIZE_M))
            arrived, budget = self._follow(unit, roads, burning, here, goal, budget)
            if not arrived:
                return False, 0.0
            if there_on:
                if self.reaches and roads.speed[goal] > 0:
                    unit.x, unit.y = tx, ty  # same cell: the point itself (within the cell)
                return True, budget
        return False, budget

    def _follow(
        self,
        unit: Unit,
        roads: RoadGraph,
        burning: np.ndarray,
        here: tuple[int, int],
        goal: tuple[int, int],
        budget: float,
    ) -> tuple[bool, float]:
        """Follow (planning first if needed) the route from `here` to the park cell of `goal`."""
        if goal != self.goal or any(burning[c] for c in self.cells):
            self.cells, park = roads.route(here, goal, burning)
            self.goal, self.reaches = goal, park == goal
        while self.cells and budget > 1e-9:
            cell = self.cells[0]
            a = (int(unit.y // CELL_SIZE_M), int(unit.x // CELL_SIZE_M))
            minutes = roads.step_minutes(a, cell)
            length = float(np.hypot(*(np.array(cell_center(*cell)) - (unit.x, unit.y))))
            speed = max(length / minutes, 1e-6) if minutes > 0 else roads.speed[cell]
            arrived, budget = unit.move_towards(*cell_center(*cell), speed, budget)
            if arrived:
                self.cells.pop(0)
        return not self.cells, budget
