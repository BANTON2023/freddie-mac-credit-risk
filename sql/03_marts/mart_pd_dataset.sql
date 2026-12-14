-- mart_pd_dataset: one row per loan, ready for the PD (probability of default) model.
--
-- The question the model answers, on the day a loan is made:
--   "How likely is this borrower to default within the next 24 months?"
-- So it may only use facts known at origination (credit score, LTV, DTI, ...),
-- never anything that happened later. Using later facts is "leakage" and makes
-- a model look brilliant in testing and useless in real life.
--
-- Target (bad_24m): default within 24 months of the first payment, using the
-- step 4 rule that ignores 90+ months spent in a COVID-style payment pause, so
-- 2019 isn't punished for pauses the borrowers were allowed to take.
-- Loans that paid off early without defaulting count as good.
--
-- rate_spread: the loan's rate minus the average rate of loans that started the
-- same month. Lenders charge riskier borrowers more, so a high spread is a
-- hint of risk the other fields may miss.

DROP TABLE IF EXISTS mart_pd_dataset;

CREATE TABLE mart_pd_dataset AS
SELECT
    o.loan_identifier,
    o.vintage,
    CASE WHEN o.defaulted_ex_fb = 1 AND o.default_age_ex_fb <= 24 THEN 1 ELSE 0 END AS bad_24m,
    o.fico, o.ltv, o.cltv, o.dti, o.mi_pct, o.interest_rate,
    ROUND(o.interest_rate - AVG(o.interest_rate) OVER (PARTITION BY o.first_payment_date), 3) AS rate_spread,
    o.original_upb, o.n_borrowers, o.first_time_buyer, o.n_units,
    o.loan_purpose, o.occupancy, o.channel, o.property_type, o.is_harp
FROM int_loan_outcome o;
