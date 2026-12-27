# Decisions

| Question | Decision | Reason |
|---|---|---|
| Rows that stand in both sheets | Counted once | 22,523 rows from 1 to 9 December 2010 are in both, equal in every field |
| Rows that repeat a row of the same invoice | Kept | The file does not say whether they are mistakes. An invoice can list an item twice |
| Which order does a cancellation take back? | Same customer and product. First an order with exactly these units, then the latest with enough, then several | The price is not compared: one order at 1.69 was cancelled at 0.03 |
| What was wanted in a week? | Ordered in the week, less what was cancelled before the next Monday | If the cancellation came later, the goods had to be there |
| Very large order | From 100 units and 4 times the usual week. Usual is the middle one of the 26 weeks before | Judged once, on the Monday of its week. The middle week hardly moves when one big order comes. In the first 8 weeks of the file nothing is judged |
| Possibly empty shelf | Sold in 24 of 26 weeks, then nothing for two weeks or more | 12 % of these gaps have a stock correction close by, 2 % of the normal weeks. After 8 weeks the product counts as no longer wanted: of the 109 gaps that were longer, 35 ended |
| Weeks before the first sale | Do not count | A new product would look like one that nobody wanted |
| Weeks in which the shop was shut | Not in the calendar: 28 December 2009 and 27 December 2010 | A shop knows its holidays in advance |
| Reserve | A multiple of the rule's own usual miss, from 0 to 5 in steps of a quarter | The same choice for every rule, on the open weeks |
| Reserve of a new product | Borrows the relation between miss and forecast of all others together | A typical product is a bad example: most hardly sell, and their forecasts are far off in relation |
| Start of the test bench | Empty shelves, filled by the rule's own first order | Otherwise stock bought in the first weeks of the file, when no rule knew anything, decides the result |
| Stock left at the end | A loss of half the purchase price for what the next 26 weeks are unlikely to take, judged by the same weeks a year ago | Christmas goods left in December are a loss, those bought in August are not |
| Weeks in which the shop is shut, on a real Monday | The same calendar as in the test bench | An order from 13 December has to last until 10 January, a week longer than usual |
| What is on the way | Comes with the stock count | The warehouse knows what was really ordered and sent. Adding up the lists would drift away from that |
| Product missing in the stock count | Counted as 0, and the line and the top of the page say so | Leaving it out would hide a product that sells |
| Files of a week | Both or none are saved. The week has to follow the last one | Half a week in the store would spoil every list after it |
| Making the list | Outside of the request, one at a time | It takes about ten seconds. The buyer can close the page |
| Changed quantity | The suggestion stays beside it, with who changed it and when | Later the owner can compare both |
| Purchase price | Rounded to the penny once, in the store | Page and Excel file show the same sum, and the buyer can check it |
| Excel list | Numbers, no formulas | It is a copy of the list. Changes belong on the page, where they are kept |
| Password | At least 12 characters, no other rules. Five wrong tries in 15 minutes for a name from one address | Anybody could lock out the buyer if the account itself were locked |
| Smoothed average | Seven weights measured on the open weeks | The first list ended at 0.4, which was the best. 0.5 and 0.6 were added to see whether it goes on. It does not |

## Tried and changed

- The bench first ran from the beginning of the file and counted from September 2010. Goods bought in December 2009 then weighed on the
  result: 584,000 pounds for the rule "same as the last period", which now costs 457,000. Taking the old stock off again gave one
  smoothed rule 72,000 pounds out of nowhere. Starting with empty shelves removed both.
- New products first borrowed the typical relation between miss and forecast. Slow products made it four times the forecast for one
  smoothed rule, and it looked 160,000 pounds worse than it is.
- Marking weeks with a possibly empty shelf changed the cost of the best simple rule by less than 0.2 %. It stays, because the buyer
  should see these weeks, but it does not save money here.
- The test for very large orders first added 200 of them in many weeks at once, and one plan of 200 moved from 435 to 436 units. A new
  product borrows its reserve from all products together, so a change anywhere can move it by a hair. The test now adds them week by week
  and looks at every product, not only at the 200.
- On a Monday before Christmas the list counted the week in which the shop is shut as a week with sales, and the test bench did not. Found by
  comparing the list with the bench on ten Mondays. The first test against the future did not see it, because no such Monday was among its twenty.
- With the whole file the list failed on five of ten Mondays: a product was there whose every order had been cancelled later. The small part of
  the file has no such product. After that the list was made for every Monday of the open weeks.
- Changed quantities were lost when the buyer went to the next page of the list. Now the buttons save first, and leaving the page in another way
  asks before.
- The value of an order in the Excel file was some pence off from quantity times price, because the price was shown rounded and used unrounded.
