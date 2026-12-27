"""The same sums as in planner/, written a second time with plain loops, dates and one product after the other.

Slow on purpose and without anything from planner except the names of the uses. If both give the same pounds, a mistake
would have to be made twice in two different ways.
"""
import math
import statistics
from collections import defaultdict
from datetime import date, timedelta

SHUT = {date(2009, 12, 28), date(2010, 12, 27)}


def monday(day):
    return day - timedelta(days=day.weekday())


class Product:
    def __init__(self, code):
        self.code = code
        self.lines = []       # [week, units, value, customer, moment, very large]
        self.returned = []    # (line, units, week it came)


def collect(rows, until):
    """Order lines and cancellations of each product, up to the day `until`."""
    products, invoices = {}, {}
    records = sorted((r for r in rows.itertuples() if r.at.date() < until and r.use in ("sale", "cancellation")), key=lambda r: r.at)
    for r in records:
        if r.use != "sale":
            continue
        p = products.setdefault(r.product, Product(r.product))
        week = monday(r.at.date())
        key = r.invoice, r.product, week
        if key not in invoices:
            invoices[key] = [week, 0, 0.0, r.customer, r.at, False]
            p.lines.append(invoices[key])
        invoices[key][1] += r.units
        invoices[key][2] += r.units * r.price
    left = {id(line): line[1] for p in products.values() for line in p.lines}
    for r in records:
        if r.use != "cancellation" or r.product not in products or not r.customer:
            continue
        units = -r.units
        mine = [x for x in products[r.product].lines if x[3] == r.customer and x[4] <= r.at and left[id(x)] > 0]
        same = [x for x in mine if left[id(x)] == units]
        enough = [x for x in mine if left[id(x)] >= units]
        for x in [same[-1]] if same else [enough[-1]] if enough else mine[::-1]:
            part = min(units, left[id(x)])
            left[id(x)] -= part
            units -= part
            products[r.product].returned.append((x, part, monday(r.at.date())))
            if units == 0:
                break
    return products


def seen_from(p, day, weeks, ordinary):
    """Units in each week before `day`, as anybody could know them on that morning."""
    units = defaultdict(float)
    for x in p.lines:
        if x[0] < day and not (ordinary and x[5]):
            units[x[0]] += x[1]
    for x, part, came in p.returned:
        if came < day and not (ordinary and x[5]):
            units[x[0]] -= part
    return [units[w] for w in weeks if w < day]


def find_large(p, weeks):
    for j, week in enumerate(weeks):
        mine = [x for x in p.lines if x[0] == week]
        if j < 8 or not any(x[1] >= 100 for x in mine):
            continue
        usual = statistics.median(seen_from(p, week, weeks, False)[-26:])
        for x in mine:
            x[5] = x[1] >= 100 and x[1] >= 4 * usual


def suspicious(units):
    """The weeks in which the shelf may have been empty."""
    out, j = set(), 26
    while j + 1 < len(units):
        steady = sum(u > 0 for u in units[j - 26:j]) >= 24
        if steady and units[j - 1] > 0 and units[j] <= 0 and units[j + 1] <= 0:
            k = j
            while k < len(units) and units[k] <= 0 and k < j + 8:
                out.add(k)
                k += 1
            j = k
        else:
            j += 1
    return out


def say(rule, past, weeks, span):
    """`past` holds units, or None for a week that does not count."""
    counted = [u for u in past if u is not None]
    if not counted:
        return None
    if rule == "last":
        last = counted[-span:]
        return sum(last) / len(last) * span
    if isinstance(rule, float):
        level = counted[0]
        for u in counted[1:]:
            level = (1 - rule) * level + rule * u
        return level * span
    last = counted[-rule:]
    return sum(last) / len(last) * span


