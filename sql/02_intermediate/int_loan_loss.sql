-- int_loan_loss: what Freddie Mac actually lost on each loan that ended.
--
-- When a defaulted loan is finally resolved (house sold after foreclosure,
-- short sale, third-party sale), Freddie Mac reports the money trail on the
-- loan's last row:
--   zero_balance_upb    balance still owed when the loan was closed out
--   net_sales_proceeds  what the house sold for, after selling costs
--   mi_recoveries       paid by mortgage insurance
--   total_expenses      legal fees, upkeep, taxes while the house was held
--   actual_loss         Freddie Mac's own bottom line (negative = money lost)
-- One row per loan that has a zero-balance code; the 9.5-million-row monthly
-- table is scanned once here so later steps stay fast.

DROP TABLE IF EXISTS int_loan_loss;

CREATE TABLE int_loan_loss AS
SELECT
    loan_identifier,
    vintage,
    MAX(zero_balance_code)   AS zero_balance_code,
    MAX(zero_balance_date)   AS zero_balance_date,
    MAX(zero_balance_upb)    AS zero_balance_upb,
    MAX(actual_loss)         AS actual_loss,
    MAX(net_sales_proceeds)  AS net_sales_proceeds,
    MAX(mi_recoveries)       AS mi_recoveries,
    MAX(total_expenses)      AS total_expenses
FROM stg_performance
WHERE zero_balance_code IS NOT NULL OR actual_loss IS NOT NULL
GROUP BY loan_identifier, vintage;

CREATE UNIQUE INDEX idx_int_loss_loan ON int_loan_loss (loan_identifier);
