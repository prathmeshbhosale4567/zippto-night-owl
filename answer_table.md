# Answers to the 12 business questions

## Q1. Delivered orders after cleaning (all 16 weeks)

**Answer:** 316,981

```sql
SELECT COUNT(*) AS n FROM o WHERE status = 'DELIVERED'
```

## Q2. Net GMV (GMV minus refunds) by city since launch, ranked

**Answer:** 1. Bengaluru 32,123,771.74; 2. Mumbai 29,164,027.49; 3. Gurugram 17,017,372.66; 4. Hyderabad 16,815,852.52

*Delivered orders placed since launch, day and night. Refunds counted against the order they refund.*

```sql
SELECT RANK() OVER (ORDER BY SUM(gmv - refund_amount) DESC) AS rank, city, ROUND(SUM(gmv - refund_amount), 2) AS net_gmv FROM d GROUP BY city ORDER BY rank
```

## Q3. Share of orders since launch that are night orders (%)

**Answer:** 16.89% (29,343 of 173,726)

```sql
SELECT ROUND(100.0 * AVG(is_night::INT), 2) AS pct, SUM(is_night::INT) AS night, COUNT(*) AS total FROM d
```

## Q4. Average order value (GMV), night vs day, since launch

**Answer:** night 475.08; day 575.3

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part, ROUND(AVG(gmv), 2) AS aov FROM d GROUP BY is_night ORDER BY is_night DESC
```

## Q5. On-time % (delivered within promised minutes), night vs day, since launch

**Answer:** night 80.31%; day 66.58%

*'Within' means delivered_minutes <= promised_minutes. Promise is 15 min at night, 10 min by day.*

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part, ROUND(100.0 * AVG((delivered_minutes <= promised_minutes)::INT), 2) AS pct FROM d GROUP BY is_night ORDER BY is_night DESC
```

## Q6. Contribution margin per order, night vs day, since launch

**Answer:** night -21.52; day +97.17

*Net revenue = 22% x (GMV - discount) + delivery fee, minus rider, packaging and the whole night store bill (16 stores x 56 nights x 2,300 = 2,060,800; no store-night was empty). Refunds are not deducted here, as the question lists no refund line. If refunds are charged in full: night -34.44, day +86.76 (this is the M2 view).*

```sql
WITH fixed AS (SELECT 2300.0 * (SELECT COUNT(*) FROM st WHERE night_enabled) * (SELECT MAX(order_date) - DATE '2026-09-28' + 1 FROM o) AS night_store_bill) SELECT 'night' AS part, ROUND((SUM(net_revenue - packaging - rider_cost) - MAX(night_store_bill)) / COUNT(*), 2) AS per_order FROM m, fixed WHERE is_night AND order_date >= DATE '2026-09-28' UNION ALL SELECT 'day', ROUND(AVG(net_revenue - packaging - rider_cost), 2) FROM m WHERE NOT is_night AND order_date >= DATE '2026-09-28'
```

## Q7. City with the most negative contribution margin per night order

**Answer:** Hyderabad (-52.14); then Gurugram (-50.65), Mumbai (-9.41), Bengaluru (-1.77)

*Hyderabad is the most negative under every refund treatment I tried (-52.1, -54.7, -63.6).*

```sql
SELECT m.city, ROUND((SUM(net_revenue - packaging - rider_cost) - 2300.0 * MAX(s.n) * (SELECT MAX(order_date) - DATE '2026-09-28' + 1 FROM o)) / COUNT(*), 2) AS per_order FROM m JOIN (SELECT city, COUNT(*) AS n FROM st WHERE night_enabled GROUP BY city) s USING (city) WHERE is_night GROUP BY m.city ORDER BY per_order
```

## Q8. Night repeat rate: % of night customers (since launch) with 2+ night orders

**Answer:** 85.72% (7,687 of 8,968 customers)

```sql
WITH c AS (SELECT customer_id, COUNT(*) AS n FROM d WHERE is_night GROUP BY customer_id) SELECT ROUND(100.0 * AVG((n >= 2)::INT), 2) AS pct, SUM((n >= 2)::INT) AS repeaters, COUNT(*) AS customers FROM c
```

## Q9. Refund rate (refunded GMV as % of GMV), night vs day, since launch

**Answer:** night 2.72%; day 1.81%

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS part, ROUND(100 * SUM(refund_amount) / SUM(gmv), 2) AS pct FROM d GROUP BY is_night ORDER BY is_night DESC
```

## Q10. Duplicate order rows removed

**Answer:** 3,702

*1,133 exact copies + 2,569 repeats of the same order_id (city spelled differently, or app copy and UTC legacy_pos copy). Of the 3,702, 3,562 are orders, 123 refund rows and 17 test rows.*

```sql
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS removed, COUNT(*) - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw)) AS exact FROM raw
```

## Q11. Raw rows with timestamps stamped in UTC

**Answer:** 102,224

*Counted on the raw file, before removing duplicates (102,044 remain after exact duplicates are dropped).*

```sql
SELECT COUNT(*) AS n FROM raw WHERE created_at LIKE '%Z'
```

## Q12. Night orders per assigned user since launch, free-delivery vs control, and % lift

**Answer:** control: 13,589 orders / 20,902 users = 0.6501; free_delivery: 15,754 orders / 21,098 users = 0.7467; lift +14.85%

*Denominator is every assigned user, including those with no night order. This is a raw difference, not yet a significance test (M4).*

```sql
WITH u AS (SELECT experiment_group AS grp, COUNT(*) AS users FROM ex GROUP BY 1), n AS (SELECT e.experiment_group AS grp, COUNT(*) AS night_orders FROM d JOIN ex e USING (customer_id) WHERE d.is_night GROUP BY 1), r AS (SELECT grp, users, night_orders, night_orders * 1.0 / users AS per_user FROM u JOIN n USING (grp)) SELECT grp, users, night_orders, ROUND(per_user, 4) AS per_user, ROUND(100 * (per_user / MAX(per_user) FILTER (WHERE grp = 'control') OVER () - 1), 2) AS lift_pct FROM r ORDER BY grp
```
