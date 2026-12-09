-- Stores ranked by average revenue per trading day
WITH daily AS (
    SELECT store_id, sale_date, SUM(revenue_eur) AS revenue_eur
    FROM sales
    GROUP BY store_id, sale_date
)
SELECT RANK() OVER (ORDER BY AVG(d.revenue_eur) DESC) AS rank,
       st.name,
       st.city,
       COUNT(*)                     AS trading_days,
       ROUND(AVG(d.revenue_eur), 0) AS avg_daily_revenue_eur
FROM daily d
JOIN stores st USING (store_id)
GROUP BY st.name, st.city
ORDER BY rank;
