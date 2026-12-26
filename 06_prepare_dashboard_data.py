"""Zippto Night Owl - step 6: make the small file the live dashboard reads.
Run from the repo root after 03_margin.py:  python 06_prepare_dashboard_data.py
Creates dashboard_data.parquet (one row per delivered order, only the columns the dashboard needs, no raw order ids).
Unlike data/, this file IS committed, because the online dashboard has to load it.
"""
import duckdb

con = duckdb.connect()
con.execute("CREATE TABLE m AS SELECT * FROM read_csv('data/order_margin.csv')")      # from 03_margin.py
con.execute("CREATE TABLE o AS SELECT * FROM read_csv('data/clean_orders.csv')")      # from 02_clean.py
con.execute("""
COPY (
  SELECT m.customer_id, m.city, m.store_id, m.week_start, m.order_date, m.hour_band, m.experiment_group, m.is_night,
         ROUND(m.gmv, 2) AS gmv, ROUND(m.discount, 2) AS discount, ROUND(m.delivery_fee, 2) AS delivery_fee,
         ROUND(m.net_revenue, 4) AS net_revenue, ROUND(m.refund_cost, 2) AS refund, ROUND(m.packaging, 2) AS packaging,
         ROUND(m.rider_cost, 2) AS rider_cost, ROUND(m.store_cost, 4) AS store_cost,
         (o.delivered_minutes <= o.promised_minutes)::TINYINT AS on_time
  FROM m JOIN o USING (order_id)
  ORDER BY m.order_date, m.store_id
) TO 'dashboard_data.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)""")
import os
n = con.execute("SELECT COUNT(*) FROM read_parquet('dashboard_data.parquet')").fetchone()[0]
print(f"dashboard_data.parquet: {n:,} rows, {os.path.getsize('dashboard_data.parquet')/1e6:.1f} MB")
assert n == 316981, "expected 316,981 delivered orders"
