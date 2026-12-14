-- LGD is between 0% and 150%; resolved defaults always have one, unresolved never do.
SELECT loan_identifier, resolution, lgd FROM int_default_resolution
WHERE (resolution <> 'Unresolved' AND (lgd IS NULL OR lgd < 0 OR lgd > 1.5))
   OR (resolution = 'Unresolved' AND lgd IS NOT NULL);
