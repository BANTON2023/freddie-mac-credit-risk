-- Every state is one we defined (no NULL or surprise labels).
SELECT DISTINCT from_state, to_state FROM mart_roll_rate WHERE from_order IS NULL OR to_order IS NULL;
