# How the model is judged

Written on 27 December 2026, before the first model was trained. If something here has to change later, the change and its reason are added
at the end, and nothing above is rewritten.

## What counts

1. **Cost in pounds** in the 52 open weeks from 6 September 2010 to 4 September 2011, worked out by the test bench: missed margin, storage and
   clearing. The best simple rule costs 454,076 pounds. The aim is 5 % less, 431,372 pounds.
2. **Miss of the forecast** for the next three weeks, as a share of the units sold, and whether the forecasts are too high or too low on the whole.
3. **Range.** Real sales should fall inside the 80 % range in 75 to 85 of 100 cases, and in 70 to 90 for each group of products on its own.

The 13 weeks from 5 September 2011 stay closed. They are used once, in the last milestone, with one plan that is named before.

## The same chances for all

- The model gets its reserve like every simple rule: a multiple of its own usual miss, from 0 to 5 in steps of a quarter, one for all products.
- If a reserve for each group of products is tried, the best simple rule gets the same, and the yardstick moves with it.
- On each Monday the model knows only what the shop knew. It is trained again every four weeks, on the weeks that were over by then.
- The settings of the model are chosen on the Mondays before 6 September 2010. The 52 weeks that are measured take no part in that.

## What is tried

| Name | What it is |
|---|---|
| model | One model for all products. It sees the past of the product, its price and how the shop as a whole is doing |
| model with season | The same, and it also sees the time of the year and what happened a year ago |
| model and rule | The middle between "model" and the best simple rule, because an average of two forecasts is often better than each |
| direct | A model that learns the stock itself: enough in 80, 85, 90, 93, 95, 97, 98 or 99 of 100 cases. It has no separate reserve |

Four things, not forty. The more is tried on the same weeks, the more likely one of them wins by luck.

## Groups of products

Decided on each Monday from what was known then.

| Group | Rule |
|---|---|
| New | First sale less than 13 weeks ago |
| Slow | Less than 2 units a week on average in the last 26 weeks |
| Medium | 2 to 20 units a week |
| Fast | 20 units a week or more |

On 29 August 2011 that gives 149 new, 1,047 slow, 1,321 medium and 813 fast products. The fast ones make about three quarters of the value.

## Who plans which group

The model has to earn its place, because the simple rule is easier to explain and to repair. It plans a group only if it is cheaper there in the
52 weeks together and also in each half of them. Otherwise the best simple rule stays.

## What this cannot show

- **The autumn.** In the open weeks there is only one whole autumn, and it is the first one. On its Mondays there is no year before to learn from.
  So the open weeks can show whether the season helps from December to August, but not whether it helps before Christmas. The closed weeks will
  show that once.
- **Luck.** The best of several plans always looks a little better on the weeks on which it was picked than it will be later.

---

# What came out

All numbers are from `python -m scripts.compare` on 27 December 2026, open weeks only, unless it says otherwise.

| 52 open weeks | Pounds | Less than the line before |
|---|---|---|
| The buyer's habit: sales of the last three weeks, no reserve | 1,059,807 | |
| Best simple rule with a reserve, as measured in milestone 1 | 454,076 | 57.2 % |
| The reserve looks back a year instead of half a year | 439,112 | 3.3 % |
| A reserve for each group of products | 418,777 | 4.6 % |
| **The plan:** slow products also use what is learnt from all others | 414,977 | 0.9 % |

The best simple rule for the comparison is now the one with 439,112 pounds. That is stricter than the yardstick of milestone 1, because every
rule may look back a year, not only the plan. The plan costs 5.5 % less. The aim of 5 % is just reached on the open weeks, on which the plan was
also picked. Whether it holds, the closed weeks will show.

## The four attempts lost

| 52 open weeks, pounds | One reserve | A reserve for each group |
|---|---|---|
| Best simple rule: smoothed average, weight 0.4 | 439,112 | 418,777 |
| Model and rule, the middle of both | 448,358 | 424,144 |
| Model with season | 469,769 | 442,259 |
| Model | 470,115 | 440,793 |
| Direct | 518,502 | 460,800 |

So the simple rule makes the forecast. Only "direct" was cheaper in one group, the slow products, and the plan is cheaper still there.

This is not because the model forecasts badly. From March 2011 on, when it had enough to learn from, the model with season missed by 48.2 %
of the units and the simple rule by 53.0 %. In the same weeks it cost 8,634 pounds more. The likely reason: it is better in the usual weeks, and
the reserve covers those anyway. The money is lost in rare weeks with a peak, and those the model does not see coming either.

