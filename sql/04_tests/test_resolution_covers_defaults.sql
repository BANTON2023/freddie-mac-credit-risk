-- Every defaulted loan has a resolution row.
SELECT (SELECT COUNT(*) FROM int_loan_outcome WHERE defaulted = 1) AS expected,
       (SELECT COUNT(*) FROM int_default_resolution) AS actual
WHERE expected <> actual;
