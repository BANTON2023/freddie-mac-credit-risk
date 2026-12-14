-- stg_origination: one clean row per loan, as it looked on the day it was made.
--
-- Raw values are all text. Here we:
--   1. convert numbers and dates to real types,
--   2. turn Freddie Mac's "not available" codes (9, 99, 999, 9999) into NULL,
--      so an average credit score is never dragged up by a fake 9999,
--   3. give coded letters readable labels.
-- Codes come from Freddie Mac's General User Guide, "Origination Data File".

DROP TABLE IF EXISTS stg_origination;

CREATE TABLE stg_origination AS
SELECT
    loan_identifier,
    vintage,                                                    -- year the loan was made (from the file name)

    -- Borrower
    NULLIF(CAST(classic_fico AS INTEGER), 9999)                 AS fico,           -- credit score 300-850
    CASE first_time_homebuyer_indicator WHEN 'Y' THEN 1 WHEN 'N' THEN 0 END
                                                                AS first_time_buyer,
    NULLIF(CAST(number_of_borrowers AS INTEGER), 99)            AS n_borrowers,
    NULLIF(CAST(original_dti AS INTEGER), 999)                  AS dti,            -- debt payments / income, %

    -- Loan
    CAST(original_upb AS REAL)                                  AS original_upb,   -- amount borrowed, $
    NULLIF(CAST(original_ltv AS INTEGER), 999)                  AS ltv,            -- loan / property value, %
    NULLIF(CAST(original_cltv AS INTEGER), 999)                 AS cltv,           -- including second loans, %
    NULLIF(CAST(mi_pct AS INTEGER), 999)                        AS mi_pct,         -- mortgage insurance cover, %
    CAST(original_interest_rate AS REAL)                        AS interest_rate,
    CAST(original_loan_term AS INTEGER)                         AS term_months,
    CASE loan_purpose WHEN 'P' THEN 'Purchase' WHEN 'C' THEN 'Cash-out refi'
                      WHEN 'N' THEN 'No cash-out refi' WHEN 'R' THEN 'Refi (unspecified)' END
                                                                AS loan_purpose,
    CASE channel WHEN 'R' THEN 'Retail' WHEN 'B' THEN 'Broker'
                 WHEN 'C' THEN 'Correspondent' WHEN 'T' THEN 'TPO (unspecified)' END
                                                                AS channel,

    -- Property
    CASE occupancy_status WHEN 'P' THEN 'Primary' WHEN 'I' THEN 'Investment'
                          WHEN 'S' THEN 'Second home' END       AS occupancy,
    NULLIF(property_type, '99')                                 AS property_type,  -- SF, CO, PU, MH, CP
    NULLIF(CAST(number_of_units AS INTEGER), 99)                AS n_units,
    property_state,
    NULLIF(msa, '')                                             AS msa,

    -- Dates: 'YYYYMM' text -> first day of that month
    date(substr(first_payment_date, 1, 4) || '-' || substr(first_payment_date, 5, 2) || '-01')
                                                                AS first_payment_date,
    date(substr(maturity_date, 1, 4) || '-' || substr(maturity_date, 5, 2) || '-01')
                                                                AS maturity_date,

    seller_name,
    CASE harp_indicator WHEN 'Y' THEN 1 ELSE 0 END              AS is_harp
FROM raw_origination;

CREATE UNIQUE INDEX idx_stg_orig_loan ON stg_origination (loan_identifier);
