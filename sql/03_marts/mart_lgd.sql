-- mart_lgd: loss given default by vintage and by loan-to-value at origination.
--
-- Two numbers, because they answer different questions:
--   lgd_pct       average LGD over all RESOLVED defaults, cures counted as 0.
--                 This is what goes into Expected Loss = PD x LGD x EAD.
--   severity_pct  average LGD over loss exits only: "when it goes to a sale,
--                 how bad is it?"
-- LTV matters because it is the borrower's equity cushion: a loan at 95% of
-- the house value has almost none, so a forced sale rarely covers the debt.
-- Segments: overall, by vintage, by LTV band, and by mortgage insurance.

DROP TABLE IF EXISTS mart_lgd;

CREATE TABLE mart_lgd AS
WITH r AS (
    SELECT *,
           CASE WHEN ltv IS NULL THEN 'LTV missing'
                WHEN ltv <= 60 THEN 'LTV <=60'
                WHEN ltv <= 80 THEN 'LTV 61-80'
                WHEN ltv <= 90 THEN 'LTV 81-90'
                ELSE 'LTV >90' END                                 AS ltv_band,
           CASE WHEN COALESCE(mi_pct, 0) > 0 THEN 'With MI' ELSE 'No MI' END AS mi_band
    FROM int_default_resolution
),
seg AS (
    SELECT 'all' AS cut_type, 'All defaults' AS cut_value, * FROM r
    UNION ALL SELECT 'vintage', CAST(vintage AS TEXT), * FROM r
    UNION ALL SELECT 'ltv', ltv_band, * FROM r
    UNION ALL SELECT 'mi', mi_band, * FROM r
    UNION ALL SELECT 'vintage_ltv', vintage || ' ' || ltv_band, * FROM r
)
SELECT
    cut_type,
    cut_value,
    COUNT(*)                                                      AS defaults,
    SUM(resolution = 'Cured')                                     AS cured,
    SUM(resolution = 'Loss exit')                                 AS loss_exits,
    SUM(resolution = 'Unresolved')                                AS unresolved,
    ROUND(100.0 * SUM(resolution = 'Cured') / NULLIF(SUM(resolution <> 'Unresolved'), 0), 1) AS cure_rate_pct,
    ROUND(100.0 * AVG(lgd), 1)                                    AS lgd_pct,
    ROUND(100.0 * AVG(CASE WHEN resolution = 'Loss exit' THEN lgd END), 1) AS severity_pct,
    ROUND(100.0 * SUM(CASE WHEN resolution <> 'Unresolved' THEN lgd * ead END)
                / NULLIF(SUM(CASE WHEN resolution <> 'Unresolved' THEN ead END), 0), 1) AS lgd_balance_weighted_pct,
    ROUND(SUM(CASE WHEN resolution = 'Loss exit' THEN actual_loss END) / 1e6, 2) AS total_loss_musd
FROM seg
GROUP BY cut_type, cut_value;
