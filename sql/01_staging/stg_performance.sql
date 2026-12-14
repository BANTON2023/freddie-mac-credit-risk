-- stg_performance: one clean row per loan per month.
--
-- This is the heart of credit analysis: every month we see the balance,
-- how many payments are missed, and whether the loan ended (and how).
-- Codes come from Freddie Mac's General User Guide, "Monthly Performance Data File".
--
-- Key field: current_loan_delinquency_status
--   '0'  = current (or less than 30 days late)
--   '1'  = 30-59 days late, '2' = 60-89, '3' = 90-119 ... capped at 99
--   'RA' = REO Acquisition: the lender took the house back
--   'XX' = not available
-- We keep it as a number of missed payments (months_delinquent) and flag REO separately.

DROP TABLE IF EXISTS stg_performance;

CREATE TABLE stg_performance AS
SELECT
    loan_identifier,
    vintage,
    date(substr(period, 1, 4) || '-' || substr(period, 5, 2) || '-01')       AS period,
    CAST(loan_age AS INTEGER)                                               AS loan_age,
    CAST(current_actual_upb AS REAL)                                        AS current_upb,
    CAST(current_interest_rate AS REAL)                                     AS current_rate,

    CASE WHEN current_loan_delinquency_status IN ('RA', 'XX', '') THEN NULL
         ELSE CAST(current_loan_delinquency_status AS INTEGER) END          AS months_delinquent,
    CASE WHEN current_loan_delinquency_status = 'RA' THEN 1 ELSE 0 END      AS is_reo,

    CASE modification_flag WHEN 'Y' THEN 1 WHEN 'P' THEN 1 ELSE 0 END       AS is_modified,
    CASE payment_deferral_flag WHEN 'Y' THEN 1 ELSE 0 END                   AS is_deferral,
    NULLIF(borrower_assistance_plan, '')                                    AS assistance_plan, -- F, R, T, N, 7

    -- How the loan ended (only filled in its final month)
    NULLIF(zero_balance_code, '')                                           AS zero_balance_code,
    CASE zero_balance_code
         WHEN '01' THEN 'Prepaid or matured'
         WHEN '02' THEN 'Third-party sale'
         WHEN '03' THEN 'Short sale or charge-off'
         WHEN '09' THEN 'REO disposition'
         WHEN '15' THEN 'Whole loan sale'
         WHEN '16' THEN 'Reperforming loan securitization'
         WHEN '96' THEN 'Defect repurchase' END                             AS zero_balance_reason,
    CASE WHEN zero_balance_effective_date <> '' THEN
         date(substr(zero_balance_effective_date, 1, 4) || '-' || substr(zero_balance_effective_date, 5, 2) || '-01')
         END                                                                AS zero_balance_date,
    CAST(NULLIF(zero_balance_removal_upb, '') AS REAL)                      AS zero_balance_upb,

    -- Loss fields (only for loans that ended in a credit event)
    CAST(NULLIF(actual_loss, '') AS REAL)                                   AS actual_loss,
    CAST(NULLIF(net_sales_proceeds, '') AS REAL)                            AS net_sales_proceeds,
    CAST(NULLIF(mi_recoveries, '') AS REAL)                                 AS mi_recoveries,
    CAST(NULLIF(total_expenses, '') AS REAL)                                AS total_expenses,
    NULLIF(CAST(NULLIF(estimated_ltv, '') AS INTEGER), 999)                 AS estimated_ltv
FROM raw_performance;

CREATE INDEX idx_stg_perf_loan ON stg_performance (loan_identifier, period);
