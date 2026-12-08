-- Duka Electronics capstone: Day 3 SQL queries (SQLite dialect)
-- NOTE: revenue and cost are stored as integers, so every ratio multiplies by 1.0 first (SQLite divides integers as integers).
-- Run against data/processed/duka.db. Revenue = Completed orders only (Returned and Cancelled excluded).
-- Periods: H1 2025 = 2025-01-01..2025-06-30, H1 2026 = 2026-01-01..2026-06-30.
-- Each query starts with a "-- name:" line so the notebook can load it by name.

-- name: q1_category_growth
-- Q1 (JOIN, GROUP BY, conditional aggregation): revenue, margin and growth by category, H1 2026 vs H1 2025.
SELECT p.category,
       ROUND(SUM(CASE WHEN o.order_date <= '2025-06-30' THEN i.line_revenue END) / 1e6, 2) AS rev_h1_2025_m,
       ROUND(SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_revenue END) / 1e6, 2) AS rev_h1_2026_m,
       ROUND(100.0 * (1.0 * SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_revenue END)
                    / SUM(CASE WHEN o.order_date <= '2025-06-30' THEN i.line_revenue END) - 1), 1) AS rev_growth_pct,
       ROUND(100.0 * (1 - 1.0 * SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_cost END)
                        / SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_revenue END)), 1) AS margin_pct_2026
FROM order_items i
JOIN orders   o ON o.order_id   = i.order_id
JOIN products p ON p.product_id = i.product_id
WHERE o.status = 'Completed'
  AND substr(o.order_date, 6, 2) <= '06'
GROUP BY p.category
ORDER BY rev_h1_2026_m DESC;

-- name: q2_branch_growth
-- Q2 (JOIN, GROUP BY): revenue, margin and growth by branch.
SELECT o.branch,
       ROUND(SUM(CASE WHEN o.order_date <= '2025-06-30' THEN i.line_revenue END) / 1e6, 2) AS rev_h1_2025_m,
       ROUND(SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_revenue END) / 1e6, 2) AS rev_h1_2026_m,
       ROUND(100.0 * (1.0 * SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_revenue END)
                    / SUM(CASE WHEN o.order_date <= '2025-06-30' THEN i.line_revenue END) - 1), 1) AS rev_growth_pct,
       ROUND(100.0 * (1 - 1.0 * SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_cost END)
                        / SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_revenue END)), 1) AS margin_pct_2026
FROM order_items i
JOIN orders o ON o.order_id = i.order_id
WHERE o.status = 'Completed'
  AND substr(o.order_date, 6, 2) <= '06'
GROUP BY o.branch
ORDER BY rev_h1_2026_m DESC;

-- name: q3_channel_value
-- Q3 (GROUP BY with HAVING): orders, basket size and margin by channel and year, H1 only.
SELECT o.channel,
       substr(o.order_date, 1, 4)                                  AS yr,
       COUNT(DISTINCT o.order_id)                                  AS orders,
       ROUND(SUM(i.line_revenue) / 1e6, 2)                         AS revenue_m,
       ROUND(SUM(i.line_revenue) * 1.0 / COUNT(DISTINCT o.order_id), 0) AS avg_order_value,
       ROUND(100.0 * (1 - 1.0 * SUM(i.line_cost) / SUM(i.line_revenue)), 1)   AS margin_pct
FROM orders o
JOIN order_items i ON i.order_id = o.order_id
WHERE o.status = 'Completed'
  AND substr(o.order_date, 6, 2) <= '06'
GROUP BY o.channel, yr
HAVING COUNT(DISTINCT o.order_id) >= 100
ORDER BY o.channel, yr;

-- name: q4_monthly_trend
-- Q4 (window function LAG): monthly revenue with month-on-month change and a 3-month moving average.
WITH monthly AS (
    SELECT substr(o.order_date, 1, 7) AS month, SUM(i.line_revenue) AS revenue
    FROM orders o JOIN order_items i ON i.order_id = o.order_id
    WHERE o.status = 'Completed'
    GROUP BY month
)
SELECT month,
       ROUND(revenue / 1e6, 2) AS revenue_m,
       ROUND(100.0 * (1.0 * revenue / LAG(revenue) OVER (ORDER BY month) - 1), 1) AS mom_pct,
       ROUND(AVG(revenue) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) / 1e6, 2) AS ma3_m
