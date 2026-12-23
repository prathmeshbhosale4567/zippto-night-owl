"""Zippto Night Owl - step 3: unit economics (contribution margin per order).
Run from the repo root after 02_clean.py:  python 03_margin.py
Creates margin_by_city_band.csv, margin_waterfall.csv (commit them) and data/order_margin.csv (stays local).
"""
import json
import duckdb

# ---- assumptions (change here, rerun, and see what moves) -------------------
REFUND_COST_SHARE = 1.0   # 1.0 = a refund costs the full amount (refunded goods are not resold)
CANCELLED_COST = False    # False = cancelled orders cost nothing (no rider paid, no packaging)
# -----------------------------------------------------------------------------
c = json.load(open('data/cost_sheet.json'))
GM, PACK, STORE_NIGHT = c['gross_margin_on_goods'], c['packaging_cost_per_order'], c['night_store_cost_per_store_per_night_inr']

con = duckdb.connect()
for name, f in [('o', 'clean_orders'), ('rc', 'cost_rider_by_hour'), ('st', 'stores'), ('ex', 'experiment_assignment')]:
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_csv('data/{f}.csv')")

def show(title, sql):
    print(f"\n=== {title} ===")
    df = con.execute(sql).df()
    print(df.to_string(index=False))
    return df

# 1. one row per DELIVERED order, with every cost line.
#    Store cost: each night-enabled store pays 2300 per night, shared by that store-night's delivered orders.
#    (Every one of the 896 store-nights has delivered orders, so the full cost is carried.)
con.execute(f"""
CREATE TABLE m AS
WITH d AS (
  SELECT o.*, rc.rider_cost_per_order AS rider_cost, e.experiment_group,
    CASE WHEN order_hour < 4 THEN 'Night 00-04' WHEN order_hour < 12 THEN 'Morning 06-12'
         WHEN order_hour < 17 THEN 'Afternoon 12-17' WHEN order_hour < 22 THEN 'Evening 17-22'
         ELSE 'Late evening 22-24' END AS hour_band,
    COUNT(*) OVER (PARTITION BY store_id, order_date, is_night) AS orders_in_store_slot
  FROM o
  JOIN rc ON rc.hour = o.order_hour
  JOIN ex e USING (customer_id)
  WHERE o.status = 'DELIVERED')
SELECT *,
  {GM} * (gmv - discount)                                   AS goods_margin,
  {GM} * (gmv - discount) + delivery_fee                    AS net_revenue,
  {REFUND_COST_SHARE} * refund_amount                       AS refund_cost,
  {PACK}                                                    AS packaging,
  CASE WHEN is_night THEN {STORE_NIGHT} * 1.0 / orders_in_store_slot ELSE 0 END AS store_cost,
  {GM} * (gmv - discount) + delivery_fee - {REFUND_COST_SHARE} * refund_amount - {PACK} - rider_cost
    - CASE WHEN is_night THEN {STORE_NIGHT} * 1.0 / orders_in_store_slot ELSE 0 END AS contribution
FROM d""")

# sanity: the store cost we loaded must equal 16 stores x 56 nights x 2300
total_store = float(con.execute("SELECT SUM(store_cost) FROM m").fetchone()[0])
expected = float(con.execute(f"""SELECT COUNT(*) * {STORE_NIGHT} FROM (SELECT DISTINCT s.store_id, o.order_date
    FROM st s, (SELECT DISTINCT order_date FROM o WHERE is_night) o WHERE s.night_enabled)""").fetchone()[0])
print(f"Night store cost loaded: {total_store:,.0f}  expected: {expected:,.0f}")
assert abs(total_store - expected) < 1, "store cost not fully carried"

# 2. per-order waterfall: night vs day, and night split by experiment group
con.execute("""CREATE TABLE wf AS
SELECT segment, COUNT(*) AS orders, ROUND(AVG(gmv),1) AS gmv, ROUND(AVG(discount),1) AS discount,
  ROUND(AVG(goods_margin),1) AS goods_margin, ROUND(AVG(delivery_fee),1) AS delivery_fee,
  ROUND(AVG(net_revenue),1) AS net_revenue, ROUND(AVG(refund_cost),1) AS refund_cost,
  ROUND(AVG(packaging),1) AS packaging, ROUND(AVG(rider_cost),1) AS rider, ROUND(AVG(store_cost),1) AS store,
  ROUND(AVG(contribution),1) AS contribution, ROUND(SUM(contribution)) AS total_contribution,
  ROUND(100*SUM(contribution)/SUM(gmv),1) AS margin_pct_of_gmv
FROM (SELECT *, CASE WHEN is_night THEN 'Night - all' ELSE 'Day - all' END AS segment FROM m
      UNION ALL SELECT *, 'Night - ' || experiment_group FROM m WHERE is_night)
GROUP BY segment ORDER BY segment""")
show("Per delivered order (INR): night vs day", "SELECT * FROM wf")
con.execute("COPY wf TO 'margin_waterfall.csv' (HEADER)")

# 3. city x hour band
con.execute("""CREATE TABLE cb AS
SELECT city, hour_band, COUNT(*) AS orders, ROUND(SUM(gmv)) AS gmv, ROUND(AVG(gmv),1) AS aov,
  ROUND(AVG(net_revenue),1) AS net_revenue_per_order, ROUND(AVG(contribution),1) AS contribution_per_order,
  ROUND(SUM(contribution)) AS total_contribution, ROUND(100*SUM(contribution)/SUM(gmv),1) AS margin_pct_of_gmv,
  MIN(order_hour) AS first_hour
FROM m GROUP BY city, hour_band""")
show("Contribution per order by city and hour band (INR)", """
  SELECT city, hour_band, orders, aov, contribution_per_order, total_contribution, margin_pct_of_gmv
  FROM cb ORDER BY city, first_hour""")
con.execute("COPY (SELECT * EXCLUDE first_hour FROM cb ORDER BY city, first_hour) TO 'margin_by_city_band.csv' (HEADER)")

# 4. what the answer depends on
show("Night: contribution per order under other assumptions", f"""
WITH n AS (SELECT COUNT(*) AS orders, SUM(contribution) AS total, SUM(refund_cost) AS refund_cost,
                  SUM(refund_amount) AS refund_amount FROM m WHERE is_night),
cx AS (SELECT SUM(rc.rider_cost_per_order + {PACK}) AS cost
       FROM o JOIN rc ON rc.hour = o.order_hour WHERE o.status = 'CANCELLED' AND o.is_night)
SELECT 'as modelled' AS case_, ROUND(total / orders, 1) AS per_order FROM n
UNION ALL SELECT 'refund costs only the 22% margin', ROUND((total + refund_cost - {GM} * refund_amount) / orders, 1) FROM n
UNION ALL SELECT 'cancelled orders still cost rider + packaging', ROUND((total - cost) / orders, 1) FROM n, cx""")
show("Night: before the fixed store cost", "SELECT ROUND(AVG(contribution + store_cost),1) AS per_order_before_store_cost, ROUND(AVG(store_cost),1) AS store_cost_per_order FROM m WHERE is_night")

con.execute("COPY (SELECT order_id, customer_id, experiment_group, city, store_id, order_date, week_start, order_hour, hour_band, is_night, gmv, discount, delivery_fee, net_revenue, refund_cost, packaging, rider_cost, store_cost, contribution FROM m) TO 'data/order_margin.csv' (HEADER)")
