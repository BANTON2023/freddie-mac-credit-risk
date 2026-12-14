-- Credit scores are either missing or between 300 and 850.
SELECT loan_identifier, fico FROM stg_origination WHERE fico NOT BETWEEN 300 AND 850;
