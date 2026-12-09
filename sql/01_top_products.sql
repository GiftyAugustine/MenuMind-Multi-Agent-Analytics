-- Top 10 products by revenue, with their share of total revenue
SELECT p.name,
       p.category,
       SUM(s.quantity)                                          AS units,
       ROUND(SUM(s.revenue_eur), 0)                             AS revenue_eur,
       ROUND(100 * SUM(s.revenue_eur) / SUM(SUM(s.revenue_eur)) OVER (), 1) AS revenue_share_pct
FROM sales s
JOIN products p USING (product_id)
GROUP BY p.name, p.category
ORDER BY revenue_eur DESC
LIMIT 10;
