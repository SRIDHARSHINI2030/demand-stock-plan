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
| Size of the reserve | A multiple of the rule's own usual miss, from 0 to 5 in steps of a quarter | The same choice for every rule, on the open weeks |
| How far back does the usual miss look? | 52 finished forecasts, a whole year | First it was 26. In September half a year has forgotten the last autumn. A year is 15,000 pounds cheaper with one reserve and 21,000 with four, and also on weeks where the reserves were not chosen |
| Reserve of a new product | Borrows the relation between miss and forecast of all others that still sell, together | A typical product is a bad example: most hardly sell, and their forecasts are far off in relation |
| Start of the test bench | Empty shelves, filled by the rule's own first order | Otherwise stock bought in the first weeks of the file, when no rule knew anything, decides the result |
| Stock left at the end | A loss of half the purchase price for what the next 26 weeks are unlikely to take, judged by the same weeks a year ago | Christmas goods left in December are a loss, those bought in August are not |
| Weeks in which the shop is shut, on a real Monday | The same calendar as in the test bench | An order from 13 December has to last until 10 January, a week longer than usual |
| What is on the way | Comes with the stock count | The warehouse knows what was really ordered and sent. Adding up the lists would drift away from that |
| Product missing in the stock count | Counted as 0, and the line and the top of the page say so | Leaving it out would hide a product that sells |
| Colour | Plum, #6B2D5C | The other projects of this portfolio are green |
| What the buyer may see on the page Costs | Everything, but only the owner can change something | She works with these assumptions every Monday |
| New assumptions | Count from the next list on. The newest list can be made again with them, and keeps the changed quantities | A list that changes by itself cannot be checked |
| Reserves for new assumptions | Chosen again on the last 52 weeks, for each group | With a delivery time of 4 weeks the reserves of 2 weeks are far too large |
| Older lists | Cannot be changed any more | They show what was decided then |
| Was the shelf empty? | "Yes" is what the plan assumes. "No" makes the weeks count as zero, from the Monday of the answer on | The past did not know the answer. Used earlier, it would be a piece of the future |
| Smallest order | None at the start. If the owner sets one, a smaller order waits as long as the likely need is covered | On 52 past weeks £5 means 96 lines a week less and costs 747 pounds a year, £10 means 164 less and costs 2,339 |
| Very large order | The buyer adds units or leaves it out. The page says what the customer did before | The plan itself never changes because of one |
| Week taken back | Sales, stock count, list and decisions are removed. Files, person and time stay in a note | A wrong file must not stay in the past of every later list |
| Files of a week | Both or none are saved. The week has to follow the last one | Half a week in the store would spoil every list after it |
| Making the list | Outside of the request, one at a time | It can take a minute. The buyer can close the page |
| Who makes the forecast? | The simple rule, a smoothed average with weight 0.4, for all products | Four attempts with a model cost more, in every group. See [comparison.md](comparison.md) |
| Groups of products | New: first sale less than 13 weeks ago. Then by the average week of the last 26: slow under 2 units, medium under 20, fast from 20 | Fixed before the first model. Decided again every Monday |
| Reserve for each group | 1.25, 1.75, 1.75 and 2.25 times the usual miss for new, slow, medium and fast products | 20,335 pounds less than one reserve for all. Slow products get the smallest, 0.75, if they only know their own miss, because clearing them is dear |
| Usual miss of a slow product | The middle between its own and the one learnt from all products | It has too few sales to know its own. Cheaper in the year and in each half |
| What the model learns | How far off a forecast usually is, from 21 numbers that the shop knew on each earlier Monday | That is where it was better than the product's own past |
| Range | As wide as it had to be in the last 26 finished forecasts of the same group to be right in 80 of 100 cases | It corrects itself every week. A slow product sells nothing in four of five weeks, so its range starts at 0 |
| Training | Every four weeks, on forecasts whose three weeks are over. Each trained model is kept in the store | The same examples always give the same model, so a list can be made again later with the same result |
| Changed quantity | The suggestion stays beside it, with who changed it and when | Later the owner can compare both |
| Purchase price | Rounded to the penny once, in the store | Page and Excel file show the same sum, and the buyer can check it |
| Excel list | Numbers, no formulas | It is a copy of the list. Changes belong on the page, where they are kept |
| Password | At least 12 characters, no other rules. Five wrong tries in 15 minutes for a name from one address | Anybody could lock out the buyer if the account itself were locked |
| Two people with the same list | What a person did not touch is not saved. A number that somebody else has changed is asked about | The second to save wrote over the first without noticing |
| The same two files again | Lead to the list that they made | A double click ended with an error although it had worked |
| Most used passwords | 4,000 with 12 characters or more, from SecLists (MIT licence), kept as hashes | The security standard asks for 3,000. As hashes, because many of them are rude |
| People | Added, stopped and given a new password with a command on the server, not on a page | It happens a few times a year. Somebody who left is stopped and not removed, because the lists keep her name |
| Copy of the store | A command that also works while somebody uses the pages, and checks the copy | Copying the file by hand can miss the last changes |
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
- The first four attempts with a model all cost more than the simple rule. The reason was looked for in the size of the misses, and the first idea
  for it was wrong: training by sales value hardly listens to slow products, but listening more to them changed nothing.
- A learnt miss alone made the reserve of brand-new products several times as large, and that cost more than it saved elsewhere. New products
  keep the relation of all others.
- The memory of a year was first thrown out after a look with one reserve for all products. A run for the record, with four reserves, showed that it
  is the largest saving of the milestone.
- With the range under the likely need, the list was two pixels too wide for a phone. The browser test found it.
- Whether a list is out of date was first decided by the clock. Two clicks within one second slipped through. Now the list remembers what it was
  made with.
- An empty box on the owner's page showed technical text of the framework. A test with empty forms on every address found it. Now each of them gets a
  page.
- The reason for an empty shelf named only the last 13 weeks: "from 30 May" for a gap that began on 16 May. Found by comparing the text with the chart.
- A week in December that is marked as shut first said that the list of August has to be made again.
