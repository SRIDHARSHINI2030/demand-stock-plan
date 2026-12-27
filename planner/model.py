"""How far off is a forecast usually? One model learns it from all products together.

A product that sells twice a month has too few sales of its own to answer that. The model looks at every product on every
earlier Monday: what the shop knew on that day, what the rule forecast, and how far off it was in the end.

A forecast on Monday number s for 3 weeks is an example from Monday number s + 3 on. The model is trained again every four
weeks, and only with examples that were over by then.
"""
import hashlib

import lightgbm
import numpy as np

from planner.bench import SPAN
from planner.rules import smoothed

FIRST_EXAMPLE = 8      # Mondays before this one have too little past
FIRST_TRAINING = 20    # until then each product has only its own misses
EVERY = 4              # weeks between two trainings
ENOUGH = 1000          # examples. With fewer nothing is learnt
LARGEST = 10           # times the usual week. More is cut, or a handful of examples would rule the training
ROUNDS = 100
SETTINGS = dict(objective="tweedie", learning_rate=0.05, num_leaves=31, min_data_in_leaf=300, feature_fraction=0.8, bagging_fraction=0.8,
                bagging_freq=1, lambda_l2=1.0, seed=1, deterministic=True, force_row_wise=True, verbosity=-1)


def average(units, counts, first, last):
    """Average for each product over the weeks from `first` up to, not with, `last`. Only weeks that count."""
    first = max(first, 0)
    number = counts[:, first:last].sum(1)
    return np.divide(units[:, first:last].sum(1), number, out=np.full(len(units), np.nan), where=number > 0)


class Seen:
    """What the shop knew on each Monday, as numbers that a model can learn from. Worked out once for each Monday."""

    def __init__(self, sales, past, span):
        self.sales, self.past, self.span = sales, past, span
        self.orders = sales.orders()
        self.kept = {}

    def on(self, t):
        """For Monday number t: the inputs of all products, the usual week of each, its price, and which ones sell."""
        if t not in self.kept:
            self.kept[t] = self._on(t)
        return self.kept[t]

    def _on(self, t):
        history, price = self.past.histories[t], np.maximum(self.sales.prices(t), 0.01)
        counts, units = ~np.isnan(history), np.nan_to_num(history)
        usual = np.maximum(np.nan_to_num(average(units, counts, t - SPAN, t)), 1 / SPAN)
        selling = self.past.need[:, max(0, t - SPAN):t].any(1) & counts.any(1)
        shop = (units * price[:, None]).sum(0)
        inputs = self.inputs(t, history, units, counts, usual, price, shop)
        return np.column_stack(list(inputs.values())).astype(np.float32), usual, price, selling

    def inputs(self, t, history, units, counts, usual, price, shop):
        weeks = slice(max(0, t - 13), t)
        orders, sold = self.orders[:, weeks].sum(1), units > 0
        level = np.nan_to_num(average(units, counts, t - 13, t))[:, None]
        marks = self.past.marks[t]
        own = {f"last {k}": average(units, counts, t - k, t) / usual for k in (1, 2, 3, 6, 13)}
        own["smoothed"] = smoothed(0.4)(history, None, [None]) / usual
        own["highest"] = np.where(counts[:, weeks].any(1), units[:, weeks].max(1), np.nan) / usual
        own["spread"] = np.sqrt(average((units - level) ** 2, counts, t - 13, t)) / usual
        own["weeks with sales"] = average(sold.astype(float), counts, t - 13, t)
        own["weeks since a sale"] = np.where(sold.any(1), np.argmax(sold[:, ::-1], axis=1), t)
        own["usual week"] = np.log(usual)
        own["age"] = np.where(counts.any(1), t - np.argmax(counts, axis=1), 0)
        own["price"] = np.log(price)
        own["orders"] = orders / 13
        own["units an order"] = units[:, weeks].sum(1) / np.maximum(orders, 1) / usual
        own["empty shelf"] = marks[:, -8:].sum(1) if marks is not None else np.zeros(len(units))
        for k in (1, 3, 6):
            own[f"shop, last {k}"] = np.full(len(units), shop[-k:].mean() / shop[-SPAN:].mean())
        return own

    def examples(self, t, answer, more=()):
        """All examples whose weeks were over on Monday number t. `answer(s)` gives the answers of Monday number s, in units."""
        inputs, answers, weights = [], [], []
        for s in range(FIRST_EXAMPLE, t - self.span + 1):
            now, usual, price, selling = self.on(s)
            use = selling & ~np.isnan(answer(s))
            if self.past.marks[t] is not None:
                use &= ~self.past.marks[t][:, s:s + self.span].any(1)
            size = usual * self.span
            inputs.append(self.with_more(now, more, s, size)[use])
            answers.append(np.minimum(answer(s) / size, LARGEST)[use])
            weights.append((usual * price)[use])
        return np.concatenate(inputs), np.concatenate(answers), np.concatenate(weights)

    @staticmethod
    def with_more(now, more, t, size):
        return np.column_stack([now, *(m[:, t] / size for m in more)]).astype(np.float32) if len(more) else now


trained = {}


def train(inputs, answers, weights, settings=SETTINGS, rounds=ROUNDS, kept=None):
    """The same examples and settings always give the same model, so each one is trained once and kept as text."""
    kept = trained if kept is None else kept
    recipe = repr((lightgbm.__version__, sorted(settings.items()), rounds)).encode()
    key = hashlib.sha256(inputs.tobytes() + answers.tobytes() + weights.tobytes() + recipe).hexdigest()
    words = kept.get(key)
    if words is None:
        words = lightgbm.train(settings, lightgbm.Dataset(inputs, answers, weight=weights / weights.mean()), rounds).model_to_string()
        kept[key] = words
    return lightgbm.Booster(model_str=words)


def training_day(t):
    return FIRST_TRAINING + (t - FIRST_TRAINING) // EVERY * EVERY


def learnt_miss(seen, said, own, start=1, kept=None):
    """How far off the forecast `said` usually is, learnt from all products. Column t belongs to Monday number t.

    `own` is the usual miss of each product by itself. It stands in as long as there is too little to learn from.
    """
    past, span = seen.past, seen.span
    out = own.copy()

    def miss(s):
        return np.abs(past.need[:, s:s + span].sum(1) - said[:, s])

    day = model = None
    for t in range(max(start, FIRST_TRAINING), said.shape[1]):
        if training_day(t) != day:
            day = training_day(t)
            examples = seen.examples(day, miss, (said, own))
            model = train(*examples, kept=kept) if len(examples[0]) >= ENOUGH else None
        if model is None:
            continue
        now, usual, _, selling = seen.on(t)
        size = usual * span
        use = selling & ~np.isnan(said[:, t])
        out[use, t] = np.maximum(model.predict(seen.with_more(now, (said, own), t, size)[use]), 0) * size[use]
    return out
