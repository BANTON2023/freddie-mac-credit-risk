-- Every zero-balance code is one Freddie Mac documents.
SELECT DISTINCT zero_balance_code FROM stg_performance
WHERE zero_balance_code IS NOT NULL AND zero_balance_reason IS NULL;
