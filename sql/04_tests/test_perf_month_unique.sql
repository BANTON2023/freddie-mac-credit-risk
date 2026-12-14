-- A loan has at most one record per month.
SELECT loan_identifier, period, COUNT(*) AS n FROM stg_performance GROUP BY loan_identifier, period HAVING n > 1;
