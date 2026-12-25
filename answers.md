# Answer table

## Q1
| delivered_orders |
|---|
| 316981 |

```sql
SELECT COUNT(*) AS delivered_orders FROM orders_econ;
```

## Q2
| city | net_gmv_inr |
|---|---|
| Bengaluru | 32123771.74 |
| Mumbai | 29164027.49 |
| Gurugram | 17017372.66 |
| Hyderabad | 16815852.52 |

```sql
SELECT city, ROUND(SUM(gmv - refunded),2) AS net_gmv_inr FROM orders_econ WHERE since_launch=1 GROUP BY city ORDER BY net_gmv_inr DESC;
```

## Q3
| night_share_pct |
|---|
| 16.89 |

```sql
SELECT ROUND(100.0*SUM(is_night)/COUNT(*),2) AS night_share_pct FROM orders_econ WHERE since_launch=1;
```

## Q4
| band | aov_inr |
|---|---|
| night | 475.08 |
| day | 575.3 |

```sql
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS band, ROUND(AVG(gmv),2) AS aov_inr FROM orders_econ WHERE since_launch=1 GROUP BY is_night ORDER BY is_night DESC;
```

## Q5
| band | on_time_pct |
|---|---|
| night | 80.31 |
| day | 66.58 |

```sql
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS band, ROUND(100.0*AVG(on_time),2) AS on_time_pct FROM orders_econ WHERE since_launch=1 GROUP BY is_night ORDER BY is_night DESC;
```

## Q6
| band | cm_per_order_inr |
|---|---|
| night | -21.52 |
| day | 97.17 |

```sql
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS band,
  ROUND((SUM(net_revenue - rider_cost - packaging_cost)
         - CASE is_night WHEN 1 THEN (SELECT SUM(cost) FROM store_nights) ELSE 0 END) / COUNT(*), 2) AS cm_per_order_inr
FROM orders_econ WHERE since_launch=1 GROUP BY is_night ORDER BY is_night DESC;
```

## Q7
| city | night_cm_per_order_inr |
|---|---|
| Hyderabad | -52.14 |
| Gurugram | -50.65 |
| Mumbai | -9.41 |
| Bengaluru | -1.77 |

```sql
WITH o AS (SELECT city, COUNT(*) n, SUM(net_revenue - rider_cost - packaging_cost) v FROM orders_econ WHERE since_launch=1 AND is_night=1 GROUP BY city),
     s AS (SELECT city, SUM(cost) c FROM store_nights GROUP BY city)
SELECT o.city, ROUND((o.v - s.c)/o.n, 2) AS night_cm_per_order_inr FROM o JOIN s USING (city) ORDER BY night_cm_per_order_inr;
```

## Q8
| night_repeat_pct | night_customers |
|---|---|
| 85.72 | 8968 |

```sql
SELECT ROUND(100.0*SUM(n>=2)/COUNT(*),2) AS night_repeat_pct, COUNT(*) AS night_customers
FROM (SELECT customer_id, COUNT(*) n FROM orders_econ WHERE since_launch=1 AND is_night=1 GROUP BY customer_id);
```

## Q9
| band | refund_rate_pct |
|---|---|
| night | 2.719 |
| day | 1.81 |

```sql
SELECT CASE is_night WHEN 1 THEN 'night' ELSE 'day' END AS band, ROUND(100.0*SUM(refunded)/SUM(gmv),3) AS refund_rate_pct FROM orders_econ WHERE since_launch=1 GROUP BY is_night ORDER BY is_night DESC;
```

## Q10
| duplicate_rows_removed |
|---|
| 3702 |

```sql
SELECT (SELECT COUNT(*) FROM raw_orders) - (SELECT COUNT(*) FROM dedup) AS duplicate_rows_removed;
```

## Q11
| utc_raw_rows |
|---|
| 102224 |

```sql
SELECT COUNT(*) AS utc_raw_rows FROM raw_orders WHERE source_system='legacy_pos' AND created_at LIKE '%Z';
```

## Q12
| free_delivery | control | lift_pct |
|---|---|---|
| 0.7467 | 0.6501 | 14.85 |

```sql
WITH u AS (SELECT experiment_group g, COUNT(*) users FROM experiment GROUP BY 1),
     o AS (SELECT experiment_group g, COUNT(*) orders FROM orders_econ WHERE since_launch=1 AND is_night=1 GROUP BY 1),
     r AS (SELECT u.g, 1.0*o.orders/u.users AS per_user FROM u JOIN o USING (g))
SELECT ROUND(f.per_user,4) AS free_delivery, ROUND(c.per_user,4) AS control, ROUND(100*(f.per_user/c.per_user-1),2) AS lift_pct
FROM r f, r c WHERE f.g='free_delivery' AND c.g='control';
```
