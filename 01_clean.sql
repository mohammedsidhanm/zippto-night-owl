-- Input tables (loaded as-is from the CSVs): raw_orders, stores, customers, experiment, rider_cost

-- 1. Timestamps to IST (legacy_pos rows are UTC, marked with a trailing Z) and city spellings
CREATE TABLE std AS
SELECT order_id, customer_id, store_id, rider_id,
  CASE LOWER(TRIM(city))
    WHEN 'mumbai' THEN 'Mumbai'       WHEN 'bombay' THEN 'Mumbai'
    WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
    WHEN 'gurugram' THEN 'Gurugram'   WHEN 'gurgaon' THEN 'Gurugram'
    WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad'
  END AS city,
  CASE WHEN source_system = 'legacy_pos'
       THEN datetime(REPLACE(REPLACE(created_at,'T',' '),'Z',''), '+330 minutes')
       ELSE datetime(created_at) END AS ts_ist,
  status, gmv, discount, delivery_fee, promo_code, promised_minutes,
  NULLIF(delivered_minutes,'') AS delivered_minutes, is_test
FROM raw_orders;

-- 2. Remove duplicates (after step 1 the copies of an order_id are identical)
CREATE TABLE dedup AS
SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY ts_ist) AS rn FROM std)
WHERE rn = 1;

-- 3. Remove test orders
CREATE TABLE clean AS SELECT * FROM dedup WHERE is_test = 'False';

-- 4. Refund rows have ids like O0123456-R; link them to the original order
CREATE TABLE refunds AS
SELECT SUBSTR(order_id, 1, LENGTH(order_id) - 2) AS order_id, -SUM(gmv) AS refunded
FROM clean WHERE status = 'REFUNDED' GROUP BY 1;

-- 5. Order-level fact table: delivered orders with flags and unit economics
CREATE TABLE base AS
SELECT c.order_id, c.customer_id, c.store_id, c.city, c.ts_ist,
  date(c.ts_ist) AS order_date,
  CAST(strftime('%H', c.ts_ist) AS INTEGER) AS hour,
  CASE WHEN CAST(strftime('%H', c.ts_ist) AS INTEGER) < 4 THEN 1 ELSE 0 END AS is_night,
  CASE WHEN c.ts_ist >= '2026-09-28 00:00:00' THEN 1 ELSE 0 END AS since_launch,
  CAST((julianday(date(c.ts_ist)) - julianday('2026-08-03')) / 7 AS INTEGER) + 1 AS week,
  c.gmv, c.discount, c.delivery_fee, COALESCE(r.refunded, 0) AS refunded,
  CASE WHEN CAST(c.delivered_minutes AS REAL) <= c.promised_minutes THEN 1 ELSE 0 END AS on_time,
  e.experiment_group
FROM clean c
LEFT JOIN refunds r USING (order_id)
LEFT JOIN experiment e USING (customer_id)
WHERE c.status = 'DELIVERED';

-- Night store cost: every night-enabled store, every night since launch (56 nights)
CREATE TABLE store_nights AS
WITH RECURSIVE n(d) AS (SELECT '2026-09-28' UNION ALL SELECT date(d,'+1 day') FROM n WHERE d < '2026-11-22')
SELECT s.store_id, s.city, n.d AS night, 2300.0 AS cost FROM stores s, n WHERE s.night_enabled = 'True';

CREATE TABLE orders_econ AS
WITH per_night AS (SELECT store_id, order_date, COUNT(*) AS n FROM base WHERE is_night=1 AND since_launch=1 GROUP BY 1,2)
SELECT b.*,
  0.22 * (b.gmv - b.discount) + b.delivery_fee AS net_revenue,
  rc.rider_cost_per_order AS rider_cost,
  7.0 AS packaging_cost,
  CASE WHEN b.is_night=1 AND b.since_launch=1 THEN 2300.0 / p.n ELSE 0 END AS store_cost
FROM base b
JOIN rider_cost rc ON rc.hour = b.hour
LEFT JOIN per_night p ON p.store_id=b.store_id AND p.order_date=b.order_date;
