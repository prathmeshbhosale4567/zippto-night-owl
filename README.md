# Zippto Night Owl: are late-night orders making or losing money?

Data analyst build challenge. Question: does midnight-to-4-AM delivery make or lose money, and did free night delivery help?

**Live dashboard:** https://zippto-night-owl-qvydzwtv9fytpyj6xgajjo.streamlit.app/

**Report with CFO memo:** https://github.com/prathmeshbhosale4567/zippto-night-owl/blob/main/report.pdf

## Findings
- A night order loses about ₹34 after refunds (₹22 before refunds); a day order earns about ₹87 (₹97). Over the 8 weeks since launch, night lost about ₹10.1 lakh.
- Night orders earn about ₹36 before the fixed store bill (₹2,300 per store per night). Stores serve about 33 orders a night, and need about 47 at the full ₹25 fee.
- Free delivery (randomised test, 42,000 users): +14.9% night orders per user, but -₹13.64 margin per user. The lift fades from +37% in week 1 to about 0% in week 8.
- Recommendation: end free night delivery, stop night in Gurugram and Hyderabad, keep Bengaluru, give Mumbai four more weeks.

## Files
| File | What it does |
|---|---|
| `01_audit.py` | Counts every data problem (changes nothing) |
| `02_clean.py` | Cleans the orders, runs 7 checks, writes `data_quality_log.csv` |
| `03_margin.py` | Contribution margin per order by city and hour band |
| `04_questions.py` | Answers the 12 business questions, writes `answer_table.md` |
| `05_experiment.py` | Free delivery vs control: randomisation, effects, novelty check |
| `06_prepare_dashboard_data.py` | Builds the small file the dashboard reads |
| `app.py` | Streamlit dashboard |
| `ai_log.md` | Where AI helped, how it was checked, where it was wrong |

## Run it
1. Download the challenge zip and put the 7 files in a `data/` folder (not committed).
2. `pip install duckdb pandas numpy matplotlib streamlit pyarrow altair`
3. Run `python 02_clean.py`, `03_margin.py`, `04_questions.py`, `05_experiment.py`, `06_prepare_dashboard_data.py` in order, then `streamlit run app.py`.

## Key assumptions
- Night = 00:00-04:00 IST; launch = 28 Sep 2026. Delivered orders only.
- Net revenue = 22% × (GMV − discount) + delivery fee. Costs: rider by hour, ₹7 packaging, ₹2,300 per night-enabled store per night shared by that store's night orders.
- Each refund belongs to its original order (refund rows are stamped 6 hours later).
- Cancelled orders cost nothing. Refunds are shown both ways (not deducted, and deducted in full).
