-- The modelling table has every loan exactly once.
SELECT (SELECT COUNT(*) FROM mart_pd_dataset) AS rows_, (SELECT COUNT(DISTINCT loan_identifier) FROM mart_pd_dataset) AS loans,
       (SELECT COUNT(*) FROM int_loan_outcome) AS expected
WHERE rows_ <> loans OR rows_ <> expected;
