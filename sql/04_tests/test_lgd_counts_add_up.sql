-- Cured + loss exits + unresolved = all defaults, in every segment.
SELECT cut_type, cut_value FROM mart_lgd WHERE cured + loss_exits + unresolved <> defaults;
