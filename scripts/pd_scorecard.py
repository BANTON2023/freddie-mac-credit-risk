"""Step 7: a PD scorecard built from scratch with numpy.

Run after the marts are built:
    python scripts/pd_scorecard.py

The question: on the day a loan is made, how likely is it to default within
24 months (bad_24m)? The answer is a score: higher score = safer borrower.

The steps, the same ones a bank's credit-risk team follows:
  1. SPLIT    Development = 2007 + 2012 loans, cut 70% train / 30% test at random.
              Out-of-time = 2019 loans, never seen while building: the honest exam.
  2. BIN      Cut each trait into a few groups (bins), e.g. credit score 620-659.
              Missing values get their own bin instead of being thrown away.
              Numeric bins are merged until the bad rate rises or falls steadily.
  3. WoE      Weight of Evidence per bin = ln(share of goods / share of bads).
              Positive = safer than average, negative = riskier.
  4. IV       Information Value per trait = how strongly it separates good from bad.
              Rule of thumb: <0.02 useless, 0.02-0.1 weak, 0.1-0.3 medium, >0.3 strong.
  5. MODEL    Logistic regression on the WoE values (fitted by IRLS, below).
  6. CHECK    AUC / Gini / KS (does it rank risky above safe?), calibration
              (are predicted PDs close to real default rates?), PSI (has the
              population shifted?).
  7. POINTS   Turn the model into a points table: 600 points = odds of 50 good
              to 1 bad, and every 20 points doubles the odds.

Also saves each loan's PD and score to the table model_pd_scores in the local
database (loan-level, so never exported), for step 8.

Writes aggregated results only (safe to publish):
    outputs/pd_iv.csv, outputs/pd_scorecard.csv, outputs/pd_metrics.txt + .csv,
    outputs/pd_scorecard.png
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
SEED = 7

NUMERIC = ["fico", "ltv", "cltv", "dti", "mi_pct", "rate_spread", "original_upb", "n_borrowers"]
CATEGORICAL = ["loan_purpose", "occupancy", "channel", "property_type", "first_time_buyer", "n_units"]
# Traits left OUT of the model on purpose, with the reason. Each one mostly tells the
# model WHICH YEAR a loan is from, not how risky the borrower is, so it would fail on a
# new year (checked with SQL by vintage):
EXCLUDE = {
    "channel": "proxy for year: 'TPO (unspecified)' exists only in 2007; broker/correspondent "
               "loans are almost all 2012/2019 and looked safe, but in 2019 they defaulted more than retail",
    "original_upb": "proxy for year: loans grew bigger over time (avg $183k in 2007, $255k in 2019)",
    "loan_purpose": "unstable: the riskiest purpose differs in every vintage",
}
MIN_BIN_SHARE = 0.05     # each numeric bin holds at least 5% of loans
MIN_IV = 0.02            # traits weaker than this are dropped
MAX_CORR = 0.7           # of two traits this correlated (in WoE), keep the stronger
PDO, BASE_SCORE, BASE_ODDS = 20, 600, 50


# ---------------------------------------------------------------- data
def load():
    con = sqlite3.connect(DB_PATH)
    cur = con.execute(f"SELECT loan_identifier, vintage, bad_24m, {', '.join(NUMERIC + CATEGORICAL)} FROM mart_pd_dataset")
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    data = {c: [r[i] for r in rows] for i, c in enumerate(cols)}
    for c in NUMERIC:
        data[c] = np.array([np.nan if v is None else float(v) for v in data[c]])
    for c in CATEGORICAL:
        data[c] = np.array(["Missing" if v is None else str(v) for v in data[c]], dtype=object)
    data["vintage"] = np.array(data["vintage"])
    data["bad_24m"] = np.array(data["bad_24m"], dtype=float)
    return data


def split(data):
    rng = np.random.default_rng(SEED)
    dev = np.isin(data["vintage"], [2007, 2012])
    train = dev & (rng.random(len(dev)) < 0.7)
    return {"train": train, "test": dev & ~train, "oot_2019": data["vintage"] == 2019}


# ---------------------------------------------------------------- binning
def woe_table(groups, y, labels):
    """Counts, bad rate, WoE and IV for each group label. +0.5 avoids log(0)."""
    goods_total, bads_total = (y == 0).sum(), (y == 1).sum()
    out = []
    for lab in labels:
        m = groups == lab
        n, b = int(m.sum()), float(y[m].sum())
        g = n - b
        dg, db = (g + 0.5) / (goods_total + 0.5), (b + 0.5) / (bads_total + 0.5)
        woe = math.log(dg / db)
        out.append({"bin": lab, "n": n, "bads": int(b), "bad_rate": b / n if n else 0.0,
                    "woe": woe, "iv": (dg - db) * woe})
    return out


def numeric_edges(x, y):
    """Quantile cut points, then merge neighbours until bad rates are monotonic."""
    ok = ~np.isnan(x)
    qs = np.unique(np.nanquantile(x[ok], np.linspace(0, 1, 11)[1:-1]))
    edges = [-np.inf, *qs, np.inf]

    def stats(e):
        idx = np.digitize(x[ok], e[1:-1], right=True)
        return [(np.sum(idx == i), y[ok][idx == i].mean() if np.any(idx == i) else 0) for i in range(len(e) - 1)]

    # 1) merge bins that are too small
    while len(edges) > 2:
        s = stats(edges)
        small = [i for i, (n, _) in enumerate(s) if n < MIN_BIN_SHARE * ok.sum()]
        if not small:
            break
        i = small[0]
        del edges[i + 1 if i < len(s) - 1 else i]
    # 2) merge until the bad rate only goes one way
    while len(edges) > 2:
        rates = [r for _, r in stats(edges)]
        direction = np.sign(rates[-1] - rates[0]) or 1
        breaks = [i for i in range(len(rates) - 1) if np.sign(rates[i + 1] - rates[i]) not in (direction, 0)]
        if not breaks:
            break
        del edges[breaks[0] + 1]
    return edges


def label_numeric(x, edges, name):
    labels = np.empty(len(x), dtype=object)
    labels[np.isnan(x)] = "Missing"
    idx = np.digitize(x, edges[1:-1], right=True)
    names = []
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        fmt = (lambda v: f"{v:,.0f}") if name == "original_upb" else (lambda v: f"{v:g}")
        lab = (f"<= {fmt(hi)}" if lo == -np.inf else f"> {fmt(lo)}" if hi == np.inf
               else f"{fmt(lo)} < x <= {fmt(hi)}")
        names.append(f"{i + 1:02d}. {lab}")
        labels[(~np.isnan(x)) & (idx == i)] = names[-1]
    return labels, names + (["Missing"] if np.isnan(x).any() else [])


def label_categorical(x, train_mask):
    """Rare categories (<2% of training loans) are grouped into 'Other'."""
    vals, counts = np.unique(x[train_mask], return_counts=True)
    keep = set(vals[counts >= 0.02 * train_mask.sum()])
    labels = np.array([v if v in keep else "Other" for v in x], dtype=object)
    return labels, sorted(set(labels[train_mask]))


def fit_bins(data, train):
    """Bin every trait on TRAINING loans only; return labels for all loans + WoE tables."""
    y = data["bad_24m"]
    binned, tables = {}, {}
    for c in NUMERIC:
        edges = numeric_edges(data[c][train], y[train])
        binned[c], names = label_numeric(data[c], edges, c)
    for c in CATEGORICAL:
        binned[c], names = label_categorical(data[c], train)
    for c in NUMERIC + CATEGORICAL:
        names = sorted(set(binned[c][train]))
        tables[c] = woe_table(binned[c][train], y[train], names)
    return binned, tables


def to_woe(binned, tables, features):
    cols = []
    for c in features:
        lookup = {r["bin"]: r["woe"] for r in tables[c]}
        cols.append(np.array([lookup.get(b, 0.0) for b in binned[c]]))  # unseen bin -> neutral 0
    return np.column_stack(cols)


# ---------------------------------------------------------------- model
def logistic_irls(X, y, l2=1e-4, iters=50):
    """Logistic regression by iteratively reweighted least squares (Newton's method).
    Returns [intercept, b1, b2, ...]."""
    X1 = np.column_stack([np.ones(len(X)), X])
    beta = np.zeros(X1.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X1 @ beta))
        w = p * (1 - p)
        H = X1.T @ (X1 * w[:, None]) + l2 * np.eye(len(beta))
        step = np.linalg.solve(H, X1.T @ (y - p) - l2 * beta)
        beta += step
        if np.max(np.abs(step)) < 1e-8:
            break
    return beta


def predict(beta, X):
    return 1 / (1 + np.exp(-(beta[0] + X @ beta[1:])))


# ---------------------------------------------------------------- checks
def auc(y, p):
    """Chance that a random bad loan gets a higher PD than a random good one."""
    order = np.argsort(p)
    ranks = np.empty(len(p))
    ranks[order] = np.arange(1, len(p) + 1)
    # average ranks for ties
    _, inv, cnt = np.unique(p, return_inverse=True, return_counts=True)
    sums = np.bincount(inv, weights=ranks)
    ranks = (sums / cnt)[inv]
    nb, ng = y.sum(), len(y) - y.sum()
    return (ranks[y == 1].sum() - nb * (nb + 1) / 2) / (nb * ng)


def ks(y, p):
    """Largest gap between the cumulative share of bads and of goods, sorted by PD."""
    order = np.argsort(-p)
    cb = np.cumsum(y[order]) / y.sum()
    cg = np.cumsum(1 - y[order]) / (1 - y).sum()
    return float(np.max(np.abs(cb - cg)))


def psi(expected, actual, bins=10):
    """Population Stability Index of score distributions: <0.1 stable, 0.1-0.25 watch, >0.25 shifted."""
    edges = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))
    edges[0], edges[-1] = -np.inf, np.inf
    e = np.histogram(expected, edges)[0] / len(expected) + 1e-6
    a = np.histogram(actual, edges)[0] / len(actual) + 1e-6
    return float(np.sum((a - e) * np.log(a / e)))


def score_from_pd(pd_):
    factor = PDO / math.log(2)
    offset = BASE_SCORE - factor * math.log(BASE_ODDS)
    return offset + factor * np.log((1 - pd_) / pd_)


# ---------------------------------------------------------------- main
def main() -> None:
    OUT.mkdir(exist_ok=True)
    data = load()
    y = data["bad_24m"]
    sets = split(data)
    train = sets["train"]
    binned, tables = fit_bins(data, train)

    # 4) Information Value and feature selection
    iv = {c: sum(r["iv"] for r in tables[c]) for c in tables}
    ranked = sorted(iv, key=iv.get, reverse=True)
    candidates = [c for c in ranked if iv[c] >= MIN_IV and c not in EXCLUDE]
    W = to_woe(binned, tables, candidates)
    corr = np.corrcoef(W[train].T)
    features = []
    for i, c in enumerate(candidates):  # strongest first; skip one too similar to a kept trait
        if all(abs(corr[i, candidates.index(k)]) < MAX_CORR for k in features):
            features.append(c)

    # 5) model on WoE values; drop any trait whose coefficient has the wrong sign
    while True:
        X = to_woe(binned, tables, features)
        beta = logistic_irls(X[train], y[train])
        wrong = [f for f, b in zip(features, beta[1:]) if b > 0]  # WoE up = safer, so b must be <= 0
        if not wrong:
            break
        features.remove(wrong[0])

    # 6) checks on every set
    pd_all = predict(beta, X)
    score_all = score_from_pd(pd_all)
    metrics = {}
    for name, m in sets.items():
        a = auc(y[m], pd_all[m])
        metrics[name] = {"loans": int(m.sum()), "bad_rate": y[m].mean(), "avg_pd": pd_all[m].mean(),
                         "auc": a, "gini": 2 * a - 1, "ks": ks(y[m], pd_all[m]),
                         "psi_vs_train": psi(score_all[train], score_all[m])}

    # calibration: predicted vs actual by score band, per set
    bands = np.quantile(score_all[train], np.linspace(0, 1, 11))
    bands[0], bands[-1] = -np.inf, np.inf
    calib = []
    for name, m in sets.items():
        idx = np.digitize(score_all[m], bands[1:-1])
        for b in range(10):
            sel = idx == b
            if sel.any():
                calib.append({"set": name, "band": b + 1, "loans": int(sel.sum()),
                              "predicted_pd": float(pd_all[m][sel].mean()),
                              "actual_bad_rate": float(y[m][sel].mean())})

    # 7) points table: score = sum of points per trait (intercept spread evenly)
    factor = PDO / math.log(2)
    offset = BASE_SCORE - factor * math.log(BASE_ODDS)
    k = len(features)
    card = []
    for f, b in zip(features, beta[1:]):
        for r in tables[f]:
            pts = -(b * r["woe"] + beta[0] / k) * factor + offset / k
            card.append({"trait": f, "bin": r["bin"], "loans": r["n"], "bad_rate_pct": round(100 * r["bad_rate"], 2),
                         "woe": round(r["woe"], 4), "points": round(pts)})

    save_scores(data, sets, pd_all, score_all)
    write_outputs(iv, features, beta, metrics, calib, card, tables)
    chart(iv, features, calib)


def save_scores(data, sets, pd_all, score_all):
    """Keep each loan's PD and score INSIDE the local database (never in outputs/:
    loan-level results may not be shared under Freddie Mac's terms). Step 8 uses them."""
    sample = np.where(sets["train"], "train", np.where(sets["test"], "test", "oot_2019"))
    con = sqlite3.connect(DB_PATH)
    con.execute("DROP TABLE IF EXISTS model_pd_scores")
    con.execute("CREATE TABLE model_pd_scores (loan_identifier TEXT PRIMARY KEY, vintage INTEGER, "
                "sample TEXT, pd_24m REAL, score REAL)")
    con.executemany("INSERT INTO model_pd_scores VALUES (?, ?, ?, ?, ?)",
                    zip(data["loan_identifier"], data["vintage"].tolist(), sample.tolist(),
                        pd_all.tolist(), score_all.tolist()))
    con.commit()
    con.close()


def write_outputs(iv, features, beta, metrics, calib, card, tables):
    with open(OUT / "pd_iv.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["trait", "information_value", "strength", "in_model", "excluded_because"])
        for c in sorted(iv, key=iv.get, reverse=True):
            s = "useless" if iv[c] < 0.02 else "weak" if iv[c] < 0.1 else "medium" if iv[c] < 0.3 else "strong"
            w.writerow([c, round(iv[c], 4), s, c in features, EXCLUDE.get(c, "")])
    with open(OUT / "pd_scorecard.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(card[0]))
        w.writeheader()
        w.writerows(card)
    with open(OUT / "pd_calibration.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(calib[0]))
        w.writeheader()
        w.writerows(calib)
    with open(OUT / "pd_metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["set", "loans", "bad_rate_pct", "avg_pd_pct", "auc", "gini", "ks", "psi_vs_train"])
        for n, m in metrics.items():
            w.writerow([n, m["loans"], round(100 * m["bad_rate"], 2), round(100 * m["avg_pd"], 2),
                        round(m["auc"], 3), round(m["gini"], 3), round(m["ks"], 3), round(m["psi_vs_train"], 3)])
    lines = ["PD scorecard: default within 24 months (bad_24m)", "",
             "Model (logistic regression on WoE):",
             f"  intercept {beta[0]:+.4f}"]
    lines += [f"  {f:<16} {b:+.4f}   (IV {iv[f]:.3f})" for f, b in zip(features, beta[1:])]
    lines += ["", f"{'set':<10} {'loans':>8} {'bad rate':>9} {'avg PD':>8} {'AUC':>6} {'Gini':>6} {'KS':>6} {'PSI':>6}"]
    for n, m in metrics.items():
        lines.append(f"{n:<10} {m['loans']:>8,} {100 * m['bad_rate']:>8.2f}% {100 * m['avg_pd']:>7.2f}% "
                     f"{m['auc']:>6.3f} {m['gini']:>6.3f} {m['ks']:>6.3f} {m['psi_vs_train']:>6.3f}")
    text = "\n".join(lines)
    (OUT / "pd_metrics.txt").write_text(text + "\n", encoding="utf-8")
    print(text)


def chart(iv, features, calib):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
    COL = {"test": "#257de0", "oot_2019": "#f47230"}
    NAMES = {"test": "Test (2007 + 2012, unseen)", "oot_2019": "Out-of-time (2019)"}
    plt.rcParams.update({"font.family": "Segoe UI", "font.size": 10, "text.color": TEXT,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": MUTED})
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(15, 5.6), gridspec_kw={"width_ratios": [1, 1.3]})

    order = sorted(iv, key=iv.get)
    vals = [iv[c] for c in order]
    a1.barh(order, vals, color=["#257de0" if c in features else "#c9c9c9" for c in order], height=0.6)
    def why(c):
        if c in features or iv[c] < MIN_IV:
            return c
        if c in EXCLUDE:
            return f"{c} (out: {'unstable' if c == 'loan_purpose' else 'year proxy'})"
        return f"{c} (out: overlaps a stronger trait)"
    a1.set_yticks(range(len(order)), [why(c) for c in order])
    for i, v in enumerate(vals):
        a1.text(v, i, f"  {v:.3f}", va="center", fontsize=9, color=TEXT)
    for x, lab in ((0.02, "weak"), (0.1, "medium"), (0.3, "strong")):
        a1.axvline(x, color=GRID, linewidth=1, zorder=0)
        a1.text(x, -0.9, f" {lab}", fontsize=8, color=MUTED, rotation=0)
    a1.set_title("How strongly each trait separates good from bad (Information Value)\nblue = used in the model",
                 loc="left", fontsize=11)
    a1.set_xlabel("Information Value")

    for name in ("test", "oot_2019"):
        rows = [r for r in calib if r["set"] == name]
        x = [r["band"] for r in rows]
        a2.plot(x, [100 * r["actual_bad_rate"] for r in rows], color=COL[name], linewidth=2, marker="o",
                markersize=6, label=f"{NAMES[name]}: actual")
        a2.plot(x, [100 * r["predicted_pd"] for r in rows], color=COL[name], linewidth=1.5, linestyle="--",
                label=f"{NAMES[name]}: predicted")
    a2.set_title("Default within 24 months, by score band (1 = riskiest 10%, 10 = safest)",
                 loc="left", fontsize=11)
    a2.set_xlabel("Score band (deciles of the training scores)")
    a2.set_ylabel("% of loans")
    a2.set_xticks(range(1, 11))
    a2.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(decimals=0))
    a2.legend(frameon=False, fontsize=9)
    for ax in (a1, a2):
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.spines["left"].set_color(GRID)
        ax.spines["bottom"].set_color(GRID)
        ax.tick_params(length=0)
    a2.grid(axis="y", color=GRID)
    a2.set_axisbelow(True)
    fig.suptitle("PD scorecard for Freddie Mac mortgages: what predicts default, and does it hold up?",
                 x=0.01, ha="left", fontsize=13, fontweight="semibold")
    fig.text(0.01, 0.01, "Source: Freddie Mac Single-Family Loan-Level Dataset, sample vintages 2007, 2012, 2019. "
             "Model built on 2007 + 2012; 2019 is an unseen later year.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.94))
    fig.savefig(OUT / "pd_scorecard.png", dpi=150)
    print(f"Wrote {OUT / 'pd_scorecard.png'}")


if __name__ == "__main__":
    main()
