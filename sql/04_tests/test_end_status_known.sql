-- Every loan has a known end status.
SELECT loan_identifier, zero_balance_code FROM int_loan_outcome WHERE end_status IS NULL;
