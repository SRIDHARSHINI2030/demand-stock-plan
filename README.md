# Demand forecast and stock plan

A gift shop that sells online buys too much of some products and runs out of others. Every Monday the buyer needs a list: what to
order, how many, and why. This project builds that list from the shop's past sales and proves in pounds, on past weeks, whether it is
worth following.

Self-directed work to a simulated client brief. The shop "Marlowick Gifts" is made up. The sales are real public data from another shop.
They contain no stock, no purchase prices and no delivery times, so margin, storage cost and delivery time are assumptions.

## State

The tool is complete and has had its one test on weeks that nobody had used before.

- **The buyer** signs in, brings the week's sales and the stock count, and gets an order list with a range and a reason on each line. She changes
  quantities, decides about very large orders, says whether a shelf was empty, and downloads the list for Excel. A wrong file can be taken back.
- **The owner** sees what each rule would have cost in the last year. He sets margin, storage cost, delivery time, how many missed sales are lost, a
  smallest order, and the weeks in which the shop is shut. The reserves are then chosen again for these values.

Four attempts to forecast with a machine learning model cost more than a simple smoothed average, so the average makes the forecast. A model is
used where it helped: it learns how far off a forecast usually is. That gives the range, and the reserve of slow products.

| Cost in pounds | 52 open weeks | 13 closed weeks, used once |
|---|---|---|
| The habit: last three weeks again, no reserve | 1,059,807 | 459,254 |
| Best simple rule with a reserve | 439,112 | 125,871 |
| The plan of this tool | 414,977 | 125,175 |

On the weeks it was built with, the plan was 5.5 % cheaper than the best simple rule. On the closed weeks, 5 September to 4 December 2011, it was
0.6 % cheaper. The aim was 5 %, so it is missed, and 0.6 % may be chance. The gain that holds is the one against ordering without a reserve. The
range was right in 78.5 % of 37,074 forecasts, where 75 to 85 was asked for. Why the lead shrank is in [docs/comparison.md](docs/comparison.md),
together with how everything was judged, which was written down before the first model was trained.

![The order list of a Monday](docs/pictures/monday.png)

![One product, with its past, a possibly empty shelf and the way to the number](docs/pictures/product.png)

![The owner's page](docs/pictures/costs.png)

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

To look after it:

```
python -m web.people                          who may sign in. Also: add buyer, password "Priya Shah", stop "Priya Shah"
python -m web.backup D:/copies                a copy of the store, also while somebody works with it
```

The store is one file, `data/planner.db`, or the one named in `DATABASE`. It needs one processor and 2 GB of memory. On a server put a proxy with
https in front and name its address, for example `uvicorn web.main:app --forwarded-allow-ips 10.0.0.5`. Only then does the program know that a
visitor came over https, and sends the cookie over https only. The proxy has to pass on the name of the host, or the program takes every form for
one from another website. How it is protected, what was found and what is left is in [docs/security.md](docs/security.md).

For the numbers of the test bench:

```
mkdir logs
python -m scripts.yardstick data/online+retail+ii.zip logs       about 3 minutes
python -m scripts.compare data/online+retail+ii.zip logs         models against simple rules, about 20 minutes
python -m scripts.closed_weeks data/online+retail+ii.zip logs    the one run on the closed weeks, about 8 minutes
python -m scripts.after_closed data/online+retail+ii.zip logs    the check of it and the reasons, about 8 minutes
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
| `planner/costing.py` | What each rule would have cost in the last year, and the reserves that fit the owner's assumptions |
| `web/people.py`, `web/backup.py` | For the person who looks after the program: people, passwords, copies of the store |
| `web/store.py` | SQLite: every sales row with the day it came, stock counts, assumptions, lists, and who changed what |
| `web/app.py`, `web/common.py` | Who may come in, and what happens when something goes wrong. Every address needs a sign-in |
| `web/mondays.py` | Bring files, the order list, very large orders, taking a week back |
| `web/products.py`, `web/chart.py` | One product: its past, the range, how the order came about, weeks with an empty shelf |
| `web/costs.py` | The owner's page. The buyer can read it and not change it |
| `web/work.py` | Makes lists and works out costs outside of the request, one at a time. What was interrupted is done again |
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

One Monday, from the upload to the finished list, took 51.8, 54.4 and 52.3 seconds and at most 882 MB of memory on a laptop with an Intel Core
i3-10110U, 7.8 GB of memory and Windows 11. `python -m scripts.measure_monday data/online+retail+ii.zip demo` measures it again.

`tests/test_addresses.py` lists every address of the program and tries each one as the buyer, as the owner and without a sign-in. It fails if a new
address is not in its list. A week that is taken back has to leave the store as it was before. `tests/test_safety.py` covers passwords, hostile files,
two people with the same list and double clicks.

## Limits

- The plan was picked from about 20 on the same open weeks. On the closed weeks almost nothing was left of its lead over the best simple rule.
- No rule here sees a season coming. In autumn 2011 Christmas lights and hand warmers sold more than twelve times as much as in the weeks before,
  and every rule was late. Go through the winter goods by hand in September.
- The two years hold one whole autumn before the closed weeks. Nothing here is a rule about Christmas.
- With a delivery time of four weeks or more the simple rule with one reserve was cheaper than the plan on the closed weeks.
- How much would have been sold from an empty shelf is unknown.
- Units that customers sent back do not go back on the shelf in the test bench.
- The file does not say whether its prices include VAT.
- The cost of placing and unpacking an order is not counted. The owner can set a smallest order, and the page Costs says what it changes.
- Units that are ordered for a very large order count as normal stock from the next stock count on. The tool cannot keep them for a customer.
- Only the last week can be taken back.
- The reserves on the page Costs are the best ones for the last year, seen from today. In the next year others may be better.

## Data

Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D. Licence: CC BY 4.0.
