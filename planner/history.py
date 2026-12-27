"""From recorded sales to the past that the rules may learn from."""
import numpy as np

from planner.known import STEADY_SPAN, following

SOLD_IN = 24       # of the last 26 weeks, for a product that sells nearly every week
QUIET_WEEKS = 2    # without a sale before the shelf is suspected
LONGEST = 8        # weeks. After that the product counts as no longer wanted


def empty_shelf(units):
    """Marks the weeks in which the shelf may have been empty.

    A product that sold in 24 of 26 weeks and then sells nothing for two weeks or more is suspicious. The marks end with
    the next sale, or after 8 weeks.
    """
    sold = units > 0
    marks = np.zeros(units.shape, bool)
    products, weeks = units.shape
    if weeks < STEADY_SPAN + QUIET_WEEKS:
        return marks
    before = np.cumsum(np.column_stack([np.zeros(products, int), sold]), axis=1)
    for j in range(STEADY_SPAN, weeks - QUIET_WEEKS + 1):
        steady = before[:, j] - before[:, j - STEADY_SPAN] >= SOLD_IN
        starts = steady & sold[:, j - 1] & ~sold[:, j:j + QUIET_WEEKS].any(1)
        quiet = starts.copy()
        for k in range(j, min(j + LONGEST, weeks)):
            quiet &= ~sold[:, k]
            marks[quiet, k] = True
    return marks


def shelf_marks(sales, t):
    """The marks as they stand on Monday number t, less those of which the buyer said by then that nobody wanted the product."""
    marks = empty_shelf(sales.known(t))
    monday = (sales.weeks + [following(sales.weeks[-1], sales.shut)])[t]
    for product, week, told, empty in sales.shelf:
        if empty or told > monday or product not in sales.products or week not in sales.weeks[:t]:
            continue
        row, j = marks[sales.products.index(product)], sales.weeks.index(week)
        while j < t and row[j]:
            row[j] = False
            j += 1
    return marks


def usable_history(sales, t, marks=None):
    """Ordinary units known on Monday number t. Weeks that must not count as zero are empty (NaN)."""
    everything = sales.known(t)
    history = sales.known(t, ordinary=True)
    sold = everything > 0
    on_sale = np.maximum.accumulate(sold, axis=1)
    history[~on_sale] = np.nan
    if marks is not None:
        history[marks] = np.nan
    return history
