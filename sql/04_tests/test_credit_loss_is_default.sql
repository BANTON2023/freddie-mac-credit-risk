-- Every loan that ended in a credit loss counts as defaulted.
SELECT loan_identifier FROM int_loan_outcome WHERE end_status = 'Credit loss event' AND defaulted = 0;
