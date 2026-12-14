-- int_default_resolution: for every loan that DEFAULTED (step 4 main rule),
-- how did the story end, and what share of the money was lost?
--
-- LGD (loss given default) = money lost / balance owed when the loan defaulted (EAD).
-- A defaulted loan can end three ways:
--   Cured       the borrower caught up and later paid the loan off in full -> LGD = 0
--   Loss exit   house or loan sold at a loss (codes 02, 03, 09, 15)       -> LGD = actual_loss / EAD
--   Unresolved  still running, or ended in a way with no loss figure
--               (16 = reperforming securitization, 96 = defect repurchase) -> left out
-- Leaving unresolved loans out is standard for "workout LGD", but it biases
-- recent vintages: their slow, expensive cases haven't finished yet.

DROP TABLE IF EXISTS int_default_resolution;

CREATE TABLE int_default_resolution AS
SELECT
    o.loan_identifier,
    o.vintage,
    o.ltv,
    o.mi_pct,
    o.fico,
    o.original_upb,
    o.default_age,
    o.ead,
    l.zero_balance_code,
    l.actual_loss,
    l.net_sales_proceeds,
    l.mi_recoveries,
    l.total_expenses,
    CASE
        WHEN o.end_status = 'Paid off'                                          THEN 'Cured'
        WHEN l.zero_balance_code IN ('02', '03', '09', '15') AND l.actual_loss IS NOT NULL THEN 'Loss exit'
        ELSE 'Unresolved'
    END                                                                         AS resolution,
    CASE
        WHEN o.end_status = 'Paid off' THEN 0.0
        WHEN l.zero_balance_code IN ('02', '03', '09', '15') AND l.actual_loss IS NOT NULL
             -- a few sales recover more than owed (negative loss): floor at 0;
             -- costs can exceed the balance: cap at 150%
             THEN MIN(MAX(l.actual_loss / o.ead, 0.0), 1.5)
    END                                                                         AS lgd
FROM int_loan_outcome o
LEFT JOIN int_loan_loss l USING (loan_identifier)
WHERE o.defaulted = 1;
