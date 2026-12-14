-- int_loan_month: one row per loan per month, with the labels credit analysts use.
--
-- Built from stg_performance. Adds:
--   dq_bucket       Current / 30 / 60 / 90+ / REO: how late the loan is this month.
--   in_forbearance  1 if the borrower is on an agreed payment pause (plan 'F').
--                   Freddie Mac reports this from 2014, so it matters most for COVID (2020-21).
--   is_default_event       1 if this month counts as DEFAULT under our main rule.
--   is_default_event_ex_fb same, but a 90+ month during forbearance does NOT count.
--
-- Our default rule (the usual one for mortgages, close to the Basel "90 days past due"):
--   a loan defaults the first month it is 90+ days late (3+ missed payments),
--   OR the lender takes the house (REO),
--   OR it ends in a credit loss: third-party sale (02), short sale / charge-off (03),
--      REO disposition (09).
-- Why a second, "ex forbearance" rule? In 2020-21 millions of borrowers paused payments
-- with permission. They show as 90+ late, but many were never in real trouble.
-- Comparing both rules shows how much of 2019's "default" is really COVID pauses.

DROP TABLE IF EXISTS int_loan_month;

CREATE TABLE int_loan_month AS
SELECT
    loan_identifier,
    vintage,
    period,
    loan_age,
    current_upb,
    months_delinquent,
    CASE
        WHEN is_reo = 1                 THEN 'REO'
        WHEN months_delinquent >= 3     THEN '90+'
        WHEN months_delinquent = 2      THEN '60'
        WHEN months_delinquent = 1      THEN '30'
        ELSE 'Current'
    END                                                         AS dq_bucket,
    CASE WHEN assistance_plan = 'F' THEN 1 ELSE 0 END           AS in_forbearance,
    is_modified,
    zero_balance_code,
    zero_balance_upb,

    CASE WHEN months_delinquent >= 3 OR is_reo = 1
              OR zero_balance_code IN ('02', '03', '09') THEN 1 ELSE 0 END
                                                                AS is_default_event,
    CASE WHEN is_reo = 1 OR zero_balance_code IN ('02', '03', '09') THEN 1
         WHEN months_delinquent >= 3 AND COALESCE(assistance_plan, '') <> 'F' THEN 1
         ELSE 0 END                                             AS is_default_event_ex_fb
FROM stg_performance;

CREATE INDEX idx_int_month_loan ON int_loan_month (loan_identifier, period);
CREATE INDEX idx_int_month_vintage_age ON int_loan_month (vintage, loan_age);
