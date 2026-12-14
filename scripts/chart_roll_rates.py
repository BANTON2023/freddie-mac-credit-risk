"""Step 6: draw roll-rate matrices and export the aggregated table.

Run after the roll-rate mart is built:
    python scripts/chart_roll_rates.py

Writes (aggregates only, safe to publish):
    outputs/roll_rates.png   one matrix per economic era, side by side
    outputs/roll_rate.csv    every cut (all, vintage, era, forbearance)

How to read a matrix: pick a row (where loans are this month) and read across
(where they are next month). Each row adds up to 100%. Darker = more loans.
"""
import csv
import os
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, PowerNorm  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
DB_PATH = Path(os.environ.get("FREDDIE_DB", Path.home() / "freddie-data" / "freddie.db"))

FROM = ["Current", "30", "60", "90+", "REO"]
TO = ["Current", "30", "60", "90+", "REO", "Paid off", "Loss exit", "Sold / other exit"]
ERAS = ["Crisis 2008-11", "Normal times", "COVID 2020-21"]
TEXT, MUTED = "#191919", "#666666"
# One hue, light to dark (sequential: magnitude only)
BLUES = LinearSegmentedColormap.from_list("blues", ["#f4f8fd", "#a9c9f0", "#257de0", "#0b3f80"])


def count_label(n: int) -> str:
    """1,542,000 -> '1,542k'; small counts stay exact so a tiny row isn't shown as 0k."""
    return f"{n / 1000:,.0f}k" if n >= 1000 else f"{n:,}"


def main() -> None:
    con = sqlite3.connect(DB_PATH)
    cur = con.execute("SELECT cut_type, cut_value, from_state, to_state, n, from_total, pct "
                      "FROM mart_roll_rate ORDER BY cut_type, cut_value, from_order, to_order")
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    OUT.mkdir(exist_ok=True)
    with open(OUT / "roll_rate.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)

    pct = {(r[1], r[2], r[3]): r[6] for r in rows if r[0] == "era"}
    n_from = {(r[1], r[2]): r[5] for r in rows if r[0] == "era"}

    plt.rcParams.update({"font.family": "Segoe UI", "font.size": 9, "text.color": TEXT,
                         "xtick.color": MUTED, "ytick.color": MUTED})
    fig, axes = plt.subplots(1, 3, figsize=(17, 5.4))
    norm = PowerNorm(gamma=0.35, vmin=0, vmax=100)  # spreads out the small, important percentages
    for ax, era in zip(axes, ERAS):
        grid = [[pct.get((era, f, t), 0.0) for t in TO] for f in FROM]
        ax.imshow(grid, cmap=BLUES, norm=norm, aspect="auto")
        for i, f in enumerate(FROM):
            for j, t in enumerate(TO):
                v = grid[i][j]
                if v >= 0.05:
                    dark = norm(v) > 0.6
                    ax.text(j, i, f"{v:.1f}%" if v < 10 else f"{v:.0f}%", ha="center", va="center",
                            fontsize=8.5, color="#ffffff" if dark else TEXT)
        ax.set_xticks(range(len(TO)), [t.replace(" / ", "/\n").replace(" ", "\n") for t in TO])
        ax.set_yticks(range(len(FROM)),
                      [f"{f}  ({count_label(n_from.get((era, f), 0))})" for f in FROM])
        ax.xaxis.tick_top()
        ax.tick_params(length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        # thin white gaps between cells
        ax.set_xticks([x - 0.5 for x in range(1, len(TO))], minor=True)
        ax.set_yticks([y - 0.5 for y in range(1, len(FROM))], minor=True)
        ax.grid(which="minor", color="#ffffff", linewidth=2)
        ax.tick_params(which="minor", length=0)
        ax.set_title(era, loc="left", fontsize=12, color=TEXT, pad=44)
    axes[0].set_ylabel("This month  (loan-months observed)", color=MUTED)
    fig.suptitle("Roll rates: where loans go next month, by economic era", x=0.01, ha="left",
                 fontsize=13, fontweight="semibold")
    fig.text(0.01, 0.01, "Read across a row: each row sums to 100%. Source: Freddie Mac Single-Family "
             "Loan-Level Dataset, 2007, 2012 and 2019 sample vintages, performance to June 2026.",
             fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(OUT / "roll_rates.png", dpi=150)
    print(f"Wrote {OUT / 'roll_rates.png'} and {OUT / 'roll_rate.csv'}")


if __name__ == "__main__":
    main()