In autumn 2010 the model was worse in every way. It had never seen an autumn.

## What helped

- **A longer memory for the reserve.** The reserve is a multiple of how far off a forecast usually was. Over half a year, the rule has forgotten in
  September how wild the last autumn was. Over a year it has not. Chosen on one half of the year and used on the other, this and the four
  reserves are 9 and 14 % cheaper than the one reserve of milestone 1 on the same weeks.
- **A reserve for each group.** Slow products get little, because clearing them is dear. Fast products get a lot.
- **Learning how far off a forecast usually is.** A slow product has too few sales to know its own usual miss. The model learns it from all
  products together, and slow products take the middle of both. It saves 3,800 pounds, and something in each half.
- **The range.** Made with the learnt miss it was right in 80.3 % of 166,516 forecasts, and in 74.2 to 83.8 % in each group and each half. Made
  from the own misses of each product it was right in 79.2 %, but for new products in autumn only in 68.2 %, and its score is 11 % worse.

The season made no difference for either: the plan costs the same to within 10 pounds. The tool does without it.

## Changed after the first round

- The four attempts were first compared with the memory of half a year. There the best simple rule cost 454,076 pounds, or 439,509 with four
  reserves, and all four attempts lost as well.
- "Learnt reserve" was added after that. The reason: the forecast was not the problem, the size of the reserve was.
- The memory of a year came last, and by accident. It stood in a list of ideas that had not worked, because the first look at it had been with
  one reserve for all products. When the list was run again for the record, with four reserves, 40 weeks was better in the year and in each half.
  A year is the natural length, and it is the best of the six that were measured (13, 26, 39, 52, 65 and 91 forecasts).
- With it, products that no longer sell are left out of the relation that a new product borrows. Otherwise last year's Christmas goods speak
  for it.
- After both changes everything was measured again, for all rules and models.
- For new products the learnt reserve is cheaper by 717 pounds in their own group. For the whole shop it is dearer, because what is bought while a
  product is new is paid for later in another group. So new products do not get it.

Also tried and not taken: pulling the usual miss towards products of the same size, the learnt miss alone, training that listens more to slow
products, the learnt reserve for all products (cheaper over the year, dearer from September to February), and choosing the plan again every four
weeks from the weeks before. The figures are in the log m3_tries. So the plan is the best of about 20 on the same weeks, and part of its lead is
luck. A cautious figure for the simple rule with four reserves is the one without any hindsight, chosen again every four weeks from the last
39 weeks: 432,042 pounds instead of 418,777.

## What will be run on the closed weeks

One run, with nothing changed after it:

1. The plan as it is in `planner/decide.py`, against the smoothed average with weight 0.4, a memory of a year and one reserve of 2. This decides
   about the aim of 5 %.
2. For information only: the four attempts, the simple rule with four reserves, the yardstick of milestone 1, and the learnt reserve for all
   products.
3. The range is right in 75 to 85 of 100 cases, and in 70 to 90 for slow, medium and fast products.
4. The groups again, with the ones where the choice of the open weeks was wrong, and the nine sets of assumptions.

The run is `scripts/closed_weeks.py`. Every reserve in it was chosen on the open weeks and stands there as a number. It was tried on the last 13
open weeks, where the plan cost 8.7 % less. That trial says nothing about the closed weeks, because the reserves were chosen with these weeks among
others. Two of its numbers are a warning: the range for slow products was right in only 74.9 % of the cases, and the learnt reserve for all products
would have cost 3,430 pounds less than the plan. Neither leads to a change now.

After the run the cost of the simple rule in the closed weeks is worked out a second time with `tests/plain.py`, which shares no sums with the
planner.

## The closed weeks

Run once on 28 December 2026 with version 43f82fc, which was in the repository before. 5 September to 4 December 2011, 13 weeks, 4,706 products.
The shelves are empty before, and the first order arrives on the first day.

| | Missed | Storage | Cleared | Total | Delivered at once |
|---|---|---|---|---|---|
| The plan | 75,991 | 29,701 | 19,482 | **125,175** | 95.0 % |
| Best simple rule, one reserve of 2 | 70,432 | 31,041 | 24,398 | **125,871** | 95.4 % |
| Last three weeks again, no reserve | | | | 459,254 | |

