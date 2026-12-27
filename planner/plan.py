"""The order list for one Monday. It uses the same steps as the test bench, only for today instead of the past."""
import math

import numpy as np
import pandas as pd

from planner.bench import OWN_MISSES, SPAN, Assumptions, Past
from planner.decide import decide
from planner.groups import GROUPS
from planner.known import WEEK, following


def day(when):
    return f"{when.day} {when:%B}"


def stock_lasts(in_stock, need, span):
    if in_stock == 0:
        return "Nothing in stock"
    weeks = in_stock / (need / span) if need else math.inf
    if weeks < 1:
        return "Stock for less than a week"
    return f"Stock for about {round(weeks)} week{'s' if round(weeks) > 1 else ''}" if weeks <= SPAN else "Stock for more than half a year"


def plan(sales, stock, assume=Assumptions(), kept=None):
    """One line for each product, for the Monday after the last week of `sales`.

    `stock` has the columns product, in_stock and on_the_way. A product that sells but is missing there counts as 0,
    and its line says so. `kept` holds the models that were trained before.
    """
    past, span = Past(sales), assume.span
    t = len(past.weeks)
    monday = following(past.weeks[-1])
    decided = decide(sales, past, span, [t], kept=kept)
    goal = decided.goal[:, t].astype(int)
    need = np.where(goal > 0, np.nan_to_num(decided.said[:, t]).round(), 0).astype(int)

    lines = pd.DataFrame(dict(product=past.products, price=past.price, need=need, reserve=goal - need, goal=goal))
    lines["group"] = np.array(GROUPS)[decided.group[:, t]]
    for end, units in (("low", decided.low[:, t]), ("high", decided.high[:, t])):
        lines[end] = pd.array(np.where(goal > 0, units, np.nan), "Int64")
    all_cancelled = past.first_week >= t
    lines["sells"] = past.need[:, max(0, t - SPAN):t].any(1) & ~all_cancelled
    lines = lines.merge(stock[["product", "in_stock", "on_the_way"]], on="product", how="left")
    lines["counted"] = lines.in_stock.notna()
    lines[["in_stock", "on_the_way"]] = lines[["in_stock", "on_the_way"]].fillna(0).astype(int)
    lines["suggested"] = (lines.goal - lines.in_stock - lines.on_the_way).clip(lower=0)

    marks = past.marks[t][:, -SPAN // 2:]
    recent = past.weeks[-(SPAN // 2):]
    young = t - past.first_week < OWN_MISSES + span
    until = following(past.coming(t, span)[-1])
    why = []
    for i, line in enumerate(lines.itertuples()):
        lasts = stock_lasts(line.in_stock, line.need, span)
        if all_cancelled[i]:
            words = "Every order so far was cancelled"
        elif not line.sells:
            words = f"No ordinary sale in the last {SPAN} weeks"
        elif not line.counted:
            words = "Not in the stock count, so counted as 0. Please check"
        elif marks[i].any():
            empty = [recent[j] for j in np.flatnonzero(marks[i])]
            words = f"{lasts}. Nothing sold from {day(empty[0])} to {day(empty[-1] + WEEK - pd.Timedelta(days=1))}, the shelf may have been empty"
        elif young[i]:
            words = f"{lasts}. New since the week of {day(past.weeks[past.first_week[i]])}, reserve taken from other products"
        elif line.suggested == 0:
            words = f"Enough until {day(until)}"
        else:
            words = lasts
        why.append(words)
    lines["why"] = why
    return monday, until, lines


def large_orders(sales):
    """The very large order lines of the last week. They are not in the plan."""
    t = len(sales.weeks)
    now = np.flatnonzero((sales.line_week == t - 1) & sales.line_large)
    usual = np.median(sales.known(t - 1)[:, -SPAN:], axis=1) if t > 1 else np.zeros(sales.shape[0])
    taken_back = np.bincount(sales.part_line, sales.part_units, len(sales.lines))
    return pd.DataFrame(dict(product=sales.lines["product"].to_numpy()[now], units=(sales.line_units - taken_back)[now].astype(int),
                             usual=usual[sales.line_product[now]].round().astype(int), customer=sales.lines.customer.to_numpy()[now]))
