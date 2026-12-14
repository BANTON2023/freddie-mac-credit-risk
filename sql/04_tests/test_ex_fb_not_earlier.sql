-- Ignoring forbearance can only delay or remove a default, never make it earlier.
SELECT loan_identifier FROM int_loan_outcome
WHERE defaulted_ex_fb = 1 AND (defaulted = 0 OR default_period_ex_fb < default_period);
