-- Monthly revenue and change versus the same month a year earlier
WITH monthly AS (
    SELECT DATE_TRUNC('month', sale_date)::date AS month,
           SUM(revenue_eur)                     AS revenue_eur
    FROM sales
    GROUP BY 1
)
SELECT month,
       ROUND(revenue_eur, 0) AS revenue_eur,
       ROUND(100 * (revenue_eur / LAG(revenue_eur, 12) OVER (ORDER BY month) - 1), 1) AS yoy_change_pct
FROM monthly
ORDER BY month;
