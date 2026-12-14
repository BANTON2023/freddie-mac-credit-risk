-- Loan-to-value is either missing or a sensible percentage (Freddie Mac discloses 1-998).
SELECT loan_identifier, ltv FROM stg_origination WHERE ltv NOT BETWEEN 1 AND 998;
