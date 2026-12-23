"""Zippto Night Owl - step 4: the 12 business questions.
Run from the repo root after 02_clean.py and 03_margin.py:  python 04_questions.py
Creates answers.csv and answer_table.md (each answer with the query that produced it).
Definitions (from the brief): night = 00:00-04:00 IST; since launch = on/after 28 Sep 2026;
delivered orders only; a refund belongs to the order it refunds.
"""
import json
import duckdb

LAUNCH = "DATE '2026-09-28'"
c = json.load(open('data/cost_sheet.json'))
STORE_NIGHT = c['night_store_cost_per_store_per_night_inr']

con = duckdb.connect()
con.execute("CREATE TABLE o AS SELECT * FROM read_csv('data/clean_orders.csv')")         # from 02_clean.py
con.execute("CREATE TABLE m AS SELECT * FROM read_csv('data/order_margin.csv')")         # from 03_margin.py
con.execute("CREATE TABLE ex AS SELECT * FROM read_csv('data/experiment_assignment.csv')")
con.execute("CREATE TABLE st AS SELECT * FROM read_csv('data/stores.csv')")
con.execute("CREATE TABLE raw AS SELECT * FROM read_csv('data/orders.csv', types={'created_at':'VARCHAR'})")
# d = delivered orders placed since launch (day and night)
con.execute(f"CREATE VIEW d AS SELECT * FROM o WHERE status = 'DELIVERED' AND order_date >= {LAUNCH}")
# nights since launch, and the fixed night store bill for the whole period (every store-night, even empty ones)
NIGHTS = f"(SELECT MAX(order_date) - {LAUNCH} + 1 FROM o)"

Q = []   # (number, question, sql, formatter, note)
def add(n, question, sql, fmt, note=""):
    Q.append((n, question, " ".join(sql.split()), fmt, note))

add(1, "Delivered orders after cleaning (all 16 weeks)",
    "SELECT COUNT(*) AS n FROM o WHERE status = 'DELIVERED'",
    lambda r: f"{r.n[0]:,}")

add(2, "Net GMV (GMV minus refunds) by city since launch, ranked",
    f"""SELECT RANK() OVER (ORDER BY SUM(gmv - refund_amount) DESC) AS rank, city,
        ROUND(SUM(gmv - refund_amount), 2) AS net_gmv FROM d GROUP BY city ORDER BY rank""",
    lambda r: "; ".join(f"{x.rank}. {x.city} {x.net_gmv:,.2f}" for x in r.itertuples()),
    "Delivered orders placed since launch, day and night. Refunds counted against the order they refund.")

add(3, "Share of orders since launch that are night orders (%)",
    "SELECT ROUND(100.0 * AVG(is_night::INT), 2) AS pct, SUM(is_night::INT) AS night, COUNT(*) AS total FROM d",
    lambda r: f"{r.pct[0]}% ({r.night[0]:,.0f} of {r.total[0]:,})")

add(4, "Average order value (GMV), night vs day, since launch",
    "SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part, ROUND(AVG(gmv), 2) AS aov FROM d GROUP BY is_night ORDER BY is_night DESC",
    lambda r: "; ".join(f"{x.part} {x.aov}" for x in r.itertuples()))

add(5, "On-time % (delivered within promised minutes), night vs day, since launch",
    """SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part,
        ROUND(100.0 * AVG((delivered_minutes <= promised_minutes)::INT), 2) AS pct FROM d GROUP BY is_night ORDER BY is_night DESC""",
    lambda r: "; ".join(f"{x.part} {x.pct}%" for x in r.itertuples()),
    "'Within' means delivered_minutes <= promised_minutes. Promise is 15 min at night, 10 min by day.")

add(6, "Contribution margin per order, night vs day, since launch",
    f"""WITH fixed AS (SELECT {STORE_NIGHT} * (SELECT COUNT(*) FROM st WHERE night_enabled) * {NIGHTS} AS night_store_bill)
        SELECT 'night' AS part, ROUND((SUM(net_revenue - packaging - rider_cost) - MAX(night_store_bill)) / COUNT(*), 2) AS per_order
          FROM m, fixed WHERE is_night AND order_date >= {LAUNCH}
        UNION ALL
        SELECT 'day', ROUND(AVG(net_revenue - packaging - rider_cost), 2) FROM m WHERE NOT is_night AND order_date >= {LAUNCH}""",
    lambda r: "; ".join(f"{x.part} {x.per_order:+}" for x in r.itertuples()),
    "Net revenue = 22% x (GMV - discount) + delivery fee, minus rider, packaging and the whole night store bill "
    "(16 stores x 56 nights x 2,300 = 2,060,800; no store-night was empty). Refunds are not deducted here, as the question lists no refund line. "
    "If refunds are charged in full: night -34.44, day +86.76 (this is the M2 view).")

