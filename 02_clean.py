"""Zippto Night Owl - step 2: clean the data.
Run from the repo root (same place as 01_audit.py):  python 02_clean.py
Creates data/clean_orders.csv (one row per real order) and data_quality_log.csv.
"""
import duckdb

con = duckdb.connect()
log = []

def one(sql):                      # run a query that returns a single number
    return con.execute(sql).fetchone()[0]

def rows(table):
    return one(f"SELECT COUNT(*) FROM {table}")

def note(issue, fix, affected, before, after):
    log.append((issue, fix, affected, rows(before), rows(after)))

con.execute("""CREATE TABLE raw AS SELECT * FROM
    read_csv('data/orders.csv', header=true, types={'created_at':'VARCHAR'})""")

# 1. exact duplicate rows
con.execute("CREATE TABLE s1 AS SELECT DISTINCT * FROM raw")
note("Exact duplicate rows", "Kept one copy", rows('raw') - rows('s1'), 'raw', 's1')

# 2. city spellings (an unknown spelling would become NULL and fail the checks below)
con.execute("""CREATE TABLE s2 AS SELECT * REPLACE (
    CASE lower(trim(city))
        WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
        WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad'
    END AS city) FROM s1""")
changed = one("""SELECT COUNT(*) FROM s1 WHERE city NOT IN
    ('Bengaluru','Mumbai','Gurugram','Hyderabad')""")
note("City spelled in different ways", "Mapped to 4 city names", changed, 's1', 's2')

# 3. UTC and IST mixed: times ending in Z are UTC, so add 5 h 30 min
con.execute("""CREATE TABLE s3 AS SELECT *,
    CASE WHEN created_at LIKE '%Z'
         THEN REPLACE(REPLACE(created_at,'T',' '),'Z','')::TIMESTAMP + INTERVAL '330 minutes'
         ELSE created_at::TIMESTAMP END AS ts_ist
    FROM s2""")
note("UTC and IST mixed", "Converted UTC to IST",
     one("SELECT COUNT(*) FROM s3 WHERE created_at LIKE '%Z'"), 's2', 's3')
wrong_night = one("""SELECT COUNT(*) FROM s3 WHERE created_at LIKE '%Z'
    AND (hour(REPLACE(REPLACE(created_at,'T',' '),'Z','')::TIMESTAMP) < 4) <> (hour(ts_ist) < 4)""")

# 4. same order stored twice. PROOF: once city and time are fixed, the copies are identical
identical = one("""SELECT COUNT(*) FROM
    (SELECT DISTINCT * EXCLUDE (source_system, created_at) FROM s3)""")
assert identical == one("SELECT COUNT(DISTINCT order_id) FROM s3"), "copies disagree"
con.execute("""CREATE TABLE s4 AS SELECT * EXCLUDE (rn) FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY source_system) AS rn FROM s3)
    WHERE rn = 1""")
note("Same order_id stored twice", "Kept one row (app copy first)", rows('s3') - rows('s4'), 's3', 's4')

# 5. test orders
con.execute("CREATE TABLE s5 AS SELECT * FROM s4 WHERE NOT is_test")
note("Test orders", "Removed", rows('s4') - rows('s5'), 's4', 's5')

# 6. refunds: move each negative row onto its original order
con.execute("""CREATE TABLE refunds AS
    SELECT REPLACE(order_id,'-R','') AS order_id, -gmv AS refund_amount, ts_ist AS refund_ts
    FROM s5 WHERE status = 'REFUNDED'""")
wrong_refund = one("""SELECT COUNT(*) FROM refunds r JOIN s5 o USING (order_id)
    WHERE (hour(r.refund_ts) < 4) <> (hour(o.ts_ist) < 4)""")
con.execute("""CREATE TABLE s6 AS
    SELECT o.*, COALESCE(r.refund_amount, 0) AS refund_amount
    FROM s5 o LEFT JOIN refunds r USING (order_id)
    WHERE o.status <> 'REFUNDED'""")
note("Refunds as separate negative rows", "Added refund_amount to the original order",
     rows('refunds'), 's5', 's6')

# 7. cancelled orders are kept, but their GMV is not real sales
note("Cancelled orders carry GMV", "Kept; count money only for DELIVERED",
     one("SELECT COUNT(*) FROM s6 WHERE status='CANCELLED'"), 's6', 's6')

con.execute("""CREATE TABLE clean AS SELECT
    order_id, customer_id, store_id, rider_id, city,
    ts_ist AS order_ts_ist, CAST(ts_ist AS DATE) AS order_date, hour(ts_ist) AS order_hour,
    CAST(date_trunc('week', ts_ist) AS DATE) AS week_start, hour(ts_ist) < 4 AS is_night,
    source_system, status, gmv, discount, refund_amount, delivery_fee, promo_code,
    promised_minutes, delivered_minutes
    FROM s6 ORDER BY order_ts_ist, order_id""")

# checks: the script stops here if any of these fails
checks = {
  "order_id is unique": "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM clean",
  "no unknown city": "SELECT COUNT(*) FROM clean WHERE city IS NULL",
  "no refund bigger than its order": "SELECT COUNT(*) FROM clean WHERE refund_amount > gmv",
  "every refund found its order": f"SELECT {rows('refunds')} - COUNT(*) FROM clean WHERE refund_amount > 0",
  "no night orders before launch": "SELECT COUNT(*) FROM clean WHERE is_night AND order_date < DATE '2026-09-28'",
  "no night orders at day-only stores": """SELECT COUNT(*) FROM clean c
      JOIN read_csv('data/stores.csv') s USING (store_id) WHERE c.is_night AND NOT s.night_enabled""",
  "night delivery fee matches experiment group": """SELECT COUNT(*) FROM clean c
      JOIN read_csv('data/experiment_assignment.csv') e USING (customer_id)
      WHERE c.is_night AND c.delivery_fee <> CASE e.experiment_group WHEN 'control' THEN 25 ELSE 0 END""",
}
for name, sql in checks.items():
    bad = one(sql)
    print(("PASS " if bad == 0 else "FAIL ") + name)
    assert bad == 0, name

con.execute("COPY clean TO 'data/clean_orders.csv' (HEADER)")
con.execute("CREATE TABLE q (issue TEXT, fix TEXT, rows_affected INT, rows_before INT, rows_after INT)")
con.executemany("INSERT INTO q VALUES (?,?,?,?,?)", log)
con.execute("COPY q TO 'data_quality_log.csv' (HEADER)")
print(con.execute("SELECT * FROM q").df().to_string(index=False))
print("UTC rows that would be wrongly tagged night/day:", wrong_night)
print("Refunds that would be wrongly tagged night/day:", wrong_refund)
print(con.execute("SELECT status, COUNT(*) AS n FROM clean GROUP BY status").df().to_string(index=False))