FROM monthly
ORDER BY month;

-- name: q5_rfm_scores
-- Q5 (CTE + window function NTILE): RFM score per registered customer, as of 2026-06-30.
-- Recency = days since last completed order; Frequency = completed orders; Monetary = revenue.
-- NTILE(5) is ordered so that 5 is always the best score.
WITH cust AS (
    SELECT o.customer_id,
           CAST(julianday('2026-06-30') - julianday(MAX(o.order_date)) AS INT) AS recency_days,
           COUNT(DISTINCT o.order_id)                                         AS frequency,
           SUM(i.line_revenue)                                                AS monetary
    FROM orders o JOIN order_items i ON i.order_id = o.order_id
    WHERE o.status = 'Completed' AND o.customer_id IS NOT NULL
    GROUP BY o.customer_id
)
SELECT customer_id, recency_days, frequency, monetary,
       NTILE(5) OVER (ORDER BY recency_days DESC)             AS r_score,
       NTILE(5) OVER (ORDER BY frequency, monetary)           AS f_score,
       NTILE(5) OVER (ORDER BY monetary)                      AS m_score
FROM cust;

-- name: q6_loyalty_orders
-- Q6 (JOIN): one row per completed registered order, with loyalty flag, for the significance test.
SELECT o.order_id, o.customer_id, c.loyalty_member, o.channel, o.branch,
       SUM(i.line_revenue) AS order_value,
       SUM(i.line_revenue - i.line_cost) AS order_margin
FROM orders o
JOIN order_items i ON i.order_id = o.order_id
JOIN customers   c ON c.customer_id = o.customer_id
WHERE o.status = 'Completed'
GROUP BY o.order_id;

-- name: q7_below_cost
-- Q7 (JOIN, GROUP BY with HAVING): lines sold below unit cost, by category and discount band.
SELECT p.category,
       CASE WHEN i.discount_pct >= 20 THEN '20%+' WHEN i.discount_pct >= 15 THEN '15-19%' ELSE 'under 15%' END AS discount_band,
       COUNT(*)                                          AS lines,
       ROUND(SUM(i.line_revenue - i.line_cost) / 1e6, 3) AS margin_m
FROM order_items i
JOIN orders   o ON o.order_id   = i.order_id
JOIN products p ON p.product_id = i.product_id
WHERE o.status = 'Completed' AND i.unit_price < p.unit_cost
GROUP BY p.category, discount_band
HAVING COUNT(*) >= 3
ORDER BY margin_m;

-- name: q8_branch_category_rank
-- Q8 (window function RANK): rank category x branch combinations by H1 2026 gross margin and show growth.
WITH combo AS (
    SELECT o.branch, p.category,
           SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_revenue END)                       AS rev26,
           SUM(CASE WHEN o.order_date <= '2025-06-30' THEN i.line_revenue END)                       AS rev25,
           SUM(CASE WHEN o.order_date >= '2026-01-01' THEN i.line_revenue - i.line_cost END)         AS gm26
    FROM order_items i
    JOIN orders o   ON o.order_id = i.order_id
    JOIN products p ON p.product_id = i.product_id
    WHERE o.status = 'Completed' AND substr(o.order_date, 6, 2) <= '06'
    GROUP BY o.branch, p.category
)
SELECT branch, category,
       ROUND(rev26 / 1e6, 2)                        AS rev_2026_m,
       ROUND(100.0 * (1.0 * rev26 / rev25 - 1), 1)        AS growth_pct,
       ROUND(gm26 / 1e6, 2)                         AS gross_margin_m,
       RANK() OVER (ORDER BY gm26 DESC)             AS margin_rank
FROM combo
ORDER BY margin_rank
LIMIT 10;

-- name: q9_returns_cancellations
-- Q9 (GROUP BY with HAVING): return and cancellation rate by channel, as a share of orders.
SELECT channel,
       COUNT(*) AS orders,
       ROUND(100.0 * SUM(status = 'Returned')  / COUNT(*), 1) AS returned_pct,
       ROUND(100.0 * SUM(status = 'Cancelled') / COUNT(*), 1) AS cancelled_pct
FROM orders
GROUP BY channel
HAVING COUNT(*) > 100;
