"""Makes the order list of every Monday in the open weeks and compares it with the test bench.

python -m scripts.every_monday data/online+retail+ii.zip
"""
import sys

import numpy as np
import pandas as pd

from planner.bench import Assumptions, Past
from planner.decide import decide
from planner.known import Sales
from planner.plan import plan
from planner.reading import read_sales, sort_rows
from scripts.demo_files import generated_stock

CLOSED = pd.Timestamp("2011-09-05")


def main(source):
    rows = sort_rows(read_sales(source))
    rows = rows[rows["at"] < CLOSED]
    sales = Sales(rows, CLOSED)
    past = Past(sales)
    whole, kept = decide(sales, past, Assumptions().span), {}
    lists = lines_seen = different = wrong_sum = 0
    for t in range(2, len(past.weeks)):
        monday = past.weeks[t]
        known = Sales(rows, monday)
        _, _, lines = plan(known, generated_stock(known), kept=kept)
        place = pd.Series(range(len(past.products)), past.products)[lines["product"]].to_numpy()
        goal = whole.goal[place, t]
        same = goal == lines.goal
        for bench, end in ((whole.low, lines.low), (whole.high, lines.high)):
            same &= np.where(goal > 0, np.nan_to_num(bench[place, t], nan=-1), -1) == end.fillna(-1).astype(int)
        different += int((~same).sum())
        wrong_sum += int((np.maximum(lines.need + lines.reserve - lines.in_stock - lines.on_the_way, 0) != lines.suggested).sum())
        lists, lines_seen = lists + 1, lines_seen + len(lines)
        print(f"{monday:%d %B %Y}: {len(lines):,} lines, {(lines.suggested > 0).sum():,} to order", flush=True)
    print(f"{lists} Mondays, {lines_seen:,} lines, {different} different from the bench, {wrong_sum} with a sum that is not right")
    return different + wrong_sum


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1]) else 0)
