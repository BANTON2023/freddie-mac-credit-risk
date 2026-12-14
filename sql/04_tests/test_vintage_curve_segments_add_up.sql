-- The score bands together contain the same loans as 'All'.
SELECT vintage FROM mart_vintage_curve WHERE loan_age = 1
GROUP BY vintage HAVING SUM(CASE WHEN segment = 'All' THEN loans ELSE -loans END) <> 0;
