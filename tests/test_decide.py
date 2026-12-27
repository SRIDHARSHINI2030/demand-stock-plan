"""Groups, the learnt miss and the range (criteria 5 and 6)."""
import numpy as np
import pytest

from planner import model
from planner.bench import Assumptions, Past, expected, goals, usual_miss
from planner.decide import INSIDE, RESERVES, RULE, decide, ends, selling
from planner.groups import FAST, GROUPS, MEDIUM, NEW, SLOW, group_of
from planner.model import Seen, learnt_miss
from planner.rules import RULES

SPAN = Assumptions().span


@pytest.fixture(scope="module")
def past(sales):
    return Past(sales)


@pytest.fixture(scope="module")
def decided(sales, past):
    return decide(sales, past, SPAN)


def test_groups_by_hand():
    none = np.nan
    history = np.array([
        [none] * 28 + [50.0] * 12,          # sells for 12 weeks
        [none] * 27 + [50.0] * 13,          # one week more
        [90.0] * 14 + [1.0] * 26,           # what was sold earlier than 26 weeks ago does not count
        [90.0] * 14 + [2.0] * 26,
        [90.0] * 14 + [19.9] * 26,
        [90.0] * 14 + [none] * 6 + [20.0] * 20,     # weeks with an empty shelf do not count
        [none] * 40])
    assert group_of(history).tolist() == [NEW, FAST, SLOW, MEDIUM, MEDIUM, FAST, NEW]


def test_ends_are_whole_units_with_the_forecast_inside():
    low, high = ends(np.array([10.0, 0.4, 2.0]), np.array([4.0, 1.0, 1.0]), -0.6, 1.1)
    assert low.tolist() == [7, 0, 1] and high.tolist() == [15, 2, 4]
    # Even if the usual miss was always on one side, the forecast stays inside.
    low, high = ends(np.array([10.0]), np.array([4.0]), -0.9, -0.2)
    assert low.tolist() == [6] and high.tolist() == [10]


def test_the_range_is_right_as_often_as_it_says(past, decided, request):
    """Every range was made on its Monday from finished forecasts only, so this is a fair test on weeks that came later."""
    first, last = 39, len(past.weeks) - SPAN + 1
    assert str(past.weeks[first].date()) == "2010-09-06"
    right = {g: [] for g in range(len(GROUPS))}
    for t in range(first, last):
        sold = past.need[:, t:t + SPAN].sum(1)
        for g in right:
            use = selling(past, t) & (decided.group[:, t] == g) & ~np.isnan(decided.low[:, t])
            right[g] += ((sold >= decided.low[:, t]) & (sold <= decided.high[:, t]))[use].tolist()
    whole = np.mean([x for r in right.values() for x in r])
    print(f"\n{sum(map(len, right.values())):,} ranges, right in {whole:.1%}. "
          + ", ".join(f"{GROUPS[g]} {np.mean(r):.1%}" for g, r in right.items() if r))
    assert abs(whole - INSIDE) <= 0.05
    # The small part of the file has only a handful of new products.
    assert all(0.70 <= np.mean(r) <= 0.90 for r in right.values() if len(r) > 100)


def test_only_slow_products_use_the_learnt_miss(sales, past, decided):
    own = usual_miss(past, decided.said, SPAN)
    learnt = learnt_miss(Seen(sales, past, SPAN), decided.said, own)
    slow = decided.group == SLOW
    assert (decided.usual[~slow] == own[~slow]).all()
    assert np.allclose(decided.usual[slow], np.sqrt(own * learnt)[slow]) and (decided.usual[slow] != own[slow]).any()
    assert (decided.goal == goals(past, decided.said, decided.usual * np.array(RESERVES)[decided.group], 1)).all()
    assert (np.nan_to_num(decided.said) == np.nan_to_num(expected(past, RULES[RULE], SPAN))).all()


def test_one_monday_alone_is_the_same_as_in_a_long_run(sales, past, decided):
    for t in (30, 57, len(past.weeks)):
        alone = decide(sales, past, SPAN, [t])
        for name in ("goal", "usual", "low", "high"):
            a, b = getattr(alone, name)[:, t], getattr(decided, name)[:, t]
            assert np.array_equal(a, b, equal_nan=True), (t, name)


def test_a_kept_model_is_used_again_and_changes_nothing(sales, past, monkeypatch):
    kept, last = {}, len(past.weeks)
    first = decide(sales, past, SPAN, [last], kept=kept)
    assert kept
    count = len(kept)
    monkeypatch.setattr(model.lightgbm, "train", lambda *a, **k: pytest.fail("trained again"))
    again = decide(sales, past, SPAN, [last], kept=kept)
    assert len(kept) == count
    assert np.array_equal(first.goal, again.goal) and np.array_equal(first.high, again.high, equal_nan=True)


def test_too_little_past_gives_no_range_and_the_own_miss(sales, past):
    early = decide(sales, past, SPAN, [3])
    assert np.isnan(early.low[:, 3]).all()
    assert (early.usual[:, 3] == usual_miss(past, early.said, SPAN)[:, 3]).all()
