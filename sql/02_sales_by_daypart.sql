-- How the day splits: units and revenue per daypart
SELECT daypart,
       SUM(quantity)                                        AS units,
       ROUND(SUM(revenue_eur), 0)                           AS revenue_eur,
       ROUND(100.0 * SUM(quantity) / SUM(SUM(quantity)) OVER (), 1) AS units_share_pct
FROM sales
GROUP BY daypart
ORDER BY CASE daypart WHEN 'breakfast' THEN 1 WHEN 'lunch' THEN 2
                      WHEN 'afternoon' THEN 3 WHEN 'dinner' THEN 4 ELSE 5 END;
