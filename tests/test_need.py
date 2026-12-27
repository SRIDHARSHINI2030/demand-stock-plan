"""Sales are not demand: very large orders (criterion 8) and shelves that may have been empty (criterion 9)."""
import numpy as np
import pandas as pd
import pytest

from planner.bench import Assumptions, Past, expected, goals, usual_miss
from planner.history import empty_shelf, usable_history
from planner.known import Sales
from planner.reading import SALE
from planner.rules import RULES
from tests.future import CLOSED
from tests.small import morning, shop


def plans(sales):
    past, span = Past(sales), Assumptions().span
    out = []
    for rule in RULES.values():
        said = expected(past, rule, span)
        out.append(goals(past, said, usual_miss(past, said, span), 2.25))
    return np.stack(out)


def test_the_tissue_order_does_not_change_the_plan(rows, sales):
    """10,000 packs for one customer on 23 March 2010. Nobody else bought more than a few hundred."""
    without = Sales(rows[rows.invoice != "502269"], CLOSED)
    monday = sales.weeks.index(pd.Timestamp("2010-03-29"))
    tissues, again = sales.products.index("21984"), without.products.index("21984")
    assert sales.known(monday)[tissues, monday - 1] - without.known(monday)[again, monday - 1] == 10000
    assert np.array_equal(plans(sales)[:, tissues, monday], plans(without)[:, again, monday])


@pytest.mark.parametrize("day", ["2010-06-14", "2010-10-04", "2011-02-07", "2011-06-20"])
def test_added_large_orders_do_not_change_the_plan(rows, sales, day):
    """Fifty products get a very large order in the same week. On the next Monday all plans have to be the same.

    The weeks are tested one at a time. Orders added in many weeks at once can move the plan of a new product by a unit,
    because it borrows its reserve from all products together.
    """
    random = np.random.default_rng(3)
    j = sales.weeks.index(pd.Timestamp(day))
    units = sales.known(j + 1)
    sold = np.flatnonzero((units[:, j] > 0) & (units[:, :j] > 0).any(1))
    chosen = random.permutation(sold)[:50]
    usual = np.median(sales.known(j)[:, -26:], axis=1)      # as the planner sees it on the Monday of that week
    template = rows[rows.use == SALE].iloc[0].to_dict()
    added = [template | dict(invoice=f"9{i:05d}", code=sales.products[i], product=sales.products[i], customer="99999",
                             units=int(max(100, np.ceil(4 * usual[i]))), at=sales.weeks[j] + pd.Timedelta(days=2)) for i in chosen]
    more = Sales(pd.concat([rows, pd.DataFrame(added)], ignore_index=True), CLOSED)
    before, after = plans(sales), plans(more)
    moved = (before[:, :, j + 1] != after[:, :, j + 1]).any(0).sum()
    later = (before[:, chosen, j + 2:] != after[:, chosen, j + 2:]).mean()
    print(f"\n{len(chosen)} very large orders in the week of {day}: {moved} of {len(sales.products):,} products get another plan on the next "
          f"Monday. On all later Mondays {later:.1%} of the plans of these {len(chosen)} products differ")
    assert len(chosen) and moved == 0


def test_planted_gaps_are_found(rows, sales):
    """Takes the sales of two to four weeks out of products that sell nearly every week."""
    random = np.random.default_rng(5)
    sold = sales.known(len(sales.weeks)) > 0
    gaps = {}
    for i in random.permutation(len(sales.products)):
        length = int(random.integers(2, 5))
        weeks = [j for j in range(27, len(sales.weeks) - length)
                 if sold[i, j - 26:j].sum() >= 24 and sold[i, j - 1] and sold[i, j:j + length].all()]
        if weeks:
            gaps[i] = int(random.choice(weeks)), length
        if len(gaps) == 200:
            break
    week = rows["at"].dt.normalize() - pd.to_timedelta(rows["at"].dt.day_of_week, unit="D")
    empty = {(sales.products[i], sales.weeks[k]) for i, (j, length) in gaps.items() for k in range(j, j + length)}
    out = (rows.use == SALE) & np.array([pair in empty for pair in zip(rows["product"], week)])
    shorter = Sales(rows[~out], CLOSED)
    found = 0
    for i, (j, length) in gaps.items():
        marks = empty_shelf(shorter.known(j + length))
        found += marks[shorter.products.index(sales.products[i]), j:j + length].all()
    print(f"\n{len(gaps)} gaps planted, {found} found")
    assert gaps and found >= 0.9 * len(gaps)


def test_the_marks_end_after_eight_weeks():
    units = np.concatenate([np.full(30, 5.0), np.zeros(20)])[None]
    assert np.flatnonzero(empty_shelf(units)[0]).tolist() == list(range(30, 38))


def test_one_quiet_week_is_not_marked():
    units = np.full((1, 40), 5.0)
    units[0, 30] = 0
    assert not empty_shelf(units).any()


def test_weeks_before_the_first_sale_do_not_count():
    sales = Sales(shop((0, "10001", 5), (3, "10002", 8), (4, "10002", 6)), morning(5))
    history = usable_history(sales, 5)
    assert history[0].tolist() == [5, 0, 0, 0, 0]
    assert np.isnan(history[1, :3]).all() and history[1, 3:].tolist() == [8, 6]


@pytest.mark.parametrize("units, large", [(99, False), (100, True)])
def test_very_large_starts_at_100_units(units, large):
    orders = [(w, "10001", 25) for w in range(12)] + [(12, "10001", units)]
    assert Sales(shop(*orders), morning(13)).line_large[-1] == large


def test_a_product_that_always_sells_in_hundreds_has_no_large_orders():
    orders = [(w, "10001", 150) for w in range(20)]
    assert not Sales(shop(*orders), morning(20)).line_large.any()
