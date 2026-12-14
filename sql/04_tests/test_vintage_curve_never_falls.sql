-- A cumulative rate can only go up (or stay flat) as loans age.
SELECT vintage, segment, loan_age FROM (
  SELECT *, LAG(cum_default_pct) OVER (PARTITION BY vintage, segment ORDER BY loan_age) AS prev
  FROM mart_vintage_curve) WHERE cum_default_pct < prev;
