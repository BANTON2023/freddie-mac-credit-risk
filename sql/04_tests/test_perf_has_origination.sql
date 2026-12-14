-- Every monthly record belongs to a known loan (no orphans).
SELECT DISTINCT p.loan_identifier FROM stg_performance p
LEFT JOIN stg_origination o USING (loan_identifier) WHERE o.loan_identifier IS NULL;
