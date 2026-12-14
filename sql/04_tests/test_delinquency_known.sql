-- Delinquency is a number of months, or the loan is REO. Anything else is an unknown code.
SELECT loan_identifier, period FROM stg_performance WHERE months_delinquent IS NULL AND is_reo = 0;
