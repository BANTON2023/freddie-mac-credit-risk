-- mart_vintage_curve: the classic credit chart. For each vintage (year the loans
-- were made) and each loan age (months since the first payment), what share of the
-- original loans has defaulted SO FAR?
--
-- How to read it: if the 2007 line is at 10% at age 36, then 3 years in, 1 in 10
-- loans made in 2007 had already defaulted. Steeper and higher = worse vintage.
-- Comparing vintages AT THE SAME AGE is fair; comparing calendar dates is not,
-- because older vintages have simply had more time to go bad.
--
-- Measured several ways:
--   cum_default_pct        share of loans defaulted, main rule (step 4)
--   cum_default_ex_fb_pct  same, ignoring 90+ months spent in a forbearance pause
--   cum_default_upb_pct    share of money lent (original balance) that defaulted
--   cum_paid_off_pct       share paid off without ever defaulting: those can no longer default,
--                          so fast payoff (e.g. refinancing when rates fall) keeps curves low
--
-- Method: count the events that happen at each age, then add them up with a
-- running total (SUM ... OVER), instead of re-counting every loan for every age.
--
-- Horizon: each vintage is shown only up to the age every loan in it could have
-- reached by the last data month (June 2026); a December 2019 loan is at most
-- 78 months old. Beyond that the curve would be built from early loans only.
-- Segments: 'All' plus credit-score bands, reused in step 7.

DROP TABLE IF EXISTS mart_vintage_curve;

CREATE TABLE mart_vintage_curve AS
WITH RECURSIVE
loans AS (
    SELECT vintage, original_upb, defaulted, default_age, defaulted_ex_fb, default_age_ex_fb,
           end_status, last_age,
           CASE WHEN fico IS NULL THEN 'FICO missing'
                WHEN fico < 660 THEN 'FICO <660'
                WHEN fico < 720 THEN 'FICO 660-719'
                WHEN fico < 760 THEN 'FICO 720-759'
                ELSE 'FICO 760+' END                       AS fico_band
    FROM int_loan_outcome
),
segmented AS (                       -- every loan counts in 'All' and in its score band
    SELECT 'All' AS segment, * FROM loans
    UNION ALL
    SELECT fico_band, * FROM loans
),
totals AS (
    SELECT vintage, segment, COUNT(*) AS loans, SUM(original_upb) AS upb
    FROM segmented GROUP BY vintage, segment
),
horizon AS (                         -- from December of the vintage year to June 2026
    SELECT DISTINCT vintage, (2026 - vintage) * 12 - 6 AS max_age FROM loans
),
ages(vintage, loan_age) AS (         -- one row per vintage per month of age
    SELECT vintage, 1 FROM horizon
    UNION ALL
    SELECT a.vintage, a.loan_age + 1 FROM ages a
    JOIN horizon h USING (vintage) WHERE a.loan_age < h.max_age
),
events AS (                          -- what happened at each age
    SELECT vintage, segment, default_age AS loan_age,
           1 AS defaults, 0 AS defaults_ex_fb, original_upb AS default_upb, 0 AS paid_off
    FROM segmented WHERE defaulted = 1
    UNION ALL
    SELECT vintage, segment, default_age_ex_fb, 0, 1, 0, 0
    FROM segmented WHERE defaulted_ex_fb = 1
    UNION ALL
    SELECT vintage, segment, last_age, 0, 0, 0, 1
    FROM segmented WHERE end_status = 'Paid off' AND defaulted = 0   -- cured-then-paid loans stay in defaults
),
per_age AS (
    SELECT t.vintage, t.segment, a.loan_age, t.loans, t.upb,
           COALESCE(SUM(e.defaults), 0)       AS defaults,
           COALESCE(SUM(e.defaults_ex_fb), 0) AS defaults_ex_fb,
           COALESCE(SUM(e.default_upb), 0)    AS default_upb,
           COALESCE(SUM(e.paid_off), 0)       AS paid_off
    FROM totals t
    JOIN ages a USING (vintage)
    LEFT JOIN events e
           ON e.vintage = t.vintage AND e.segment = t.segment AND e.loan_age = a.loan_age
    GROUP BY t.vintage, t.segment, a.loan_age
)
SELECT
    vintage, segment, loan_age, loans,
    ROUND(100.0 * SUM(defaults)       OVER w / loans, 3) AS cum_default_pct,
    ROUND(100.0 * SUM(defaults_ex_fb) OVER w / loans, 3) AS cum_default_ex_fb_pct,
    ROUND(100.0 * SUM(default_upb)    OVER w / upb,   3) AS cum_default_upb_pct,
    ROUND(100.0 * SUM(paid_off)       OVER w / loans, 3) AS cum_paid_off_pct
FROM per_age
WINDOW w AS (PARTITION BY vintage, segment ORDER BY loan_age);
