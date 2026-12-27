# Demand forecast and stock plan

A gift shop that sells online buys too much of some products and runs out of others. Every Monday the buyer needs a list: what to
order, how many, and why. This project builds that list from the shop's past sales and proves in pounds, on past weeks, whether it is
worth following.

Self-directed work to a simulated client brief. The shop "Marlowick Gifts" is made up. The sales are real public data from another shop.
They contain no stock, no purchase prices and no delivery times, so margin, storage cost and delivery time are assumptions.

## State

Milestone 3 of 5: the buyer can go through a whole Monday. Sign in, bring the week's sales and the stock count, get an order list with a
range and a reason on each line, change quantities, download it for Excel. The owner's page for margin, storage cost and delivery time comes in
milestone 4.

Four attempts to forecast with a machine learning model cost more than a simple smoothed average, so the average makes the forecast. A model is
used where it helped: it learns how far off a forecast usually is. That gives the range, and the reserve of slow products. The plan costs
414,977 pounds in the 52 open weeks, 5.5 % less than the best simple rule. Most of that comes from a better reserve and not from the model. All
of it is in [docs/comparison.md](docs/comparison.md), and how it was judged was written down before the first model was trained. The plan was
picked on these weeks, so the real test is still to come: 13 weeks that nobody has used yet.

![The order list of a Monday](docs/pictures/monday.png)

## Run it

Python 3.13 is needed.

```
python -m venv .venv
.venv\Scripts\activate            on Windows
source .venv/bin/activate         on Linux or a Mac
pip install -r requirements-dev.txt
playwright install chromium
pytest
```

The tests use a small part of the sales, which is in the repository. For everything else put the sales file into `data`
(see `data/README.md`). To open the pages:

```
python -m web.setup data/online+retail+ii.zip 2011-08-22             asks for a buyer, an owner and two passwords
python -m scripts.demo_files data/online+retail+ii.zip 2011-08-22 demo
uvicorn web.main:app
```

Open http://127.0.0.1:8000, sign in and bring the two files from the folder `demo`. The sales in them are real. The stock count is generated,
because the sales file has none: it is what the test bench would have on the shelf that Monday.

For the numbers of the test bench:

```
mkdir logs
python -m scripts.yardstick data/online+retail+ii.zip logs       about 3 minutes
python -m scripts.compare data/online+retail+ii.zip logs         models against simple rules, about 20 minutes
python -m scripts.every_monday data/online+retail+ii.zip         the list of every Monday against the bench, about 20 minutes
pytest --file data/online+retail+ii.zip                          the same tests with the whole file, about 45 minutes
```

## How it works

| File | What it does |
|---|---|
| `planner/reading.py` | Reads the file and gives every row one use: sale, cancellation, stock correction, not a product, and so on |
| `planner/known.py` | Answers one question: what did the shop know on this Monday? Finds very large orders |
| `planner/history.py` | Marks weeks in which the shelf may have been empty, and weeks before a product was on sale |
| `planner/rules.py` | The simple rules that a model has to beat |
| `planner/bench.py` | The test bench: orders every Monday of the past, delivery, sales, and the cost of too much and too little |
| `planner/groups.py` | New, slow, medium and fast products, decided on each Monday |
| `planner/model.py` | One model for all products. It learns how far off a forecast usually is |
| `planner/decide.py` | What is decided on a Monday: forecast, range, reserve and the stock wanted. Used by the list and the test bench |
| `planner/plan.py` | The order list of one Monday, made with the steps of the test bench, and the reason for each line |
| `web/store.py` | SQLite: every sales row with the day it came, stock counts, lists, and who changed which quantity |
| `web/app.py` | The pages. Every address needs a sign-in |
| `web/work.py` | Makes a list outside of the request, one at a time. A list that was interrupted is made again |
| `web/excel.py` | The order list as an Excel file |

Three things are easy to get wrong here:

- **Nothing from the future.** Four out of five cancellations come in a later week than the order. Each one counts from the day it came.
  `tests/test_future.py` deletes the future and then replaces it by nonsense, for 20 Mondays, and every decision has to stay exactly the
  same. The test is also run with three mistakes built in, one of them in the training of the model, and has to notice each.
- **Sales are not demand.** A few very large orders are planned separately, and suspicious weeks without sales are not learnt as zero.
- **The same help for every rule.** Each rule gets a reserve, chosen in the same way. Without one, a simple rule costs more than twice as
  much, and any model would look like a success.

## How it is tested

`tests/plain.py` works out the cost a second time with plain loops and shares no code with the bench. Both have to agree to the penny.
The sums of the file are compared with a second program that reads Excel. Small examples are worked out by hand.

For ten Mondays the order list is compared with what the test bench would order. A browser goes through a whole Monday, compares every cell of
the page with the Excel file, and checks each page for WCAG 2.2 AA at desktop and phone width. Fourteen damaged files are turned down without a
trace in the store.

## Limits

- The last 13 full weeks of the file, from 5 September 2011, are not used before the final run.
- The two years hold one whole autumn before that. Nothing here is a rule about Christmas.
- The plan was picked from about 20 on the same open weeks, so part of its lead is luck.
- The reserves fit the assumed margin, storage cost and delivery time. With other values other reserves are best, see the last table of
  `scripts.compare`.
- How much would have been sold from an empty shelf is unknown.
- Units that customers sent back do not go back on the shelf in the test bench.
- The file does not say whether its prices include VAT.
- Every product is ordered every week if it needs even one unit. The cost of placing and unpacking a small order is not counted.
- The weeks in which the shop is shut are written in `planner/known.py`.
- One wrong but well-formed file cannot be taken back yet.

## Data

Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D. Licence: CC BY 4.0.
