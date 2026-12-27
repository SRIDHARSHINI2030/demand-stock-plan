"""Two ways to take the future away, and a comparison of everything that is decided on a Monday."""
import numpy as np
import pandas as pd

from planner.bench import Assumptions, Past, expected, goals, usual_miss
from planner.decide import decide
from planner.known import Sales
from planner.reading import CANCELLATION, SALE
from planner.rules import RULES

CLOSED = pd.Timestamp("2011-09-05")   # the weeks from here on are used once, at the very end
RESERVE = 2.25


def without_future(rows, monday):
    return rows[rows["at"] < monday]


def with_nonsense(rows, monday, seed=1):
    """Everything from this Monday on is replaced: other products, customers and units, and orders cancelled at random."""
    random = np.random.default_rng(seed)
    before, after = rows[rows["at"] < monday], rows[rows["at"] >= monday].copy()
    for column in ("product", "customer", "price"):
        after[column] = random.permutation(after[column].to_numpy())
    after["units"] = after["units"] * random.integers(1, 60, len(after))
    after["invoice"] = [f"{i}-changed" for i in after["invoice"]]
    # Cancellations of real orders from before are the most tempting mistake.
    orders = before[(before.use == SALE) & (before.customer != "")].tail(4000)
    undone = orders.sample(min(400, len(orders)), random_state=seed).copy()
    undone["units"], undone["use"] = -undone["units"], CANCELLATION
    undone["invoice"] = "C" + undone["invoice"]
    undone["at"] = monday + pd.to_timedelta(random.integers(0, 6 * 24 * 60, len(undone)), unit="min")
    return pd.concat([before, after, undone], ignore_index=True)


def decisions(rows, until, mondays):
    """For each Monday and product: what every rule says and wants to have in stock, and the plan with its range."""
    sales = Sales(rows, until)
    past, span = Past(sales), Assumptions().span
    place = {str(w.date()): t for t, w in enumerate(past.weeks + [pd.Timestamp(until)])}
    out = {}
    for name, rule in RULES.items():
        said = expected(past, rule, span)
        goal = goals(past, said, usual_miss(past, said, span), RESERVE)
        for monday in mondays:
            t = place[str(monday.date())]
            for i, product in enumerate(past.products):
                if not np.isnan(said[i, t]):
                    out[monday, name, product] = said[i, t], goal[i, t]
    decided = decide(sales, past, span, sorted(place[str(m.date())] for m in mondays))
    for monday in mondays:
        t = place[str(monday.date())]
        for i, product in enumerate(past.products):
            if not np.isnan(decided.said[i, t]):
                whole = [float(m[i, t]) for m in (decided.group, decided.usual, decided.goal, decided.low, decided.high)]
                out[monday, "plan", product] = tuple(None if np.isnan(x) else x for x in whole)
    return out


def differences(a, b, monday):
    """How many decisions of this Monday are not exactly the same. Products that only one side knows count as well."""
    a = {k: v for k, v in a.items() if k[0] == monday}
    b = {k: v for k, v in b.items() if k[0] == monday}
    return len(a), sum(a.get(k) != b.get(k) for k in a.keys() | b.keys())


def twenty_mondays(sales):
    """Spread over the open weeks, from the tenth week to the last."""
    return [sales.weeks[t] for t in np.linspace(10, len(sales.weeks) - 1, 20).round().astype(int)]
