"""Step 8: Expected Loss = PD x LGD x EAD, and how close it came to what really happened.

Run after scripts/pd_scorecard.py (which saves each loan's PD in the database):
    python scripts/expected_loss.py

For every loan, on the day it was made:
    PD   chance of default within 24 months, from the step 7 scorecard
    LGD  share of the balance lost if it defaults, from step 8 (mart_lgd), by LTV band
    EAD  balance owed at default = original balance x EAD factor (how much of the
         loan is typically still owed when default happens, measured on real defaults)
    EL   = PD x LGD x EAD, in dollars; summed and shown as % of money lent

Two choices a credit team has to make, both shown side by side:
  PD level   "as built" (trained on 2007 + 2012, a crisis-heavy mix) or
             "recalibrated" to normal times: shift the model so its average PD on
             2012 loans equals 2012's real default rate. The ranking is unchanged.
  LGD        "normal" (2012 losses) or "downturn" (2007 losses, what regulators
             expect banks to plan for).

Compared with the realised 24-month loss: for loans that actually defaulted within
24 months, the real loss where it is known (cures = 0) and the LTV-band LGD for
cases still unresolved.

Writes aggregates only (safe to publish):
    outputs/expected_loss.csv, outputs/expected_loss.txt, outputs/expected_loss.png,
    outputs/lgd.csv (the step 8 LGD table)
"""
import csv
import math
import os
import sqlite3
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
DB_PATH = Path(os.environ.get("FREDDIE_DB", Path.home() / "freddie-data" / "freddie.db"))
LTV_BAND_SQL = """CASE WHEN d.ltv IS NULL THEN 'LTV missing' WHEN d.ltv <= 60 THEN 'LTV <=60'
                       WHEN d.ltv <= 80 THEN 'LTV 61-80' WHEN d.ltv <= 90 THEN 'LTV 81-90' ELSE 'LTV >90' END"""


def load(con):
    rows = con.execute(f"""
        SELECT d.vintage, d.bad_24m, d.original_upb, {LTV_BAND_SQL} AS ltv_band, s.pd_24m,
               r.resolution, r.actual_loss, r.ead
        FROM mart_pd_dataset d
        JOIN model_pd_scores s USING (loan_identifier)
        LEFT JOIN int_default_resolution r USING (loan_identifier)""").fetchall()
    cols = ["vintage", "bad", "upb", "ltv_band", "pd", "resolution", "actual_loss", "ead"]
    return {c: np.array([r[i] for r in rows], dtype=object) for i, c in enumerate(cols)}


def lgd_tables(con):
    """LGD by LTV band for a normal year (2012) and a downturn year (2007)."""
    out = {}
    for name, vintage in (("normal", "2012"), ("downturn", "2007")):
        rows = con.execute("SELECT cut_value, lgd_pct FROM mart_lgd WHERE cut_type = 'vintage_ltv' "
                           "AND cut_value LIKE ?", (vintage + " %",)).fetchall()
        overall = con.execute("SELECT lgd_pct FROM mart_lgd WHERE cut_type = 'vintage' AND cut_value = ?",
                              (vintage,)).fetchone()[0]
        table = {v.split(" ", 1)[1]: (p if p is not None else overall) / 100 for v, p in rows}
        table["_overall"] = overall / 100
        out[name] = table
    return out


def recalibrate(pd_, target_mask, target_rate):
    """Find the shift c in log-odds so the average PD on target loans equals target_rate."""
    logit = np.log(pd_ / (1 - pd_))
    lo, hi = -10.0, 10.0
    for _ in range(100):
        c = (lo + hi) / 2
        mean = np.mean(1 / (1 + np.exp(-(logit[target_mask] + c))))
        lo, hi = (c, hi) if mean < target_rate else (lo, c)
    return 1 / (1 + np.exp(-(logit + c))), c


