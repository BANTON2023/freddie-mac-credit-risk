-- Rates are between 0 and 100%, and defaults + payoffs can't exceed all loans.
SELECT vintage, segment, loan_age FROM mart_vintage_curve
WHERE cum_default_pct NOT BETWEEN 0 AND 100 OR cum_default_pct + cum_paid_off_pct > 100.001;
