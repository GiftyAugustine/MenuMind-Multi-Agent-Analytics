-- Did promotions work? Average daily units during each promo vs the 28 days before it
WITH promo_days AS (
    SELECT pr.promo_id, p.name, pr.discount_pct, s.sale_date, SUM(s.quantity) AS units,
           CASE WHEN s.sale_date BETWEEN pr.start_date AND pr.end_date THEN 'during' ELSE 'before' END AS period
    FROM promotions pr
    JOIN products p USING (product_id)
    JOIN sales s
      ON s.product_id = pr.product_id
     AND s.sale_date BETWEEN pr.start_date - 28 AND pr.end_date
    GROUP BY pr.promo_id, p.name, pr.discount_pct, s.sale_date, period
)
SELECT promo_id,
       name,
       discount_pct,
       ROUND(AVG(units) FILTER (WHERE period = 'before'), 0) AS avg_units_before,
       ROUND(AVG(units) FILTER (WHERE period = 'during'), 0) AS avg_units_during,
       ROUND(100 * (AVG(units) FILTER (WHERE period = 'during')
                  / AVG(units) FILTER (WHERE period = 'before') - 1), 0) AS uplift_pct
FROM promo_days
GROUP BY promo_id, name, discount_pct
ORDER BY promo_id;
