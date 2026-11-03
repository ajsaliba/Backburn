"""Several fires in one episode (D121): which fire every burning or burned cell belongs to.

The fire engine (`src/fire/spread.py`) only knows cell states; it does not care where a fire came from. With two or more
ignitions in the window we still want to say "fire 2 is out, fire 1 burned 40 ha", for the evaluation (info["fires"])
and the viewer (one label per fire). So this module keeps a label grid next to the fire state:

    label[r, c] = 0      the cell never burned
    label[r, c] = k + 1  the cell was lit by fire k (k = 0 is the first ignition of the scenario)

Rule, applied once per physics minute to the cells that started burning that minute:
1. A cell takes the label of its nearest already-labelled neighbour within 2 cells. Fire spreads to the 16 neighbours
   of the Rothermel stencil, at most 2 cells away, so the cell it came from is in that box. Ties: nearest first, then a
   fixed order. Where two fires meet, each new cell joins one of them; nothing is merged or relabelled afterwards.
2. Repeat 1 while it labels anything: a front can run several cells in one minute (the sub-steps of the engine).
3. What is still unlabelled came from spotting (an ember lands far ahead): it takes the label of the nearest labelled
   cell anywhere, which is the fire whose embers flew there (spots land a few hundred metres downwind).

Cost: a few array lookups per minute on the handful of new cells, so the speed budget is not touched.
"""

from __future__ import annotations

import numpy as np

from src.contract import CELL_AREA_HA, CELL_SIZE_M, CellState

# The 5 × 5 box around a cell without its centre, nearest first (then row, then column): rule 1's search order.
_OFFSETS = sorted(
    ((dr, dc) for dr in range(-2, 3) for dc in range(-2, 3) if (dr, dc) != (0, 0)),
    key=lambda o: (o[0] ** 2 + o[1] ** 2, o),
)


class FireTracker:
    """Label grid of an episode's fires (module docstring). One instance per episode, made in `_setup_world`."""

    def __init__(self, shape: tuple[int, int], ignitions: list[tuple[int, int]], start_min: list[int]):
        self.label = np.zeros(shape, dtype=np.int16)
        self.ignitions = [(int(r), int(c)) for r, c in ignitions]
        self.start_min = [int(t) for t in start_min]
        self.started = [False] * len(self.ignitions)

    def lit(self, k: int) -> None:
        """Fire k was just ignited at its ignition cell. A cell another fire already reached keeps that fire's label
        (fire k then has no cell of its own: it started inside fire j and counts as part of it)."""
        r, c = self.ignitions[k]
        self.started[k] = True
        if self.label[r, c] == 0:
            self.label[r, c] = k + 1

    def spread(self, new_cells: np.ndarray) -> None:
        """Label the cells that started burning this minute (flat indices, `StepResult.newly_burning`)."""
        if new_cells.size == 0:
            return
        h, w = self.label.shape
        rows, cols = np.divmod(new_cells.astype(np.int64), w)
        todo = self.label[rows, cols] == 0  # a cell that burned before (re-lit after water) keeps its fire
        rows, cols = rows[todo], cols[todo]
        while rows.size:  # rules 1 + 2
            found = np.zeros(rows.size, dtype=np.int16)
            for dr, dc in _OFFSETS:
                rr, cc = np.clip(rows + dr, 0, h - 1), np.clip(cols + dc, 0, w - 1)
                found = np.where(found == 0, self.label[rr, cc], found)
            hit = found > 0
            if not hit.any():
                break
            self.label[rows[hit], cols[hit]] = found[hit]
            rows, cols = rows[~hit], cols[~hit]
        if rows.size:  # rule 3: spot fires, nearest labelled cell anywhere
            lr, lc = np.nonzero(self.label)
            if lr.size == 0:
                return
            for r, c in zip(rows, cols, strict=True):
                i = int(np.argmin((lr - r) ** 2 + (lc - c) ** 2))
                self.label[r, c] = self.label[lr[i], lc[i]]

    def summary(self, state: np.ndarray, t_min: int) -> list[dict]:
        """One entry per fire for info["fires"] and the episode file: where and when it started, how much of it
        burns now, how much it has burned (BURNING + BURNED cells, the same area as info["burned_ha"]), and whether
        it is out. Fires that have not started yet are listed with started=False."""
        n = len(self.ignitions)
        burning = np.bincount(self.label[state == CellState.BURNING], minlength=n + 1)
        affected = np.bincount(
            self.label[(state == CellState.BURNING) | (state == CellState.BURNED)], minlength=n + 1
        )
        out = []
        for k, (r, c) in enumerate(self.ignitions):
            started = self.started[k]
            out.append(
                {
                    "id": k + 1,
                    "row": r,
                    "col": c,
                    "x": round((c + 0.5) * CELL_SIZE_M, 1),
                    "y": round((r + 0.5) * CELL_SIZE_M, 1),
                    "start_min": self.start_min[k],
                    "started": bool(started),
                    "burning_cells": int(burning[k + 1]),
                    "burned_ha": round(float(affected[k + 1]) * CELL_AREA_HA, 2),
                    "out": bool(started and burning[k + 1] == 0),
                }
            )
        return out
