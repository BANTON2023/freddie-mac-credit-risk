-- A defaulted loan has a default age and a positive balance at default.
SELECT loan_identifier, default_age, ead FROM int_loan_outcome
WHERE defaulted = 1 AND (default_age IS NULL OR ead IS NULL OR ead <= 0);
