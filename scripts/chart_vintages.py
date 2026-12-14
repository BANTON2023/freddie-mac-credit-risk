"""Step 5: draw the vintage curves and export the aggregated curve table.

Run after scripts/run_pipeline.py:
    python scripts/chart_vintages.py

Writes (aggregates only, safe to publish):
    outputs/vintage_curves.png   three panels sharing the same loan-age axis
    outputs/vintage_curve.csv    the numbers behind the chart

Panels are separate charts with their own y-axis (never two scales on one chart):
    1. cumulative default rate, main rule
    2. cumulative default rate, ignoring months spent in a forbearance pause
    3. share paid off without ever defaulting
"""
import csv
import os
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to a file, no window
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
DB_PATH = Path(os.environ.get("FREDDIE_DB", Path.home() / "freddie-data" / "freddie.db"))

# Fixed categorical order: each vintage keeps its colour everywhere.
COLOURS = {2007: "#257de0", 2012: "#f47230", 2019: "#00b894"}
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"

PANELS = [
    ("cum_default_pct", "Defaulted (90+ days late, REO or loss sale)"),
    ("cum_default_ex_fb_pct", "Defaulted, ignoring COVID-style payment pauses"),
    ("cum_paid_off_pct", "Paid off without ever defaulting"),
]


def load(con):
    rows = con.execute(
        "SELECT vintage, segment, loan_age, loans, cum_default_pct, cum_default_ex_fb_pct, "
        "cum_default_upb_pct, cum_paid_off_pct FROM mart_vintage_curve ORDER BY vintage, segment, loan_age"
    ).fetchall()
    cols = ["vintage", "segment", "loan_age", "loans", "cum_default_pct", "cum_default_ex_fb_pct",
            "cum_default_upb_pct", "cum_paid_off_pct"]
    return cols, rows


def main() -> None:
    con = sqlite3.connect(DB_PATH)
    cols, rows = load(con)
    OUT.mkdir(exist_ok=True)
    with open(OUT / "vintage_curve.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)

    series = {}
    for r in rows:
        if r[1] == "All":
            series.setdefault(r[0], []).append(dict(zip(cols, r)))

    plt.rcParams.update({"font.family": "Segoe UI", "font.size": 10, "text.color": TEXT,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED})
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2), sharex=True)
    for ax, (field, title) in zip(axes, PANELS):
        for vintage, pts in series.items():
            x = [p["loan_age"] for p in pts]
            y = [p[field] for p in pts]
            ax.plot(x, y, color=COLOURS[vintage], linewidth=2, label=str(vintage))
            # direct label at the end of each line, in text colour (the line carries identity)
            ax.annotate(f"{vintage}  {y[-1]:.1f}%", (x[-1], y[-1]), xytext=(4, 0),
                        textcoords="offset points", va="center", fontsize=9, color=TEXT)
        ax.set_title(title, loc="left", fontsize=11, color=TEXT, pad=10)
        ax.set_xlabel("Loan age (months since first payment)")
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(decimals=0))
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.tick_params(length=0)
        ax.set_ylim(bottom=0)
        ax.set_xlim(0, 260)  # room for the end labels (2007 runs to month 222)
    axes[0].set_ylabel("% of loans originated")
    axes[0].legend(title="Vintage", frameon=False, loc="upper left")

    fig.suptitle("Freddie Mac 30-year fixed mortgages: how each year's loans performed as they aged",
                 x=0.01, ha="left", fontsize=13, fontweight="semibold")
    fig.text(0.01, 0.005, "Source: Freddie Mac Single-Family Loan-Level Dataset, sample files "
             "(50,000 loans per vintage), performance to June 2026. Each line stops at the age "
             "every loan in that vintage could reach.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 0.97, 0.95))
    fig.savefig(OUT / "vintage_curves.png", dpi=150)
    print(f"Wrote {OUT / 'vintage_curves.png'} and {OUT / 'vintage_curve.csv'}")


if __name__ == "__main__":
    main()
