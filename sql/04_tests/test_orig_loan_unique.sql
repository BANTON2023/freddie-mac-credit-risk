-- Each loan appears once in the origination file.
SELECT loan_identifier, COUNT(*) AS n FROM stg_origination GROUP BY loan_identifier HAVING n > 1;
