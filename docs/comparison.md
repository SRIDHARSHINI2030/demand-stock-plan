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
