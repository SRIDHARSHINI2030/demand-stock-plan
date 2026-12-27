"""Four groups of products, decided on every Monday from what was known then."""
import numpy as np

NEW, SLOW, MEDIUM, FAST = range(4)
GROUPS = ("new", "slow", "medium", "fast")
SPAN = 26            # weeks
YOUNG = 13           # weeks since the first sale. Until then a product is new
FEW, MANY = 2, 20    # units a week


def group_of(history):
    """`history` has one row for each product and one column for each week, empty where a week does not count."""
    counts = ~np.isnan(history)
    age = np.where(counts.any(1), history.shape[1] - counts.argmax(1), 0)
    number = counts[:, -SPAN:].sum(1)
    week = np.nansum(history[:, -SPAN:], axis=1) / np.maximum(number, 1)
    return np.select([age < YOUNG, week < FEW, week < MANY], [NEW, SLOW, MEDIUM], FAST)


def groups(past):
    """Column t belongs to Monday number t."""
    return np.column_stack([np.zeros(len(past.products), int)] + [group_of(h) for h in past.histories[1:]])
