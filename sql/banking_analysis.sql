-- =====================================================================
-- Banking Transactions & Customer Behavior Analysis — SQL queries
-- Database: data/banking.db (SQLite).  Tables: transactions, customers, branches
-- Notes: also works on SQL Server / PostgreSQL / MySQL with minor syntax changes
-- =====================================================================

-- ---------------------------------------------------------------------
-- 1) OVERALL KPIs
-- ---------------------------------------------------------------------
SELECT COUNT(*)                                           AS total_transactions,
       COUNT(DISTINCT customer_id)                        AS active_customers,
       ROUND(SUM(CASE WHEN status = 'Completed' THEN amount END), 2) AS total_completed_value,
       ROUND(AVG(CASE WHEN status = 'Completed' THEN amount END), 2) AS avg_transaction_value,
       ROUND(100.0 * SUM(CASE WHEN status = 'Failed' THEN 1 ELSE 0 END) / COUNT(*), 2) AS failure_rate_pct
FROM transactions;

-- ---------------------------------------------------------------------
-- 2) MONTHLY TRANSACTION ACTIVITY + MONTH-OVER-MONTH GROWTH
-- ---------------------------------------------------------------------
WITH monthly AS (
    SELECT year_month,
           COUNT(*)              AS transactions,
           ROUND(SUM(amount), 2) AS total_value
    FROM transactions
    WHERE status = 'Completed'
    GROUP BY year_month
)
SELECT year_month, transactions, total_value,
       ROUND(100.0 * (total_value - LAG(total_value) OVER (ORDER BY year_month))
             / LAG(total_value) OVER (ORDER BY year_month), 2) AS mom_growth_pct
FROM monthly
ORDER BY year_month;

-- ---------------------------------------------------------------------
-- 3) BRANCH PERFORMANCE RANKING (value, customers, failure rate)
-- ---------------------------------------------------------------------
SELECT RANK() OVER (ORDER BY SUM(CASE WHEN t.status='Completed' THEN t.amount END) DESC) AS value_rank,
       b.branch_name,
       b.region,
       COUNT(*)                                   AS transactions,
       COUNT(DISTINCT t.customer_id)              AS unique_customers,
       ROUND(SUM(CASE WHEN t.status='Completed' THEN t.amount END), 0) AS total_value,
       ROUND(100.0 * SUM(CASE WHEN t.status='Failed' THEN 1 ELSE 0 END) / COUNT(*), 2) AS failure_rate_pct
FROM transactions t
JOIN branches b ON b.branch_id = t.branch_id
GROUP BY b.branch_id, b.branch_name, b.region
ORDER BY value_rank;

-- ---------------------------------------------------------------------
-- 4) BRANCH x MONTH: top branch in each month
-- ---------------------------------------------------------------------
WITH bm AS (
    SELECT t.year_month, b.branch_name, SUM(t.amount) AS total_value,
           ROW_NUMBER() OVER (PARTITION BY t.year_month ORDER BY SUM(t.amount) DESC) AS rn
    FROM transactions t
    JOIN branches b ON b.branch_id = t.branch_id
    WHERE t.status = 'Completed'
    GROUP BY t.year_month, b.branch_name
)
SELECT year_month, branch_name AS top_branch, ROUND(total_value, 0) AS total_value
FROM bm WHERE rn = 1 ORDER BY year_month;

-- ---------------------------------------------------------------------
-- 4b) BRANCH GROWTH: 2025 vs 2024
-- ---------------------------------------------------------------------
SELECT b.branch_name,
       ROUND(SUM(CASE WHEN t.year = 2024 THEN t.amount END), 0) AS value_2024,
       ROUND(SUM(CASE WHEN t.year = 2025 THEN t.amount END), 0) AS value_2025,
       ROUND(100.0 * (SUM(CASE WHEN t.year = 2025 THEN t.amount END)
                    - SUM(CASE WHEN t.year = 2024 THEN t.amount END))
                    / SUM(CASE WHEN t.year = 2024 THEN t.amount END), 2) AS yoy_growth_pct
FROM transactions t
JOIN branches b ON b.branch_id = t.branch_id
WHERE t.status = 'Completed'
GROUP BY b.branch_name
ORDER BY yoy_growth_pct DESC;

-- ---------------------------------------------------------------------
-- 5) TRANSACTION TYPE MIX
-- ---------------------------------------------------------------------
SELECT transaction_type,
       COUNT(*)                                     AS transactions,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_transactions,
       ROUND(SUM(amount), 0)                        AS total_value,
       ROUND(AVG(amount), 2)                        AS avg_value
FROM transactions
WHERE status = 'Completed'
GROUP BY transaction_type
ORDER BY total_value DESC;

