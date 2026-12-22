"""Zippto Night Owl - step 1: data audit (changes nothing, only counts).
Run from the repo root, with the CSVs inside a data/ folder:
    pip install duckdb pandas
    python 01_audit.py
"""
import duckdb

con = duckdb.connect()
# keep created_at as text: the file mixes two timestamp formats
con.execute("""CREATE TABLE raw AS
    SELECT * FROM read_csv('data/orders.csv', header=true, types={'created_at':'VARCHAR'})""")

def show(title, sql):
    print(f"\n=== {title} ===")
    print(con.execute(sql).df().to_string(index=False))

show("1. Exact duplicate rows", """
    SELECT (SELECT COUNT(*) FROM raw) AS total_rows,
           (SELECT COUNT(*) FROM raw) - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw)) AS exact_dupes
""")

show("2. City spellings (brackets reveal trailing spaces)", """
    SELECT '[' || city || ']' AS city, COUNT(*) AS n FROM raw GROUP BY city ORDER BY n DESC
""")

show("3. Timestamp format by source (Z = UTC, no Z = IST)", """
    SELECT source_system, created_at LIKE '%Z' AS is_utc, COUNT(*) AS n FROM raw GROUP BY ALL
""")

show("4. Same order_id still repeated after removing exact duplicates", """
    WITH d AS (SELECT DISTINCT * FROM raw),
    g AS (SELECT order_id, COUNT(DISTINCT source_system) AS sources
          FROM d GROUP BY order_id HAVING COUNT(*) > 1)
    SELECT CASE sources WHEN 2 THEN 'app + legacy_pos (IST vs UTC)'
                        ELSE 'same source (city spelling differs)' END AS kind,
           COUNT(*) AS extra_rows
    FROM g GROUP BY 1
""")

show("5. Test orders", """
    SELECT customer_id, LEFT(order_id, 1) AS id_prefix, COUNT(DISTINCT order_id) AS orders,
           MIN(gmv) AS min_gmv, MAX(gmv) AS max_gmv
    FROM raw WHERE is_test GROUP BY ALL
""")

# one row per order_id, timestamps converted to IST
con.execute("""CREATE TABLE clean_ts AS
    SELECT order_id, ANY_VALUE(status) AS status, ANY_VALUE(gmv) AS gmv,
           ANY_VALUE(is_test) AS is_test,
           ANY_VALUE(CASE WHEN created_at LIKE '%Z'
               THEN REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '')::TIMESTAMP + INTERVAL '330 minutes'
               ELSE created_at::TIMESTAMP END) AS ts_ist
    FROM raw GROUP BY order_id""")

show("6. Refunds are separate negative rows: how late, how much?", """
    SELECT date_diff('minute', o.ts_ist, r.ts_ist) / 60.0 AS hours_after_order,
           COUNT(*) AS refunds,
           ROUND(MIN(-r.gmv / o.gmv), 2) AS min_share,
           ROUND(MAX(-r.gmv / o.gmv), 2) AS max_share
    FROM clean_ts r JOIN clean_ts o ON r.order_id = o.order_id || '-R'
    GROUP BY 1
""")

show("7. PROOF: night launched 28 Sep, so 'before' should have no 00:00-04:00 rows", """
    SELECT CASE WHEN status = 'REFUNDED' THEN 'refund rows' ELSE 'real orders' END AS row_type,
           COUNT(*) AS night_rows_before_launch
    FROM clean_ts
    WHERE NOT is_test AND hour(ts_ist) < 4 AND ts_ist < TIMESTAMP '2026-09-28'
    GROUP BY 1
""")

show("8. Status mix (cancelled orders still carry a positive GMV)", """
    SELECT status, COUNT(*) AS n, ROUND(SUM(gmv)) AS gmv FROM clean_ts WHERE NOT is_test GROUP BY status
""")
