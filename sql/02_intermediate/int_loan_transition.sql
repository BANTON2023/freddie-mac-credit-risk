-- int_loan_transition: for every loan-month, where was the loan THIS month and
-- where did it go NEXT month?
--
-- This is the raw material for roll rates (step 6). Example rows:
--   Current -> Current      paid on time again (most rows)
--   Current -> 30           missed a payment
--   60      -> 90+          missed another one: "rolled forward"
--   60      -> Current      caught up: "cured"
--   Current -> Paid off     loan ended, fully repaid
--
-- How "next month" is found: LEAD() looks at the following row of the same loan,
-- ordered by month. If that next row is the month the loan ended (zero balance),
-- the next state is how it ended instead of a lateness bucket.
-- The loan's last row has no next month, so it isn't a transition and is left out.

DROP TABLE IF EXISTS int_loan_transition;

CREATE TABLE int_loan_transition AS
WITH ordered AS (
    SELECT
        loan_identifier, vintage, period, loan_age, dq_bucket, in_forbearance, zero_balance_code,
        LEAD(period)            OVER w AS next_period,
        LEAD(dq_bucket)         OVER w AS next_bucket,
        LEAD(zero_balance_code) OVER w AS next_zero_balance_code
    FROM int_loan_month
    WINDOW w AS (PARTITION BY loan_identifier ORDER BY period)
)
SELECT
    loan_identifier,
    vintage,
    period,
    loan_age,
    -- Calendar era: the economy matters as much as the borrower
    CASE WHEN period BETWEEN '2008-01-01' AND '2011-12-01' THEN 'Crisis 2008-11'
         WHEN period BETWEEN '2020-04-01' AND '2021-12-01' THEN 'COVID 2020-21'
         ELSE 'Normal times' END                                    AS era,
    in_forbearance,
    dq_bucket                                                       AS from_state,
    CASE
        WHEN next_zero_balance_code = '01'                 THEN 'Paid off'
        WHEN next_zero_balance_code IN ('02', '03', '09')  THEN 'Loss exit'
        WHEN next_zero_balance_code IS NOT NULL            THEN 'Sold / other exit'
        ELSE next_bucket
    END                                                             AS to_state,
    -- months between the two rows: should be 1 (checked in a test)
    (CAST(strftime('%Y', next_period) AS INTEGER) * 12 + CAST(strftime('%m', next_period) AS INTEGER))
  - (CAST(strftime('%Y', period) AS INTEGER) * 12 + CAST(strftime('%m', period) AS INTEGER))
                                                                    AS month_gap
FROM ordered
WHERE next_period IS NOT NULL          -- the last row has no "next month"
  AND zero_balance_code IS NULL;       -- a loan that already ended can't move on