-- ---------------------------------------------------------------------
-- 6) CHANNEL ADOPTION BY YEAR (digital vs physical)
-- ---------------------------------------------------------------------
SELECT year,
       ROUND(100.0 * SUM(CASE WHEN channel IN ('Mobile App','Online Banking') THEN 1 ELSE 0 END) / COUNT(*), 2) AS digital_pct,
       ROUND(100.0 * SUM(CASE WHEN channel IN ('Branch','ATM') THEN 1 ELSE 0 END) / COUNT(*), 2)              AS physical_pct,
       ROUND(100.0 * SUM(CASE WHEN channel = 'POS' THEN 1 ELSE 0 END) / COUNT(*), 2)                          AS pos_pct
FROM transactions
WHERE status = 'Completed'
GROUP BY year
ORDER BY year;

-- ---------------------------------------------------------------------
-- 7) TOP 20 CUSTOMERS BY TOTAL VALUE (with segment & home branch)
-- ---------------------------------------------------------------------
SELECT c.customer_id, c.segment, b.branch_name AS home_branch,
       COUNT(*)                 AS transactions,
       ROUND(SUM(t.amount), 0)  AS total_value
FROM transactions t
JOIN customers c ON c.customer_id = t.customer_id
JOIN branches  b ON b.branch_id   = c.home_branch_id
WHERE t.status = 'Completed'
GROUP BY c.customer_id, c.segment, b.branch_name
ORDER BY total_value DESC
LIMIT 20;

-- ---------------------------------------------------------------------
-- 8) CUSTOMER SEGMENT BEHAVIOR (Standard / Premium / VIP)
-- ---------------------------------------------------------------------
SELECT c.segment,
       COUNT(DISTINCT c.customer_id)                           AS customers,
       ROUND(1.0 * COUNT(t.transaction_id) / COUNT(DISTINCT c.customer_id), 1) AS tx_per_customer,
       ROUND(SUM(t.amount) / COUNT(DISTINCT c.customer_id), 0) AS value_per_customer,
       ROUND(AVG(t.amount), 0)                                 AS avg_ticket
FROM customers c
JOIN transactions t ON t.customer_id = c.customer_id AND t.status = 'Completed'
GROUP BY c.segment
ORDER BY value_per_customer DESC;

-- ---------------------------------------------------------------------
-- 9) CUSTOMER VALUE QUARTILES (NTILE) — who generates the revenue?
-- ---------------------------------------------------------------------
WITH cust AS (
    SELECT customer_id, SUM(amount) AS total_value
    FROM transactions WHERE status = 'Completed'
    GROUP BY customer_id
), q AS (
    SELECT customer_id, total_value, NTILE(4) OVER (ORDER BY total_value DESC) AS quartile
    FROM cust
)
SELECT quartile,
       COUNT(*)                                          AS customers,
       ROUND(SUM(total_value), 0)                        AS value,
       ROUND(100.0 * SUM(total_value) / SUM(SUM(total_value)) OVER (), 2) AS pct_of_total_value
FROM q GROUP BY quartile ORDER BY quartile;

-- ---------------------------------------------------------------------
-- 10) DORMANT CUSTOMERS: no completed transaction in the last 90 days of data
-- ---------------------------------------------------------------------
WITH last_tx AS (
    SELECT customer_id, MAX(transaction_date) AS last_date
    FROM transactions WHERE status = 'Completed'
    GROUP BY customer_id
)
SELECT COUNT(*) AS dormant_customers
FROM last_tx
WHERE julianday((SELECT MAX(transaction_date) FROM transactions)) - julianday(last_date) > 90;

-- ---------------------------------------------------------------------
-- 11) FAILED TRANSACTIONS: where do failures concentrate?
-- ---------------------------------------------------------------------
SELECT channel, transaction_type,
       COUNT(*) AS total,
       SUM(CASE WHEN status = 'Failed' THEN 1 ELSE 0 END) AS failed,
       ROUND(100.0 * SUM(CASE WHEN status = 'Failed' THEN 1 ELSE 0 END) / COUNT(*), 2) AS failure_rate_pct
FROM transactions
GROUP BY channel, transaction_type
HAVING COUNT(*) > 500
ORDER BY failure_rate_pct DESC
LIMIT 10;

-- ---------------------------------------------------------------------
-- 12) RUNNING (CUMULATIVE) TOTAL PER YEAR
-- ---------------------------------------------------------------------
WITH monthly AS (
    SELECT year, month, SUM(amount) AS value
    FROM transactions WHERE status = 'Completed'
    GROUP BY year, month
)
SELECT year, month, ROUND(value, 0) AS monthly_value,
       ROUND(SUM(value) OVER (PARTITION BY year ORDER BY month), 0) AS ytd_value
FROM monthly ORDER BY year, month;

-- ---------------------------------------------------------------------
-- 13) VIEW for Power BI / reporting
-- ---------------------------------------------------------------------
CREATE VIEW IF NOT EXISTS vw_transactions_enriched AS
SELECT t.transaction_id, t.transaction_date, t.year, t.month, t.year_month,
       t.transaction_type, t.channel, t.amount, t.status,
       c.customer_id, c.gender, c.age, c.segment,
       b.branch_id, b.branch_name, b.city, b.region
FROM transactions t
JOIN customers c ON c.customer_id = t.customer_id
JOIN branches  b ON b.branch_id   = t.branch_id;