**The aim is missed.** The plan costs 0.6 % less, and 5 % was asked for. With the products drawn again 5,000 times the difference lies between
4,158 pounds less and 2,710 pounds more, so these weeks do not show that the plan is better than the simple rule at all. What they do show is the
value of a reserve: either of the two costs 27 % of what the habit without a reserve costs.

`tests/plain.py` gives 125,871.19 pounds for the simple rule, the same to the penny.

**The range holds.** It was right in 78.5 % of 37,074 forecasts, with 75 to 85 as the aim. New products 79.8 %, slow 76.3 %, medium 79.6 %, fast
79.0 %, with 70 to 90 as the aim.

**Why the plan gained so little.** The shop sold 65 % more units a week than in the 13 weeks before, and every rule was late. The plan holds a
smaller reserve than the simple rule for new, slow and medium products, because that was cheaper over the year. In these three groups it lost
11,772 pounds more margin through missed sales, most of all with winter goods: hot water bottles, hand warmers and Christmas lights, which sold
more than twelve times as much as before. The larger reserve for fast products earned 3,558 pounds, but that was not enough.

A look back at the open weeks shows that autumn was the weak season there too. In each of the 39 stretches of 13 open weeks the plan was cheaper,
by 3.3 to 14.3 %. The stretch from 6 September 2010, the same season a year earlier, brought 4.6 %. The 0.6 % of the closed weeks lie below all
of them. The reserves had been chosen on the open weeks, and part of their lead was luck, as feared above.

**What did hold: a reserve that looks back a whole year.** The yardstick of milestone 1 looks back half a year and was run for information. It costs
161,940 pounds in the closed weeks, the same rule with a year 125,871. On the open weeks this step had saved 3.3 %, here it saves 22 %, because in
September half a year has forgotten the autumn before. It had been chosen on the open weeks, so the closed weeks are a fair test of it.

**The groups again.** The plan is the first line, the others are for information.

| Cost | New | Slow | Medium | Fast | Total |
|---|---|---|---|---|---|
| The plan | 16,659 | 10,851 | 33,332 | 64,333 | 125,175 |
| Best simple rule, four reserves | 16,659 | 11,547 | 32,467 | 64,490 | 125,162 |
| Model | 18,481 | 11,547 | 31,238 | 65,269 | 126,535 |
| Model with season | 18,111 | 11,171 | 31,714 | 62,951 | 123,947 |
| Model and rule | 16,706 | 11,544 | 32,788 | 63,887 | 124,926 |
| Direct | 21,326 | 11,979 | 44,009 | 74,382 | 151,696 |
| Learnt reserve for all products | 16,872 | 10,506 | 35,886 | 62,565 | 125,829 |

For new products the choice was right. For slow products the learnt reserve in all groups would have been 345 pounds cheaper, for medium products
the model 2,094, and for fast products the learnt reserve 1,768. Apart from "direct" all lines lie within 2,600 pounds of each other. Nobody
should pick a winner from that, and the model with season, which is 1,228 pounds cheaper here, was 27,000 dearer over the open year.

**Other assumptions.** Rule and reserves were chosen on the open weeks for each case.

| Case | No reserve | Best simple rule | The plan | Difference |
|---|---|---|---|---|
| As assumed | 459,254 | 125,871 | 125,175 | -0.6 % |
| Margin 40 % | 372,158 | 133,165 | 129,534 | -2.7 % |
| Margin 60 % | 546,350 | 120,382 | 115,166 | -4.3 % |
| Storage 15 % a year | 456,332 | 111,624 | 104,029 | -6.8 % |
| Storage 35 % a year | 462,175 | 146,213 | 140,456 | -3.9 % |
| Delivery 1 week | 436,422 | 98,987 | 95,149 | -3.9 % |
| Delivery 4 weeks | 477,932 | 192,684 | 197,604 | +2.6 % |
| Delivery 8 weeks | 515,565 | 294,199 | 305,037 | +3.7 % |
| Half of the missed sales lost | 235,570 | 96,749 | 97,295 | +0.6 % |

With long delivery times and when missed customers come back, the simple rule with one reserve is cheaper.

**What follows.** The plan stays as it was. Changing it now would mean choosing with weeks that were kept for the test. A shop that uses the tool
should go through its winter goods by hand in September, because no rule here sees a season coming that it has met only once. After a second autumn
of its own sales the season could be tried again.

The numbers are in the logs closed_weeks and after_closed. `scripts/after_closed.py` worked out the second sum and the reasons after the run.