add(7, "City with the most negative contribution margin per night order",
    f"""SELECT m.city, ROUND((SUM(net_revenue - packaging - rider_cost) - {STORE_NIGHT} * MAX(s.n) * {NIGHTS}) / COUNT(*), 2) AS per_order
        FROM m JOIN (SELECT city, COUNT(*) AS n FROM st WHERE night_enabled GROUP BY city) s USING (city)
        WHERE is_night GROUP BY m.city ORDER BY per_order""",
    lambda r: f"{r.city[0]} ({r.per_order[0]}); then " + ", ".join(f"{x.city} ({x.per_order})" for x in r.iloc[1:].itertuples()),
    "Hyderabad is the most negative under every refund treatment I tried (-52.1, -54.7, -63.6).")

add(8, "Night repeat rate: % of night customers (since launch) with 2+ night orders",
    f"""WITH c AS (SELECT customer_id, COUNT(*) AS n FROM d WHERE is_night GROUP BY customer_id)
        SELECT ROUND(100.0 * AVG((n >= 2)::INT), 2) AS pct, SUM((n >= 2)::INT) AS repeaters, COUNT(*) AS customers FROM c""",
    lambda r: f"{r.pct[0]}% ({r.repeaters[0]:,.0f} of {r.customers[0]:,} customers)")

add(9, "Refund rate (refunded GMV as % of GMV), night vs day, since launch",
    "SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part, ROUND(100 * SUM(refund_amount) / SUM(gmv), 2) AS pct FROM d GROUP BY is_night ORDER BY is_night DESC",
    lambda r: "; ".join(f"{x.part} {x.pct}%" for x in r.itertuples()))

add(10, "Duplicate order rows removed",
    "SELECT COUNT(*) - COUNT(DISTINCT order_id) AS removed, COUNT(*) - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw)) AS exact FROM raw",
    lambda r: f"{r.removed[0]:,}",
    "1,133 exact copies + 2,569 repeats of the same order_id (city spelled differently, or app copy and UTC legacy_pos copy). "
    "Of the 3,702, 3,562 are orders, 123 refund rows and 17 test rows.")

add(11, "Raw rows with timestamps stamped in UTC",
    "SELECT COUNT(*) AS n FROM raw WHERE created_at LIKE '%Z'",
    lambda r: f"{r.n[0]:,}",
    "Counted on the raw file, before removing duplicates (102,044 remain after exact duplicates are dropped).")

add(12, "Night orders per assigned user since launch, free-delivery vs control, and % lift",
    """WITH u AS (SELECT experiment_group AS grp, COUNT(*) AS users FROM ex GROUP BY 1),
        n AS (SELECT e.experiment_group AS grp, COUNT(*) AS night_orders FROM d JOIN ex e USING (customer_id) WHERE d.is_night GROUP BY 1),
        r AS (SELECT grp, users, night_orders, night_orders * 1.0 / users AS per_user FROM u JOIN n USING (grp))
        SELECT grp, users, night_orders, ROUND(per_user, 4) AS per_user,
               ROUND(100 * (per_user / MAX(per_user) FILTER (WHERE grp = 'control') OVER () - 1), 2) AS lift_pct FROM r ORDER BY grp""",
    lambda r: "; ".join(f"{x.grp}: {x.night_orders:,} orders / {x.users:,} users = {x.per_user}" for x in r.itertuples())
              + f"; lift {r.lift_pct[r.grp == 'free_delivery'].iloc[0]:+}%",
    "Denominator is every assigned user, including those with no night order. This is a raw difference, not yet a significance test (M4).")

rows, md = [], ["# Answers to the 12 business questions\n"]
for n, question, sql, fmt, note in Q:
    df = con.execute(sql).df()
    answer = fmt(df)
    print(f"Q{n}. {question}\n    {answer}")
    rows.append((n, question, answer, note, sql))
    md.append(f"## Q{n}. {question}\n\n**Answer:** {answer}\n")
    if note:
        md.append(f"*{note}*\n")
    md.append(f"```sql\n{sql}\n```\n")
con.execute("CREATE TABLE a (question INT, text TEXT, answer TEXT, note TEXT, query TEXT)")
con.executemany("INSERT INTO a VALUES (?,?,?,?,?)", rows)
con.execute("COPY a TO 'answers.csv' (HEADER)")
open('answer_table.md', 'w', encoding='utf-8').write("\n".join(md))
