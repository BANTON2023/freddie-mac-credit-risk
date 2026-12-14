-- A loan ends (zero balance) at most once.
SELECT loan_identifier, COUNT(*) AS n FROM stg_performance WHERE zero_balance_code IS NOT NULL
GROUP BY loan_identifier HAVING n > 1;
