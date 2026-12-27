"""The test bench: goes through the past Monday by Monday, places the orders of a rule and adds up what they cost."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from planner.history import shelf_marks, usable_history
from planner.known import following
from planner.rules import YEAR

SPAN = 26          # weeks: how long a product counts as selling after its last sale
MEMORY = 52        # finished forecasts: how far back the usual miss looks. A whole year, so that no season is forgotten
OWN_MISSES = 4     # from here on a product has enough misses of its own


@dataclass(frozen=True)
class Assumptions:
    """None of these is in the sales file."""
    margin: float = 0.50         # share of the price
    storage: float = 0.25        # of the purchase value, a year
    delivery: int = 2            # weeks
    lost: float = 1.00           # share of the missed units that are lost for good
    clearing: float = 0.50       # share of the purchase price lost when stock is cleared
    clear_after: int = 26        # weeks without a sale
    smallest: float = 0.0        # pounds. A smaller order waits as long as only the reserve is short

    @property
    def span(self):
        """An order has to last until the next one arrives."""
        return self.delivery + 1


class Past:
    """The past of the shop as seen from every Monday, prepared once for all rules."""

    def __init__(self, sales, use_marks=True):
        self.weeks = sales.weeks
        self.products = sales.products
        self.need = sales.need()
        self.price = sales.prices()
        self.shut = sales.shut
        self.marks = [shelf_marks(sales, t) if t and use_marks else None for t in range(len(self.weeks) + 1)]
        self.histories = [usable_history(sales, t, self.marks[t]) if t else None for t in range(len(self.weeks) + 1)]
        everything = sales.known(len(self.weeks))
        self.first_week = np.where(everything.any(1), (everything > 0).argmax(1), len(self.weeks))

    def coming(self, t, span):
        """The next weeks in which the shop sells, also after the last week with sales."""
        weeks = list(self.weeks[t:t + span])
        while len(weeks) < span:
            weeks.append(following(weeks[-1] if weeks else self.weeks[-1], self.shut))
        return weeks


def expected(past, rule, span, start=1):
    """What the rule expects on every Monday for the next `span` weeks. Column t belongs to Monday number t."""
    said = np.full((len(past.products), len(past.weeks) + 1), np.nan)
    for t in range(start, len(past.weeks) + 1):
        said[:, t] = rule(past.histories[t], past.weeks[:t], past.coming(t, span))
    return said


def usual_miss(past, said, span, memory=MEMORY):
    """How far the rule was usually off, known on every Monday: root mean square of its finished forecasts of the last year.

    A forecast is finished when all its weeks are over. Weeks with a possibly empty shelf say nothing about the rule and
    are left out. A product with fewer than four finished forecasts borrows the relation of all other products together:
    the sum of their misses for each unit forecast. A typical product would be a bad example, because most hardly sell.
    Products that no longer sell are left out of that, or last year's Christmas goods would speak for a new one.
    """
    products, mondays = said.shape
    miss = np.full((products, mondays), np.nan)
    usual = np.zeros((products, mondays))
    for t in range(span + 1, mondays):
        now = past.need[:, t - span:t].sum(1) - said[:, t - span]
        if past.marks[t] is not None:
            now[past.marks[t][:, t - span:].any(1)] = np.nan
        miss[:, t] = now
        recent = miss[:, max(0, t - memory + 1):t + 1]
        number = (~np.isnan(recent)).sum(1)
        own = np.sqrt(np.divide(np.nansum(recent ** 2, axis=1), number, out=np.zeros(products), where=number > 0))
        known = (number >= OWN_MISSES) & (said[:, t] > 0) & past.need[:, max(0, t - SPAN):t].any(1)
        relation = own[known].sum() / said[known, t].sum() if known.any() else 0
        usual[:, t] = np.where(number >= OWN_MISSES, own, relation * np.nan_to_num(said[:, t]))
    return usual


def goals(past, said, usual, reserve):
    """Stock wanted on hand and on the way after ordering. Nothing for products that no longer sell."""
    goal = np.zeros(said.shape)
    for t in range(1, said.shape[1]):
        selling = past.need[:, max(0, t - SPAN):t].any(1) & ~np.isnan(said[:, t])
        goal[selling, t] = np.ceil(np.round(said[selling, t] + reserve * usual[selling, t], 6))
    return goal


def surplus(past, stock, t):
    """Units on the shelf on Monday number t beyond what the next 26 weeks are likely to take.

    Judged by the same 26 weeks a year ago. That way Christmas goods left in December count as left over, and those
    bought in August do not. A product that was not on sale then is judged by its last 26 weeks.
    """
    place = {week: j for j, week in enumerate(past.weeks[:t])}
    year_ago = [place[w - YEAR] for w in past.coming(t, SPAN) if w - YEAR in place]
    likely = past.need[:, max(0, t - SPAN):t].sum(1)
    if len(year_ago) >= SPAN - 1:
        known_then = past.first_week <= year_ago[0]
        likely = np.where(known_then, past.need[:, year_ago].sum(1), likely)
    return np.maximum(stock - likely, 0)


def waits(order, on_hand, said, buy, assume):
    """Small orders that can wait: the likely need is covered, only a part of the reserve is missing."""
    return (order > 0) & (order * buy < assume.smallest) & (on_hand >= np.nan_to_num(said))


def costs(past, goal, start, end, assume=Assumptions(), said=None):
    """What a rule costs from week number `start` up to, not with, `end`: missed margin, storage and clearing.

    One row for each product and one column for each week, and the same for the units that are needed to explain it.
    The shelves are empty at first. The rule fills them with its own first order, placed early enough to arrive on the
    first day that counts. So all stock was bought by the rule itself, and every pound belongs to its own decisions.
    What is likely to be cleared later is booked as a loss at the end. The forecast `said` is needed only for a smallest order.
    """
    n = len(past.products)
    buy = past.price * (1 - assume.margin)
    stock, idle = np.zeros(n), np.zeros(n)
    coming = [np.zeros(n) for _ in range(assume.delivery)]
    found = {name: np.zeros((n, end - start)) for name in ("missed", "storage", "cleared", "wanted", "short", "stock", "ordered", "lines")}
    for t in range(start - assume.delivery, end):
        stock = stock + coming.pop(0)
        on_hand = stock + sum(coming, np.zeros(n))
        order = np.maximum(goal[:, t] - on_hand, 0)
        if assume.smallest:
            order[waits(order, on_hand, said[:, t], buy, assume)] = 0
        coming.append(order)
        if t < start:
            continue
        need = past.need[:, t]
        short = np.maximum(need - stock, 0)
        stock = np.maximum(stock - need, 0)
        idle = np.where(need > 0, 0, idle + 1)
        old = (idle >= assume.clear_after) & (stock > 0)
        # Nobody can have a product in stock before its first sale has led to an order and the order has come.
        orderable = t > past.first_week + assume.delivery
        week = dict(missed=short * past.price * orderable * assume.margin * assume.lost, storage=stock * buy * assume.storage / 52,
                    cleared=stock * buy * old * assume.clearing, wanted=need * past.price * orderable, short=short * past.price * orderable,
                    stock=stock * buy, ordered=order, lines=order > 0)
        for name, values in week.items():
            found[name][:, t - start] = values
        stock = np.where(old, 0, stock)
    found["cleared"][:, -1] += surplus(past, stock, end) * buy * assume.clearing
    return found


def replay(past, goal, start, end, assume=Assumptions(), said=None):
    """The same, added up for each week."""
    weekly = {name: values.sum(0) for name, values in costs(past, goal, start, end, assume, said).items()}
    return pd.DataFrame(dict(week=past.weeks[start:end]) | weekly)


def total(weekly):
    return float(weekly[["missed", "storage", "cleared"]].to_numpy().sum())


RESERVES = np.arange(0, 5.01, 0.25)


def best_reserve(past, rule, start, end, assume=Assumptions()):
    """The reserve with the lowest cost from `start` to `end`. Every rule gets the same choice."""
    said = expected(past, rule, assume.span)
    usual = usual_miss(past, said, assume.span)
    each = [total(replay(past, goals(past, said, usual, r), start, end, assume, said)) for r in RESERVES]
    return float(RESERVES[int(np.argmin(each))]), each


def best_by_group(past, said, usual, group, start, end, assume=Assumptions(), reserves=RESERVES):
    """A reserve for each group of products. One group after the other is improved until nothing gets cheaper."""
    all_goals = [goals(past, said, usual, r) for r in reserves]

    def cost(chosen):
        return total(replay(past, np.choose(np.array(chosen)[group], all_goals), start, end, assume, said))

    chosen = [int(np.argmin([cost([i] * 4) for i in range(len(reserves))]))] * 4
    lowest, before = cost(chosen), None
    while chosen != before:
        before = list(chosen)
        for g in range(4):
            tried = [cost([*chosen[:g], i, *chosen[g + 1:]]) for i in range(len(reserves))]
            if min(tried) < lowest:
                lowest, chosen[g] = min(tried), int(np.argmin(tried))
    return tuple(float(reserves[i]) for i in chosen), lowest
