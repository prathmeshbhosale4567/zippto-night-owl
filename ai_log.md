# AI log: where AI helped, how I checked it, where it was wrong

I used Claude (Anthropic's AI assistant) as a coding and explanation partner. The challenge brief allows AI tools.

## Where AI helped
- Wrote the first version of every script: audit (`01_audit.py`), cleaning (`02_clean.py`), margin (`03_margin.py`), the 12 questions (`04_questions.py`), the experiment analysis (`05_experiment.py`), the dashboard data and app (`06_prepare_dashboard_data.py`, `app.py`), and a first draft of the report and CFO memo.
- Explained the cost sheet, contribution margin, confidence intervals and the novelty effect in plain language so I could follow and defend them.

## How I checked it
- Ran every script on my own laptop and compared the printed counts with the numbers in the report.
- The cleaning script stops with an error unless these checks pass: order_id is unique, no unknown city, no refund larger than its order, every refund found its order, no night orders before launch, no night orders at stores without night service, night delivery fees match the experiment group.
- Query 7 in `01_audit.py` is a proof, not a count: before launch the only rows in the 00:00-04:00 window are refund rows, which is why refunds must be attached to their original order.
- Tested the margin conclusion under two other assumptions (refund costs only its 22% margin; cancelled orders still cost rider and packaging). Night stays negative in both.
- The dashboard's default view reproduces the answer table (night margin -21.5 per order, 29,343 night orders, 80.3% on time, 85.7% repeat rate).

## Where AI was wrong
1. **Missing files in the setup.** The cleaning script's last checks read `stores.csv` and `experiment_assignment.csv`, but the folder layout I was given listed only `orders.csv`. The script passed five checks and crashed on the sixth on my laptop. I copied all seven files into `data/` and reran: all checks passed.
2. **A label that claimed more than the query proved.** The audit query for repeated order IDs was labelled "same source (city spelling differs)" but never compared cities. The cleaning script now proves it: once city and time are fixed, the repeated copies match on every column except source system and original time text, and the script stops if they do not.
3. **A refund assumption that the brief did not make.** The first margin model charged refunds to margin in full. Business question 6 defines margin without a refund line. The report now shows both (night -21.5 before refunds, -34.4 after) and the conclusion does not change.

## Where I did not use AI
- Creating the repo and making every commit.
- Finding the 12 business questions on the challenge site.
- Running every script and checking its output on my own machine.
