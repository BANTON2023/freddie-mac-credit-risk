-- int_loan_outcome: one row per loan, summing up its whole life.
--
-- This is the table the PD model and vintage curves start from. For each loan:
--   * its traits at origination (from stg_origination),
--   * WHEN it first defaulted (period and loan age), under both default rules,
--   * how much it owed at that moment (EAD, exposure at default),
--   * how and when it ended: paid off, credit loss, sold, or still active,
--   * how long we watched it (needed later: a loan watched for 6 months
--     can't tell us about defaults in month 30; this is called "censoring").

DROP TABLE IF EXISTS int_loan_outcome;

CREATE TABLE int_loan_outcome AS
WITH life AS (
    SELECT
        loan_identifier,
        MIN(period)                                                     AS first_period,
        MAX(period)                                                     AS last_period,
        MAX(loan_age)                                                   AS last_age,
        COUNT(*)                                                        AS months_observed,
        MIN(CASE WHEN is_default_event = 1 THEN period END)             AS default_period,
        MIN(CASE WHEN is_default_event_ex_fb = 1 THEN period END)       AS default_period_ex_fb,
        MAX(in_forbearance)                                             AS ever_forbearance,
        MAX(is_modified)                                                AS ever_modified,
        MAX(zero_balance_code)                                          AS zero_balance_code
    FROM int_loan_month
    GROUP BY loan_identifier
)
SELECT
    o.*,
    l.first_period,
    l.last_period,
    l.last_age,
    l.months_observed,
    l.ever_forbearance,
    l.ever_modified,

    -- Default under the main rule
    CASE WHEN l.default_period IS NOT NULL THEN 1 ELSE 0 END            AS defaulted,
    l.default_period,
    d.loan_age                                                          AS default_age,
    -- EAD: balance owed when default happened. If default is the final
    -- (zero-balance) month, the balance shows 0, so use the removal balance.
    CASE WHEN d.current_upb > 0 THEN d.current_upb ELSE d.zero_balance_upb END
                                                                        AS ead,

    -- Default under the "ex forbearance" rule
    CASE WHEN l.default_period_ex_fb IS NOT NULL THEN 1 ELSE 0 END      AS defaulted_ex_fb,
    l.default_period_ex_fb,
    dx.loan_age                                                         AS default_age_ex_fb,

    -- How the loan ended
    l.zero_balance_code,
    CASE
        WHEN l.zero_balance_code IS NULL                    THEN 'Active'
        WHEN l.zero_balance_code = '01'                     THEN 'Paid off'
        WHEN l.zero_balance_code IN ('02', '03', '09')      THEN 'Credit loss event'
        WHEN l.zero_balance_code IN ('15', '16')            THEN 'Sold (delinquent / reperforming)'
        WHEN l.zero_balance_code = '96'                     THEN 'Defect repurchase'
    END                                                                 AS end_status
FROM stg_origination o
JOIN life l USING (loan_identifier)
LEFT JOIN int_loan_month d
       ON d.loan_identifier = o.loan_identifier AND d.period = l.default_period
LEFT JOIN int_loan_month dx
       ON dx.loan_identifier = o.loan_identifier AND dx.period = l.default_period_ex_fb;

CREATE UNIQUE INDEX idx_int_outcome_loan ON int_loan_outcome (loan_identifier);
