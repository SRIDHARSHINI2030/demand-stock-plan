# Demand forecast and stock plan

A gift shop that sells online buys too much of some products and runs out of others. Every Monday the buyer needs a list: what to
order, how many, and why. This project builds that list from the shop's past sales and proves in pounds, on past weeks, whether it is
worth following.

Self-directed work to a simulated client brief. The shop "Marlowick Gifts" is made up. The sales are real public data from another shop.
They contain no stock, no purchase prices and no delivery times, so margin, storage cost and delivery time are assumptions.

## State

Milestone 1 of 5: the data is clean, the test against future information works, and the simple rules are measured. There is no model yet
and no page for the buyer.

## Run it

Python 3.13 is needed.

```
python -m venv .venv
.venv\Scripts\activate            on Windows
source .venv/bin/activate         on Linux or a Mac
pip install -r requirements-dev.txt
pytest
```

The tests use a small part of the sales, which is in the repository. For the real numbers put the sales file into `data`
(see `data/README.md`) and run:

```
mkdir logs
python -m scripts.yardstick data/online+retail+ii.zip logs       about 3 minutes
pytest --file data/online+retail+ii.zip                          the same tests with the whole file, about 20 minutes
```

## How it works

| File | What it does |
|---|---|
| `planner/reading.py` | Reads the file and gives every row one use: sale, cancellation, stock correction, not a product, and so on |
| `planner/known.py` | Answers one question: what did the shop know on this Monday? Finds very large orders |
| `planner/history.py` | Marks weeks in which the shelf may have been empty, and weeks before a product was on sale |
| `planner/rules.py` | The simple rules that a model has to beat |
| `planner/bench.py` | The test bench: orders every Monday of the past, delivery, sales, and the cost of too much and too little |

Three things are easy to get wrong here:

- **Nothing from the future.** Four out of five cancellations come in a later week than the order. Each one counts from the day it came.
  `tests/test_future.py` deletes the future and then replaces it by nonsense, for 20 Mondays, and every decision has to stay exactly the
  same. The test is also run with two mistakes built in and has to notice both.
- **Sales are not demand.** A few very large orders are planned separately, and suspicious weeks without sales are not learnt as zero.
- **The same help for every rule.** Each rule gets a reserve, chosen in the same way. Without one, a simple rule costs more than twice as
  much, and any model would look like a success.

## How it is tested

`tests/plain.py` works out the cost a second time with plain loops and shares no code with the bench. Both have to agree to the penny.
The sums of the file are compared with a second program that reads Excel. Small examples are worked out by hand.

## Limits

- The last 13 full weeks of the file, from 5 September 2011, are not used before the final run.
- The two years hold one whole autumn before that. Nothing here is a rule about Christmas.
- How much would have been sold from an empty shelf is unknown.
- Units that customers sent back do not go back on the shelf in the test bench.
- The file does not say whether its prices include VAT.

## Data

Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D. Licence: CC BY 4.0.
