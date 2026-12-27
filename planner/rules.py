"""The simple rules that a model has to beat.

Each rule gets the past of all products (one row for each product, one column for each week, empty where a week does not
count) and says how many units will be wanted in the coming weeks together.
"""
import numpy as np
import pandas as pd

YEAR = pd.Timedelta(days=364)


def average_of_last(history, weeks):
    """Average of the last weeks that count. Empty for a product that has none."""
    counts = ~np.isnan(history)
    from_the_end = np.cumsum(counts[:, ::-1], axis=1)[:, ::-1]
    chosen = counts & (from_the_end <= weeks)
    number = chosen.sum(1)
    total = np.where(chosen, history, 0).sum(1)
    return np.divide(total, number, out=np.full(len(history), np.nan), where=number > 0)


def same_as_last_period(history, past, coming):
    return average_of_last(history, len(coming)) * len(coming)


def average(weeks):
    def rule(history, past, coming):
        return average_of_last(history, weeks) * len(coming)
    return rule


def same_weeks_last_year(history, past, coming):
    """Where there is no last year, the last period stands in."""
    place = {week: j for j, week in enumerate(past)}
    columns = [place[week - YEAR] for week in coming if week - YEAR in place]
    instead = same_as_last_period(history, past, coming)
    if not columns:
        return instead
    last_year = average_of_last(history[:, columns], len(columns)) * len(coming)
    return np.where(np.isnan(last_year), instead, last_year)


def smoothed(weight):
    """Moves the level a little towards every new week. A weight of 0.3 gives the newest week 30 %."""
    def rule(history, past, coming):
        level = np.full(len(history), np.nan)
        for week in history.T:
            level = np.where(np.isnan(level), week, np.where(np.isnan(week), level, level + weight * (week - level)))
        return level * len(coming)
    return rule


RULES = {
    "same as the last period": same_as_last_period,
    "average of 6 weeks": average(6),
    "average of 13 weeks": average(13),
    "same weeks a year ago": same_weeks_last_year,
    "smoothed, weight 0.1": smoothed(0.1),
    "smoothed, weight 0.2": smoothed(0.2),
    "smoothed, weight 0.3": smoothed(0.3),
    "smoothed, weight 0.4": smoothed(0.4),
    "smoothed, weight 0.5": smoothed(0.5),
    "smoothed, weight 0.6": smoothed(0.6),
}
