-- Every row of every roll-rate matrix adds up to 100%.
SELECT cut_type, cut_value, from_state, ROUND(SUM(pct), 1) AS total FROM mart_roll_rate
GROUP BY cut_type, cut_value, from_state HAVING ABS(SUM(pct) - 100) > 0.05;
