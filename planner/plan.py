"""The order list for one Monday. It uses the same steps as the test bench, only for today instead of the past."""
import math

import numpy as np
import pandas as pd

from planner.bench import OWN_MISSES, SPAN, Assumptions, Past, waits
from planner.decide import RESERVES, decide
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


def latest_gap(past, row):
    """First and last week of the latest gap in which the shelf may have been empty, if it reaches into the last 13 weeks."""
    last = len(row) - 1
    while last >= 0 and not row[last]:
        last -= 1
    if last < max(0, len(row) - SPAN // 2):
        return None, None
    first = last
    while first and row[first - 1]:
        first -= 1
    return past.weeks[first], past.weeks[last]


def plan(sales, stock, assume=Assumptions(), kept=None, reserves=RESERVES):
    """One line for each product, for the Monday after the last week of `sales`.

    `stock` has the columns product, in_stock and on_the_way. A product that sells but is missing there counts as 0,
    and its line says so. `kept` holds the models that were trained before.
    """
    past, span = Past(sales), assume.span
    t = len(past.weeks)
    monday = following(past.weeks[-1], sales.shut)
    decided = decide(sales, past, span, [t], reserves, kept)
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
    on_hand, buy = (lines.in_stock + lines.on_the_way).to_numpy(), past.price * (1 - assume.margin)
    small = waits(lines.suggested.to_numpy(), on_hand, decided.said[:, t], buy, assume)
    lines["waits"] = small & lines.counted.to_numpy()
    lines.loc[lines.waits, "suggested"] = 0

    young = t - past.first_week < OWN_MISSES + span
    until = following(past.coming(t, span)[-1], sales.shut)
    gaps = [latest_gap(past, row) for row in past.marks[t]]
    lines["gap"] = [first for first, _ in gaps]
    why = []
    for i, line in enumerate(lines.itertuples()):
        lasts = stock_lasts(line.in_stock, line.need, span)
        if all_cancelled[i]:
            words = "Every order so far was cancelled"
        elif not line.sells:
            words = f"No ordinary sale in the last {SPAN} weeks"
        elif not line.counted:
            words = "Not in the stock count, so counted as 0. Please check"
        elif gaps[i][0] is not None:
            first, last = gaps[i]
            words = f"{lasts}. Nothing sold from {day(first)} to {day(last + WEEK - pd.Timedelta(days=1))}, the shelf may have been empty"
        elif young[i]:
            words = f"{lasts}. New since the week of {day(past.weeks[past.first_week[i]])}, reserve taken from other products"
        elif line.waits:
            words = f"The likely need is covered. The rest is worth less than £{assume.smallest:,.0f} and waits"
        elif line.suggested == 0:
            words = f"Enough until {day(until)}"
        else:
            words = lasts
        why.append(words)
    lines["why"] = why
    return monday, until, lines


def large_orders(sales):
    """The very large order lines of the last week, and what each customer did before. They are not in the plan."""
    t = len(sales.weeks)
    customers, products = sales.lines.customer.to_numpy(), sales.lines["product"].to_numpy()
    before = sales.line_large & (sales.line_week < t - 1) & (customers != "")
    now = np.flatnonzero((sales.line_week == t - 1) & sales.line_large)
    usual = np.median(sales.known(t - 1)[:, -SPAN:], axis=1) if t > 1 else np.zeros(sales.shape[0])
    taken_back = np.bincount(sales.part_line, sales.part_units, len(sales.lines))
    found = []
    for i in now:
        same = before & (customers == customers[i])
        again = same & (products == products[i])
        found.append(dict(invoice=sales.lines.invoice[i], product=products[i], customer=customers[i],
                          units=int(sales.line_units[i] - taken_back[i]), usual=int(round(usual[sales.line_product[i]])),
                          before=int(same.sum()), again=int(again.sum()),
                          last=sales.weeks[int(sales.line_week[again].max())] if again.any() else None))
    return pd.DataFrame(found, columns=["invoice", "product", "customer", "units", "usual", "before", "again", "last"])
