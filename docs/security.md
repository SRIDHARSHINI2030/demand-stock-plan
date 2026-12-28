# Security

What was checked, what was found, and what is left. The measure is the OWASP Application Security Verification Standard 5.0.0, level 1, with 70
requirements. The numbers in brackets are its own.

## Who may do what

| | Nobody signed in | Buyer | Owner |
|---|---|---|---|
| Sign in | yes | yes | yes |
| Bring files, change quantities, decide about large orders and shelves, take the last week back | no | yes | yes |
| See lists, products, costs and assumptions, download the list | no | yes | yes |
| Change assumptions and shut weeks, work out the costs again | no | no | yes |
| Add or stop people, set a password without the old one, copy the store | only on the server | only on the server | only on the server |

The server decides this for each address, never the page. `tests/test_addresses.py` tries every address as each of the three and fails when a new
address is not in its list.

## What is accepted

- Files: names that end with `.xlsx`, 20 MB each, 400 MB after unpacking, one workbook and not an archive inside an archive. Every row is checked:
  the columns, whole numbers, dates inside the expected week, prices. A file is taken in whole or not at all.
- Quantities: whole numbers from 0 to 1,000,000. Assumptions: the ranges that stand in `web/costs.py`.
- A form only counts when it was sent from the same address as the page.
- Passwords: 12 to 200 characters, any of them, not among the 4,000 most used ones of that length. Kept with scrypt and a salt.
- Wrong passwords: five in 15 minutes for one name from one address, and 30 for all names together from one address. The account itself is never
  locked, or anybody could lock out the buyer.

## The 70 requirements

| | Number |
|---|---|
| Met, checked by a test or by reading the code | 52 |
| Do not apply | 15 |
| Depend on the server, not checked yet because the program has not run on one | 3 |

Do not apply: text with formatting from people (1.3.1), requests from other websites with a preflight (3.5.2), WebSockets (4.4.1), passwords made by
the program (6.4.1), tokens that carry their own content (9.1.1 to 9.1.3, 9.2.1), signing in through another service (10.4.1 to 10.4.5), and
encryption by the program itself (11.3.1, 11.3.2).

Depend on the server: TLS versions, TLS for every connection, and a trusted certificate (12.1.1, 12.2.1, 12.2.2).

## Found and corrected, 28 December 2026

| What | What could happen | Now |
|---|---|---|
| An archive packed inside itself 1,200 times | The upload ended with an error 500 | Turned down with a message. Only one layer is opened |
| The same week sent twice at the same moment, for example by a double click | One answer was an error 500, or a page that said the week is already in, although all had worked | Both lead to the list. Two uploads take turns |
| Two people with the same list open | The second to save wrote over the numbers of the first without noticing | Only what a person touched is saved. If somebody else has changed the same number, the page says so and asks |
| Changing the password | Only possible with a command on the server | A page for it, with the old password, and all other visits end (6.2.2, 6.2.3) |
| Passwords that everybody uses | `1qaz2wsx3edc` was accepted | Turned down (6.2.4) |
| Many names with one password | Not limited | 30 wrong tries from one address (6.3.1) |
| Signing in again | The visit before stayed open | It ends (7.2.4) |
| Cookie and https | The cookie had an ordinary name, and the browser was not told to stay with https | `__Host-` in the name and Strict-Transport-Security, both over https only (3.3.1, 3.4.1) |
| Signing out | The browser was not asked to empty its store | It is (14.3.1) |
| Name of the file | Not looked at | Has to end with `.xlsx` (5.2.2) |

The tests for these are in `tests/test_safety.py`. Run against the version before, 15 of its 18 tests fail.

Tried without success: an archive that unpacks to 1.5 GB, one that lies about its size, entities that grow, a link to a file of the server inside a
workbook, a cell at the far end of the sheet, scripts and formulas as product names, twenty passwords at the same
moment, and all addresses without a sign-in.

## Packages

`pip-audit` runs with every push. It knows one hole: LightGBM up to 4.7.0, CVE-2026-92786 (GHSA-fhjh-xqqj-cjf5). A model file made by an attacker can
write outside of its memory while the shares of each input are worked out (SHAP). There is no corrected release on 28 December 2026. It cannot be
reached here: the program only loads models that it has trained itself, nobody can bring one, and it never works out these shares. Somebody who can
write into the store has the store already.

When a new hole becomes known: within a week if it can be reached from outside, with the next change otherwise. Once every three months all
packages are looked through and the tests run with the newest versions.

## Known and not done

- No second factor at the sign-in. For a program that can be reached from the internet, put a VPN or a sign-in of the company in front.
- The store is not encrypted. Whoever can read the disk can read the sales. It holds customer numbers and countries, no names or addresses.
- Nobody is told when somebody signs in from a new place.
- Nobody from outside has checked this.
