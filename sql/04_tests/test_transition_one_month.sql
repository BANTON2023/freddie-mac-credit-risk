-- Transitions should be one month apart. Freddie Mac's file skips months for a
-- handful of loans (30 of 9.4 million rows); fail if gaps exceed 0.01% of rows.
-- The roll-rate mart only uses one-month moves either way.
SELECT SUM(month_gap <> 1) AS gaps, COUNT(*) AS total FROM int_loan_transition
HAVING SUM(month_gap <> 1) > 0.0001 * COUNT(*);
