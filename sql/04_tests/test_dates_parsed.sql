-- Every month and first-payment date converted to a real date.
SELECT loan_identifier, 'period' AS field FROM stg_performance WHERE period IS NULL
UNION ALL
SELECT loan_identifier, 'first_payment_date' FROM stg_origination WHERE first_payment_date IS NULL;