def main() -> None:
    con = sqlite3.connect(DB_PATH)
    d = load(con)
    lgd = lgd_tables(con)
    vintage = d["vintage"].astype(int)
    bad = d["bad"].astype(float)
    upb = d["upb"].astype(float)
    pd_built = d["pd"].astype(float)

    # EAD factor: balance at default / original balance, on loans that defaulted within 24 months
    m = (bad == 1) & np.array([e is not None for e in d["ead"]])
    ead_factor = float(np.sum(d["ead"][m].astype(float)) / np.sum(upb[m]))
    ead = upb * ead_factor

    # Recalibrate to normal times using 2012 only (known at the time; no peeking at 2019)
    is_2012 = vintage == 2012
    pd_recal, shift = recalibrate(pd_built, is_2012, bad[is_2012].mean())

    def lgd_for(scenario):
        t = lgd[scenario]
        return np.array([t.get(b, t["_overall"]) for b in d["ltv_band"]])

    lgd_normal, lgd_down = lgd_for("normal"), lgd_for("downturn")

    # Realised 24-month loss: real loss where resolved, LTV-band LGD where still unresolved
    lgd_fallback = np.where(vintage == 2007, lgd_down, lgd_normal)
    realised = np.zeros(len(upb))
    for i in np.where(bad == 1)[0]:
        res = d["resolution"][i]
        if res == "Cured":
            realised[i] = 0.0
        elif res == "Loss exit":
            realised[i] = max(float(d["actual_loss"][i]), 0.0)
        else:
            realised[i] = lgd_fallback[i] * ead[i]

    scenarios = {
        "EL as built, normal LGD": pd_built * lgd_normal * ead,
        "EL as built, downturn LGD": pd_built * lgd_down * ead,
        "EL recalibrated, normal LGD": pd_recal * lgd_normal * ead,
        "EL recalibrated, downturn LGD": pd_recal * lgd_down * ead,
    }

    rows = []
    for v in (2007, 2012, 2019):
        mv = vintage == v
        lent = upb[mv].sum()
        row = {"vintage": v, "loans": int(mv.sum()), "lent_musd": round(lent / 1e6, 1),
               "pd_as_built_pct": round(100 * pd_built[mv].mean(), 2),
               "pd_recalibrated_pct": round(100 * pd_recal[mv].mean(), 2),
               "actual_default_24m_pct": round(100 * bad[mv].mean(), 2)}
        for name, el in scenarios.items():
            row[name.replace(" ", "_").replace(",", "").lower() + "_pct"] = round(100 * el[mv].sum() / lent, 3)
        row["realised_24m_loss_pct"] = round(100 * realised[mv].sum() / lent, 3)
        rows.append(row)

    OUT.mkdir(exist_ok=True)
    cur = con.execute("SELECT * FROM mart_lgd ORDER BY cut_type, cut_value")
    with open(OUT / "lgd.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([c[0] for c in cur.description])
        w.writerows(cur.fetchall())
    with open(OUT / "expected_loss.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    lines = ["Expected Loss = PD x LGD x EAD  (24-month horizon, % of money lent)", "",
             f"EAD factor: {ead_factor:.3f} (balance at default / original balance)",
             f"Recalibration shift: {shift:+.3f} in log-odds (sets 2012 average PD = 2012 actual rate)",
             "LGD by LTV band, normal (2012) / downturn (2007): " + ", ".join(
                 f"{b} {100 * lgd['normal'][b]:.0f}%/{100 * lgd['downturn'][b]:.0f}%"
                 for b in ("LTV <=60", "LTV 61-80", "LTV 81-90", "LTV >90")), ""]
    hdr = f"{'':<34}" + "".join(f"{r['vintage']:>10}" for r in rows)
    lines.append(hdr)
    for key, label in [("pd_as_built_pct", "PD as built"), ("pd_recalibrated_pct", "PD recalibrated"),
                       ("actual_default_24m_pct", "Actual 24-month default rate")]:
        lines.append(f"{label:<34}" + "".join(f"{r[key]:>9.2f}%" for r in rows))
    lines.append("")
    for name in scenarios:
        key = name.replace(" ", "_").replace(",", "").lower() + "_pct"
        lines.append(f"{name:<34}" + "".join(f"{r[key]:>9.3f}%" for r in rows))
    lines.append(f"{'Realised 24-month loss':<34}" + "".join(f"{r['realised_24m_loss_pct']:>9.3f}%" for r in rows))
    text = "\n".join(lines)
    (OUT / "expected_loss.txt").write_text(text + "\n", encoding="utf-8")
    print(text)
    chart(rows, list(scenarios))


def chart(rows, names):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
    # categorical slots in fixed order; realised = neutral dark grey
    series = [("el_as_built_normal_lgd_pct", "Expected: model as built, normal LGD", "#257de0"),
              ("el_recalibrated_normal_lgd_pct", "Expected: recalibrated to normal times, normal LGD", "#00b894"),
              ("el_recalibrated_downturn_lgd_pct", "Expected: recalibrated, downturn LGD (stress)", "#f47230"),
              ("realised_24m_loss_pct", "Realised loss", "#4a4a4a")]
    plt.rcParams.update({"font.family": "Segoe UI", "font.size": 10, "text.color": TEXT,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": MUTED})
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2))
    for ax, r in zip(axes, rows):
        vals = [r[k] for k, _, _ in series]
        bars = ax.bar(range(len(series)), vals, color=[c for _, _, c in series], width=0.68,
                      edgecolor="#ffffff", linewidth=2)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.2f}%", ha="center", va="bottom", fontsize=9, color=TEXT)
        ax.set_title(f"{r['vintage']} loans  (actual 24-month default {r['actual_default_24m_pct']:.1f}%)",
                     loc="left", fontsize=11)
        ax.set_xticks([])
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(decimals=2 if max(vals) < 1 else 1))
        ax.grid(axis="y", color=GRID)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.tick_params(length=0)
        ax.set_ylim(0, max(vals) * 1.18)
    axes[0].set_ylabel("Loss in first 24 months, % of money lent")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for _, _, c in series]
    fig.legend(handles, [lab for _, lab, _ in series], loc="lower center", ncol=4, frameon=False, fontsize=9,
               bbox_to_anchor=(0.5, 0.04))
    fig.suptitle("Expected loss (PD x LGD x EAD) vs what was really lost, first 24 months",
                 x=0.01, ha="left", fontsize=13, fontweight="semibold")
    fig.text(0.01, 0.01, "Each panel has its own scale. Source: Freddie Mac Single-Family Loan-Level Dataset, "
             "sample vintages. Unresolved defaults use the LTV-band LGD.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.1, 1, 0.94))
    fig.savefig(OUT / "expected_loss.png", dpi=150)
    print(f"Wrote {OUT / 'expected_loss.png'}")


if __name__ == "__main__":
    main()
