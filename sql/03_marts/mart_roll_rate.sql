-- mart_roll_rate: the roll-rate matrix. Of all loans in a state this month,
-- what share is in each state next month?
--
-- Read one row of the matrix at a time. For the "60" row:
--   to 90+      = roll rate       (got worse: the key early-warning number)
--   to Current  = cure rate       (caught up fully)
--   to 30 / 60  = partly caught up, or stayed
-- Collectors watch the 30->60 and 60->90+ rolls every month: a rise there
-- shows up as defaults one or two months later.
--
-- Cuts (cut_type / cut_value), so the same matrix can be compared:
--   all      all loans, all months
--   vintage  2007, 2012, 2019
--   era      Crisis 2008-11, COVID 2020-21, Normal times
--   forbearance  months spent in a payment pause vs not (2014 onwards only)
--
-- Only true one-month moves are used: 30 of 9.4 million rows (all 2007 loans)
-- jump several months because Freddie Mac's file skips months for them.

DROP TABLE IF EXISTS mart_roll_rate;

CREATE TABLE mart_roll_rate AS
WITH moves AS (
    SELECT * FROM int_loan_transition WHERE month_gap = 1
),
cuts AS (
    SELECT 'all' AS cut_type, 'All loans' AS cut_value, from_state, to_state FROM moves
    UNION ALL
    SELECT 'vintage', CAST(vintage AS TEXT), from_state, to_state FROM moves
    UNION ALL
    SELECT 'era', era, from_state, to_state FROM moves
    UNION ALL
    SELECT 'forbearance',
           CASE WHEN in_forbearance = 1 THEN 'In payment pause' ELSE 'Not in pause' END,
           from_state, to_state
    FROM moves WHERE period >= '2014-01-01'
),
counts AS (
    SELECT cut_type, cut_value, from_state, to_state, COUNT(*) AS n
    FROM cuts GROUP BY cut_type, cut_value, from_state, to_state
)
SELECT
    cut_type, cut_value, from_state, to_state, n,
    SUM(n) OVER (PARTITION BY cut_type, cut_value, from_state)                    AS from_total,
    ROUND(100.0 * n / SUM(n) OVER (PARTITION BY cut_type, cut_value, from_state), 3) AS pct,
    -- sort keys so the matrix reads Current -> 30 -> 60 -> 90+ -> REO -> exits
    CASE from_state WHEN 'Current' THEN 1 WHEN '30' THEN 2 WHEN '60' THEN 3
                    WHEN '90+' THEN 4 WHEN 'REO' THEN 5 END                      AS from_order,
    CASE to_state WHEN 'Current' THEN 1 WHEN '30' THEN 2 WHEN '60' THEN 3 WHEN '90+' THEN 4
                  WHEN 'REO' THEN 5 WHEN 'Paid off' THEN 6 WHEN 'Loss exit' THEN 7
                  WHEN 'Sold / other exit' THEN 8 END                            AS to_order
FROM counts;
