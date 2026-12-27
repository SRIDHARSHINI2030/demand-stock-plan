"""What the shop decides on every Monday: how much will be wanted, within which range, and how much stock it wants to have.

The order list and the test bench both use this, so a list never differs from what was tested.
"""
from dataclasses import dataclass

import numpy as np

from planner.bench import SPAN, expected, goals, usual_miss
from planner.groups import GROUPS, SLOW, groups
from planner.model import Seen, learnt_miss
from planner.rules import RULES

RULE = "smoothed, weight 0.4"        # the best simple rule on the open weeks
RESERVES = (1.25, 1.75, 1.75, 2.25)  # times the usual miss: new, slow, medium, fast. See docs/decisions.md
INSIDE = 0.80                        # share of the cases in which the range should be right
TAILS = np.arange(0.02, 0.40, 0.01)  # how much may be cut off at each end
FEWEST = 50                          # finished forecasts of a group. With fewer no range is given


@dataclass
class Decided:
    """One row for each product, one column for each Monday."""
    said: np.ndarray       # units wanted until the next order is there, most likely
    group: np.ndarray
    usual: np.ndarray      # how far off the forecast usually is, the measure for the reserve
    goal: np.ndarray       # stock wanted on hand and on the way after ordering
    low: np.ndarray
    high: np.ndarray


def selling(past, t):
    return past.need[:, max(0, t - SPAN):t].any(1)


def ends(said, miss, lower, upper):
    """Whole units, never below 0, and the forecast itself is always inside."""
    low = np.maximum(np.floor(np.round(np.minimum(said + lower * miss, said), 6)), 0)
    return low, np.ceil(np.round(np.maximum(said + upper * miss, said), 6))


def ranges(past, said, miss, group, span, mondays):
    """A range for each forecast, as wide as it had to be in the last 26 finished forecasts of the same group.

    The ends are a multiple of the learnt miss. The multiple is the one with which 80 of 100 finished forecasts would have
    been right. A product that sells nothing in most weeks cannot fall below 0, so the lower end alone would never be wrong,
    and the upper end is set lower instead.
    """
    low, high = np.full(said.shape, np.nan), np.full(said.shape, np.nan)
    for t in mondays:
        for g in range(len(GROUPS)):
            cases = []
            for s in range(max(1, t - span - SPAN + 1), t - span + 1):
                use = selling(past, s) & (group[:, s] == g) & ~np.isnan(said[:, s]) & (miss[:, s] > 0)
                cases.append(np.array([said[use, s], miss[use, s], past.need[use, s:s + span].sum(1)]))
            if not cases or sum(c.shape[1] for c in cases) < FEWEST:
                continue
            was, off, real = np.concatenate(cases, axis=1)
            at = np.quantile((real - was) / off, np.concatenate([TAILS, 1 - TAILS])).reshape(2, -1).T
            right = [np.mean((real >= a) & (real <= b)) for a, b in (ends(was, off, *pair) for pair in at)]
            chosen = at[np.argmin(np.abs(np.array(right) - INSIDE))]
            now = selling(past, t) & (group[:, t] == g) & ~np.isnan(said[:, t])
            low[now, t], high[now, t] = ends(said[now, t], miss[now, t], *chosen)
    return low, high


def decide(sales, past, span, mondays=None, reserves=RESERVES, kept=None):
    """Forecast, range and wanted stock for the given Mondays, all of them if none are named. `kept` holds trained models."""
    last = len(past.weeks)
    mondays = range(1, last + 1) if mondays is None else mondays
    said = expected(past, RULES[RULE], span)
    own = usual_miss(past, said, span)
    learnt = learnt_miss(Seen(sales, past, span), said, own, start=max(1, min(mondays) - span - SPAN), kept=kept)
    group = groups(past)
    # A slow product has too few sales to know its own miss well, so it takes the middle between its own and the learnt one.
    usual = np.where(group == SLOW, np.sqrt(own * learnt), own)
    goal = goals(past, said, usual * np.array(reserves)[group], 1)
    low, high = ranges(past, said, learnt, group, span, mondays)
    return Decided(said, group, usual, goal, low, high)