def group(past):
    """0 new, 1 slow, 2 medium, 3 fast."""
    counted = [u for u in past[-26:] if u is not None]
    week = sum(counted) / len(counted) if counted else 0
    begun = next((j for j, u in enumerate(past) if u is not None), len(past))
    return 0 if len(past) - begun < 13 else 1 if week < 2 else 2 if week < 20 else 3


def costs(rows, until, start, rule, reserve, margin=0.5, storage=0.25, delivery=2):
    """`reserve` is one number, or four for new, slow, medium and fast products."""
    span = delivery + 1
    products = collect(rows, until)
    weeks, w = [], min(x[0] for p in products.values() for x in p.lines)
    while w < until:
        if w not in SHUT:
            weeks.append(w)
        w += timedelta(days=7)
    first_day = weeks.index(start)
    mornings = weeks + [until]
    for p in products.values():
        find_large(p, weeks)
        p.need = [seen_from(p, mornings[j + 1], weeks, True)[j] for j in range(len(weeks))]
        p.said, p.misses, p.own, p.group = ([None] * len(mornings) for _ in range(4))
        for t in range(1, len(mornings)):
            everything = seen_from(p, mornings[t], weeks, False)
            ordinary = seen_from(p, mornings[t], weeks, True)
            marks = suspicious(everything)
            begun = next((j for j, u in enumerate(everything) if u > 0), len(everything))
            past = [None if j < begun or j in marks else u for j, u in enumerate(ordinary)]
            p.said[t], p.group[t] = say(rule, past, weeks, span), group(past)
            if t > span and p.said[t - span] is not None and not marks & set(range(t - span, t)):
                p.misses[t] = sum(p.need[t - span:t]) - p.said[t - span]
            recent = [m for m in p.misses[max(0, t - 51):t + 1] if m is not None]
            if len(recent) >= 4:
                p.own[t] = math.sqrt(sum(m * m for m in recent) / len(recent))
        sold = [x for x in p.lines if not x[5]]
        p.price = sum(x[2] for x in sold) / sum(x[1] for x in sold) if sold else 0
    relation = {}
    for t in range(first_day - delivery, len(weeks)):
        known = [p for p in products.values() if p.own[t] is not None and p.said[t] and any(p.need[max(0, t - 26):t])]
        relation[t] = math.fsum(p.own[t] for p in known) / math.fsum(p.said[t] for p in known)

    missed = kept = cleared = 0.0
    for p in products.values():
        on_hand, idle, arriving = 0, 0, defaultdict(float)
        whole = seen_from(p, until, weeks, False)
        begun = next((j for j, u in enumerate(whole) if u > 0), len(whole))
        buy = p.price * (1 - margin)
        for t in range(first_day - delivery, len(weeks)):
            on_hand += arriving.pop(t, 0)
            goal = 0
            if p.said[t] is not None and any(p.need[max(0, t - 26):t]):
                usual = p.own[t] if p.own[t] is not None else relation[t] * p.said[t]
                times = reserve if isinstance(reserve, float) else reserve[p.group[t]]
                goal = math.ceil(round(p.said[t] + times * usual, 6))
            arriving[t + delivery] = max(goal - on_hand - sum(arriving.values()), 0)
            if t < first_day:
                continue
            sold = min(on_hand, p.need[t])
            if t > begun + delivery:
                missed += (p.need[t] - sold) * p.price * margin
            on_hand -= sold
            idle = 0 if p.need[t] > 0 else idle + 1
            kept += on_hand * buy * storage / 52
            if idle >= 26:
                cleared += on_hand * buy / 2
                on_hand = 0
        after, w = [], until
        while len(after) < 26:
            if w not in SHUT:
                after.append(w)
            w += timedelta(days=7)
        last_year = [weeks.index(x - timedelta(days=364)) for x in after if x - timedelta(days=364) in weeks]
        window = last_year if len(last_year) >= 25 and begun <= last_year[0] else range(len(weeks) - 26, len(weeks))
        cleared += max(on_hand - sum(p.need[j] for j in window), 0) * buy / 2
    return missed, kept, cleared
