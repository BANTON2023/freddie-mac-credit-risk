-- A loan can fall behind by at most one payment per month: Current can't jump to 60 or 90+.
-- (It can jump the other way: one big payment cures it.) A few servicer corrections
-- are tolerated: fail only if more than 0.1% of Current rows skip ahead.
SELECT cut_value, pct FROM mart_roll_rate
WHERE cut_type = 'all' AND from_state = 'Current' AND to_state IN ('60', '90+')
GROUP BY cut_value HAVING SUM(pct) > 0.1;
