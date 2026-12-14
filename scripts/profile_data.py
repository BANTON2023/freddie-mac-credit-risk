"""Step 3: a first look at the data before any modelling.

Run after scripts/run_pipeline.py staging:
    python scripts/profile_data.py

Prints, per vintage (origination year):
  * how many loans and loan-months there are, and the months covered,
  * how often key fields are missing,
  * typical borrower traits at origination,
  * how loans ended so far (paid off, still active, credit loss events),
  * the share of loans that were ever 90+ days late (a first default rate).
Results are aggregated only, so they are safe to publish (see README, Data rules).
"""
import os
import sqlite3
from pathlib import Path

DB_PATH = Path(os.environ.get("FREDDIE_DB", Path.home() / "freddie-data" / "freddie.db"))

QUERIES = {
    "Size and coverage": """
        SELECT o.vintage,
               COUNT(DISTINCT o.loan_identifier)            AS loans,
               (SELECT COUNT(*) FROM stg_performance p WHERE p.vintage = o.vintage) AS loan_months,
               (SELECT MIN(period) FROM stg_performance p WHERE p.vintage = o.vintage) AS first_month,
               (SELECT MAX(period) FROM stg_performance p WHERE p.vintage = o.vintage) AS last_month
        FROM stg_origination o GROUP BY o.vintage""",
    "Missing values at origination (% of loans)": """
        SELECT vintage,
               ROUND(100.0 * AVG(fico IS NULL), 2) AS fico_missing,
               ROUND(100.0 * AVG(dti  IS NULL), 2) AS dti_missing,
               ROUND(100.0 * AVG(ltv  IS NULL), 2) AS ltv_missing,
               ROUND(100.0 * AVG(cltv IS NULL), 2) AS cltv_missing
        FROM stg_origination GROUP BY vintage""",
    "Typical borrower at origination": """
        SELECT vintage,
               ROUND(AVG(fico)) AS avg_fico, ROUND(AVG(ltv)) AS avg_ltv, ROUND(AVG(dti)) AS avg_dti,
               ROUND(AVG(interest_rate), 2) AS avg_rate, ROUND(AVG(original_upb)) AS avg_loan,
               ROUND(100.0 * AVG(fico < 660), 1) AS pct_fico_below_660,
               ROUND(100.0 * AVG(dti > 43), 1) AS pct_dti_above_43
        FROM stg_origination GROUP BY vintage""",
    "How loans ended so far (% of loans)": """
        WITH ended AS (
            SELECT o.vintage, o.loan_identifier, p.zero_balance_reason
            FROM stg_origination o
            LEFT JOIN stg_performance p
              ON p.loan_identifier = o.loan_identifier AND p.zero_balance_code IS NOT NULL)
        SELECT vintage, COALESCE(zero_balance_reason, 'Still active') AS outcome,
               COUNT(*) AS loans,
               ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY vintage), 2) AS pct
        FROM ended GROUP BY vintage, outcome ORDER BY vintage, loans DESC""",
    "Ever 90+ days late (a first look at default)": """
        SELECT o.vintage,
               COUNT(*) AS loans,
               SUM(d.ever_90) AS ever_90_plus,
               ROUND(100.0 * SUM(d.ever_90) / COUNT(*), 2) AS pct_ever_90_plus
        FROM stg_origination o
        JOIN (SELECT loan_identifier, MAX(months_delinquent >= 3 OR is_reo = 1) AS ever_90
              FROM stg_performance GROUP BY loan_identifier) d USING (loan_identifier)
        GROUP BY o.vintage""",
}


def fmt(v) -> str:
    """Thousands separators for counts, but not for years like 2007."""
    return f"{v:,}" if isinstance(v, int) and v > 9999 else str(v)


def show(con, title: str, sql: str) -> None:
    cur = con.execute(sql)
    cols = [c[0] for c in cur.description]
    rows = cur.fetchall()
    widths = [max(len(str(c)), *(len(fmt(r[i])) for r in rows))
              for i, c in enumerate(cols)]
    print(f"\n{title}")
    print("  " + "  ".join(c.rjust(w) for c, w in zip(cols, widths)))
    for r in rows:
        print("  " + "  ".join(fmt(v).rjust(w) for v, w in zip(r, widths)))


def main() -> None:
    con = sqlite3.connect(DB_PATH)
    for title, sql in QUERIES.items():
        show(con, title, sql)


if __name__ == "__main__":
    main()
