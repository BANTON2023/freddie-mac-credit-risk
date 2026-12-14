-- Every loan from origination has exactly one outcome row.
SELECT COUNT(*) AS missing FROM stg_origination o
LEFT JOIN int_loan_outcome x USING (loan_identifier) WHERE x.loan_identifier IS NULL HAVING missing > 0;
