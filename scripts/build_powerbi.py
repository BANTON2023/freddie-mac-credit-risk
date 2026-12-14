"""Build the Power BI report (powerbi/FreddieMacCreditRisk.pbip) from code.

The semantic model imports the aggregate CSVs in outputs/ (never loan-level data),
and the report has two pages: Overview, and Model & losses. Generating it from
this script keeps every measure and visual reviewable in Git.

Usage, from the project folder:
    python scripts/build_powerbi.py

Then open powerbi/FreddieMacCreditRisk.pbip in Power BI Desktop. If the project
folder moves, change the OutputsFolder parameter (Transform data > Manage parameters).
"""
import json
import shutil
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NAME = "FreddieMacCreditRisk"
OUT = REPO / "powerbi"
SM = OUT / f"{NAME}.SemanticModel"
RP = OUT / f"{NAME}.Report"
OUTPUTS = str(REPO / "outputs").replace("\\", "/") + "/"
BASE_THEME = "CY26SU07"
THEME_SRC = (REPO.parent / "freight-market-outlook/powerbi/FreightMarketOutlook.Report"
             / f"StaticResources/SharedResources/BaseThemes/{BASE_THEME}.json")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def wjson(path: Path, obj) -> None:
    write(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- semantic model
S, D, I = ("string", "text"), ("double", "number"), ("int64", "Int64.Type")
TABLES = {
    # table: (csv file, [(column, (tmdl type, PQ type), format)], extra M step or None, description)
    "vintage_curve": ("vintage_curve.csv", [
        ("vintage", S, None), ("segment", S, None), ("loan_age", I, "0"), ("loans", I, "#,0"),
        ("cum_default_pct", D, "0.00"), ("cum_default_ex_fb_pct", D, "0.00"),
        ("cum_default_upb_pct", D, "0.00"), ("cum_paid_off_pct", D, "0.00")], None,
        "Share of each vintage's loans that had defaulted by each month of age, by FICO band (percent units)."),
    "roll_rate": ("roll_rate.csv", [
        ("cut_type", S, None), ("cut_value", S, None), ("from_state", S, None), ("to_state", S, None),
        ("n", I, "#,0"), ("from_total", I, "#,0"), ("pct", D, "0.0")], None,
        "Month-to-month moves between delinquency states (percent units)."),
    "pd_iv": ("pd_iv.csv", [
        ("trait", S, None), ("information_value", D, "0.000"), ("strength", S, None), ("in_model", S, None),
        ("excluded_because", S, None)], None,
        "Information value of each borrower trait, and whether it is in the PD model."),
    "pd_calibration": ("pd_calibration.csv", [
        ("set", S, None), ("band", I, "0"), ("loans", I, "#,0"), ("predicted_pd", D, "0.00%"),
        ("actual_bad_rate", D, "0.00%")], None,
        "Predicted PD vs actual 24-month default rate in ten risk bands (1 = riskiest)."),
    "pd_metrics": ("pd_metrics.csv", [
        ("set", S, None), ("loans", I, "#,0"), ("bad_rate_pct", D, "0.00"), ("avg_pd_pct", D, "0.00"),
        ("auc", D, "0.000"), ("gini", D, "0.000"), ("ks", D, "0.000"), ("psi_vs_train", D, "0.000")], None,
        "PD model accuracy on training, test and 2019 out-of-time loans."),
    "lgd": ("lgd.csv", [
        ("cut_type", S, None), ("cut_value", S, None), ("defaults", I, "#,0"), ("cured", I, "#,0"),
        ("loss_exits", I, "#,0"), ("unresolved", I, "#,0"), ("cure_rate_pct", D, "0.0"), ("lgd_pct", D, "0.0"),
        ("severity_pct", D, "0.0"), ("lgd_balance_weighted_pct", D, "0.0"), ("total_loss_musd", D, "#,0.0")],
        'Table.SelectRows(Typed, each [cut_type] <> "vintage_ltv")',
        "Loss given default by vintage, LTV band and mortgage insurance (percent units)."),
    "expected_loss": ("expected_loss.csv", [
        ("vintage", S, None), ("loans", I, "#,0"), ("lent_musd", D, "#,0.0"), ("pd_as_built_pct", D, "0.00"),
        ("pd_recalibrated_pct", D, "0.00"), ("actual_default_24m_pct", D, "0.00"),
        ("el_as_built_normal_lgd_pct", D, "0.000"), ("el_as_built_downturn_lgd_pct", D, "0.000"),
        ("el_recalibrated_normal_lgd_pct", D, "0.000"), ("el_recalibrated_downturn_lgd_pct", D, "0.000"),
        ("realised_24m_loss_pct", D, "0.000")], None,
        "Expected loss (PD x LGD x EAD) vs realised loss, first 24 months, % of money lent."),
}
CALC_COLUMNS = {
    "pd_iv": [("Status", 'IF ( pd_iv[in_model] = "True", "In the model", "Left out" )')],
    "pd_metrics": [("Loans tested", 'SWITCH ( pd_metrics[set], "train", "Training (2007+2012)", '
                    '"test", "Held-out test (2007+2012)", "oot_2019", "2019, out of time", pd_metrics[set] )')],
    "pd_calibration": [("Loans shown", 'SWITCH ( pd_calibration[set], "train", "Training loans", '
                        '"test", "Held-out 2007/2012 loans", "oot_2019", "2019 loans (out of time)", '
                        'pd_calibration[set] )')],
}


def column_tmdl(name, dtype, fmt):
    lines = [f"\tcolumn {name}", f"\t\tdataType: {dtype}"]
    if fmt:
        lines.append(f"\t\tformatString: {fmt}")
    lines += ["\t\tsummarizeBy: none", f"\t\tsourceColumn: {name}", "",
              "\t\tannotation SummarizationSetBy = User", ""]
    return "\n".join(lines)


for table, (csv, cols, extra, desc) in TABLES.items():
    types = ", ".join(f'{{"{c}", type {t[1]}}}' if not t[1].endswith(".Type") else f'{{"{c}", {t[1]}}}'
                      for c, t, _ in cols)
    body = [f"/// {desc}", f"table {table}", ""]
    for c, t, fmt in cols:
        body.append(column_tmdl(c, t[0], fmt))
    for cname, expr in CALC_COLUMNS.get(table, []):
        body.append(f"\tcolumn '{cname}' = {expr}\n\t\tdataType: string\n\t\tsummarizeBy: none\n")
    last = "Filtered" if extra else "Typed"
    filt = f",\n\t\t\t\t    Filtered = {extra}" if extra else ""
    body.append(f"""\tpartition {table} = m
\t\tmode: import
\t\tsource =
\t\t\t\tlet
\t\t\t\t    Source = Csv.Document(File.Contents(OutputsFolder & "{csv}"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
\t\t\t\t    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
\t\t\t\t    Typed = Table.TransformColumnTypes(Headers, {{{types}}}, "en-US"){filt}
\t\t\t\tin
\t\t\t\t    {last}

\tannotation PBI_ResultType = Table
""")
    write(SM / "definition" / "tables" / f"{table}.tmdl", "\n".join(body))

write(SM / "definition/tables/Default rule.tmdl", """/// Chooses whether COVID payment pauses count as defaults in the vintage chart.
table 'Default rule'

\tcolumn Rule
\t\tdataType: string
\t\tsummarizeBy: none
\t\tisNameInferred
\t\tsourceColumn: [Rule]
\t\tsortByColumn: Order

\tcolumn Order
\t\tdataType: int64
\t\tisHidden
\t\tformatString: 0
\t\tsummarizeBy: none
\t\tisNameInferred
\t\tsourceColumn: [Order]

\tpartition 'Default rule' = calculated
\t\tmode: import
\t\tsource =
\t\t\t\tDATATABLE (
\t\t\t\t    "Rule", STRING, "Order", INTEGER,
\t\t\t\t    { { "Counting COVID payment pauses", 1 }, { "Not counting COVID payment pauses", 2 } }
\t\t\t\t)
""")

MEASURES = []


def measure(name, expr, fmt=None, folder=None, desc=None):
    MEASURES.append((name, expr, fmt, folder, desc))


def el(col, vintage):
    return f'CALCULATE ( SUM ( expected_loss[{col}] ), expected_loss[vintage] = "{vintage}" ) / 100'


# Headline cards
measure("2007 Realised Loss", el("realised_24m_loss_pct", "2007"), "0.00%", "Headline",
        "Loss on 2007 loans in their first 24 months, % of money lent.")
measure("2007 Stress Estimate", el("el_recalibrated_downturn_lgd_pct", "2007"), "0.00%", "Headline")
measure("2007 Realised vs Stress", "DIVIDE ( [2007 Realised Loss], [2007 Stress Estimate] )", '0.0"×"', "Headline")
measure("2019 Expected Loss", el("el_recalibrated_normal_lgd_pct", "2019"), "0.00%", "Headline",
        "Recalibrated PD x normal LGD x EAD for 2019 loans.")
measure("2019 Realised Loss", el("realised_24m_loss_pct", "2019"), "0.00%", "Headline")
measure("2019 Expected As Built", el("el_as_built_normal_lgd_pct", "2019"), "0.00%", "Headline")
measure("AUC 2019", 'CALCULATE ( MAX ( pd_metrics[auc] ), pd_metrics[set] = "oot_2019" )', "0.000", "Headline",
        "Out-of-time ranking power: 0.5 = coin flip, 1 = perfect.")
measure("AUC Test", 'CALCULATE ( MAX ( pd_metrics[auc] ), pd_metrics[set] = "test" )', "0.000", "Headline")
measure("LGD All Defaults", 'CALCULATE ( MAX ( lgd[lgd_pct] ), lgd[cut_value] = "All defaults" ) / 100', "0.0%",
        "Headline", "Share of the balance lost per default, counting cures as zero.")
measure("Cure Rate All", 'CALCULATE ( MAX ( lgd[cure_rate_pct] ), lgd[cut_value] = "All defaults" ) / 100', "0%",
        "Headline")
measure("Caption 2007", '"Stress estimate " & FORMAT ( [2007 Stress Estimate], "0.00%" ) & "  ·  real loss " '
        '& FORMAT ( [2007 Realised vs Stress], "0.0" ) & "× higher"', None, "Captions")
measure("Caption 2019", '"Expected " & FORMAT ( [2019 Expected Loss], "0.00%" ) & " (model as built: " '
        '& FORMAT ( [2019 Expected As Built], "0.00%" ) & ")"', None, "Captions")
measure("Caption AUC", '"Held-out 2007/2012 loans: " & FORMAT ( [AUC Test], "0.000" )', None, "Captions")
measure("Caption LGD", 'FORMAT ( [Cure Rate All], "0%" ) & " of defaults cured with no loss"', None, "Captions")

# Charts
measure("Cumulative Default %", """
VAR Seg = SELECTEDVALUE ( vintage_curve[segment], "All" )
VAR Rule = SELECTEDVALUE ( 'Default rule'[Rule], "Counting COVID payment pauses" )
VAR Counting = CALCULATE ( AVERAGE ( vintage_curve[cum_default_pct] ), vintage_curve[segment] = Seg )
VAR NotCounting = CALCULATE ( AVERAGE ( vintage_curve[cum_default_ex_fb_pct] ), vintage_curve[segment] = Seg )
RETURN DIVIDE ( IF ( Rule = "Counting COVID payment pauses", Counting, NotCounting ), 100 )""", "0.0%", "Charts",
        "Share of loans that had defaulted by each month of age, for the chosen credit-score band and rule.")
for col, label in [("el_as_built_normal_lgd_pct", "Model as built"),
                   ("el_recalibrated_normal_lgd_pct", "Recalibrated to normal times"),
                   ("el_recalibrated_downturn_lgd_pct", "Recalibrated + downturn LGD (stress)"),
                   ("realised_24m_loss_pct", "Really lost")]:
    measure(label, f"DIVIDE ( SUM ( expected_loss[{col}] ), 100 )", "0.00%", "Expected loss")
for col, label in [("predicted_pd", "Predicted"), ("actual_bad_rate", "Actual")]:
    measure(label, f"""
VAR S = SELECTEDVALUE ( pd_calibration[Loans shown], "2019 loans (out of time)" )
RETURN CALCULATE ( AVERAGE ( pd_calibration[{col}] ), pd_calibration[Loans shown] = S )""", "0.0%", "Calibration")
measure("Information Value", "SUM ( pd_iv[information_value] )", "0.00", "Charts")
measure("60 → 90+ next month", 'CALCULATE ( MAX ( roll_rate[pct] ), roll_rate[from_state] = "60", '
        'roll_rate[to_state] = "90+" ) / 100', "0.0%", "Roll rates")
measure("90+ → current next month", 'CALCULATE ( MAX ( roll_rate[pct] ), roll_rate[from_state] = "90+", '
        'roll_rate[to_state] = "Current" ) / 100', "0.0%", "Roll rates")
measure("30 → 60 next month", 'CALCULATE ( MAX ( roll_rate[pct] ), roll_rate[from_state] = "30", '
        'roll_rate[to_state] = "60" ) / 100', "0.0%", "Roll rates")


def measure_tmdl(name, expr, fmt, folder, desc):
    out = [f"\t/// {desc}"] if desc else []
    expr = expr.strip("\n")
    if "\n" in expr:
        out.append(f"\tmeasure '{name}' =\n" + "\n".join("\t\t\t" + ln for ln in expr.split("\n")))
    else:
        out.append(f"\tmeasure '{name}' = {expr}")
    if fmt:
        out.append(f"\t\tformatString: {fmt}")
    if folder:
        out.append(f"\t\tdisplayFolder: {folder}")
    return "\n".join(out) + "\n"


write(SM / "definition/tables/_Measures.tmdl",
      "/// Home table for all report measures.\ntable _Measures\n\n"
      + "\n".join(measure_tmdl(*m) for m in MEASURES)
      + """
\tcolumn Value
\t\tdataType: string
\t\tisHidden
\t\tsummarizeBy: none
\t\tisNameInferred
\t\tsourceColumn: [Value]

\tpartition _Measures = calculated
\t\tmode: import
\t\tsource = ROW ( "Value", BLANK () )
""")

write(SM / "definition/expressions.tmdl", f"""/// Folder holding the aggregate CSVs (the project's outputs folder), ending with a slash.
expression OutputsFolder = "{OUTPUTS}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]

\tannotation PBI_ResultType = Text
""")
all_tables = list(TABLES) + ["Default rule", "_Measures"]
write(SM / "definition/model.tmdl", "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
      "\tsourceQueryCulture: en-US\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\n"
      "annotation __PBI_TimeIntelligenceEnabled = 0\n\n"
      f"annotation PBI_QueryOrder = {json.dumps(['OutputsFolder'] + list(TABLES))}\n\n"
      + "".join(f"ref table '{t}'\n" if " " in t else f"ref table {t}\n" for t in all_tables))
write(SM / "definition/relationships.tmdl", "")
write(SM / "definition/database.tmdl", "database\n\tcompatibilityLevel: 1606\n")
wjson(SM / "definition.pbism", {"version": "4.2", "settings": {}})
wjson(SM / ".platform", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
    "metadata": {"type": "SemanticModel", "displayName": NAME},
    "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"fmcr/{NAME}/model"))}})

# ---------------------------------------------------------------- report
VC = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"
INK, INK2, MUTED = "#0B0B0B", "#52514E", "#898781"
BLUE, GREEN, ORANGE, GREY = "#257DE0", "#00B894", "#F47230", "#4A4A4A"


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def color(hex_):
    return {"solid": {"color": lit(f"'{hex_}'")}}


def mref(name, shown=None):
    d = {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}},
         "queryRef": f"_Measures.{name}", "nativeQueryRef": name}
    if shown:
        d["displayName"] = shown
    return d


def cref(table, col, shown=None, active=False):
    d = {"field": {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": col}},
         "queryRef": f"{table}.{col}", "nativeQueryRef": col}
    if shown:
        d["displayName"] = shown
    if active:
        d["active"] = True
    return d


def container(title=None, background=True):
    return {"title": [{"properties": {"show": lit("true" if title else "false"),
                                      **({"text": lit(f"'{title}'"), "fontColor": color(INK2),
                                          "fontSize": lit("10D")} if title else {})}}],
            "background": [{"properties": {"show": lit("true" if background else "false"),
                                           **({"color": color("#FFFFFF")} if background else {})}}],
            "border": [{"properties": {"show": lit("true" if background else "false"),
                                       **({"color": color("#E1E0D9")} if background else {})}}],
            "dropShadow": [{"properties": {"show": lit("false")}}]}


PAGES, CURRENT, Z = {}, [None], [1000]


def page(name):
    CURRENT[0] = name
    PAGES.setdefault(name, [])


def visual(name, x, y, w, h, body, title=None, background=True):
    Z[0] += 1000
    PAGES[CURRENT[0]].append({"$schema": VC, "name": name,
                              "position": {"x": x, "y": y, "z": Z[0], "width": w, "height": h, "tabOrder": Z[0]},
                              "visual": {**body, "visualContainerObjects": container(title, background),
                                         "drillFilterOtherVisuals": True}})


def textbox(name, x, y, w, h, paragraphs):
    paras = []
    for para in paragraphs:
        runs = para if isinstance(para, list) else [para]
        paras.append({"textRuns": [{"value": t, "textStyle": {
            "fontFamily": "Segoe UI", "fontSize": s, "color": c, **({"fontWeight": "bold"} if b else {})}}
            for t, s, c, b in runs]})
    visual(name, x, y, w, h, {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": paras}}]}},
           background=False)


def card(name, x, y, w, h, m, title=None, size="24D", background=True, colour=INK):
    visual(name, x, y, w, h, {"visualType": "card",
                              "query": {"queryState": {"Values": {"projections": [mref(m)]}}},
                              "objects": {"labels": [{"properties": {"fontSize": lit(size), "color": color(colour)}}],
                                          "categoryLabels": [{"properties": {"show": lit("false")}}]}},
           title=title, background=background)


def caption(name, x, y, w, h, m):
    card(name, x, y, w, h, m, size="10D", background=False, colour=INK2)


def slicer(name, x, y, w, h, table, col, title):
    visual(name, x, y, w, h, {"visualType": "slicer",
                              "query": {"queryState": {"Values": {"projections": [cref(table, col, active=True)]}}},
                              "objects": {"data": [{"properties": {"mode": lit("'Dropdown'")}}],
                                          "selection": [{"properties": {"singleSelect": lit("true")}}],
                                          "header": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"),
                                                                     "fontColor": color(INK2)}}]}},
           background=False)


AXES = {"categoryAxis": [{"properties": {"showAxisTitle": lit("true"), "gridlineShow": lit("false"),
                                         "fontSize": lit("9D")}}],
        "valueAxis": [{"properties": {"showAxisTitle": lit("false"), "gridlineColor": color("#E1E0D9"),
                                      "fontSize": lit("9D")}}],
        "legend": [{"properties": {"show": lit("true"), "position": lit("'TopCenter'"), "fontSize": lit("9D")}}]}


def table_visual(name, x, y, w, h, title, projections):
    visual(name, x, y, w, h, {"visualType": "tableEx", "query": {"queryState": {"Values": {"projections": projections}}},
                              "objects": {"grid": [{"properties": {"gridHorizontalColor": color("#E1E0D9"),
                                                                   "rowPadding": lit("4D"), "textSize": lit("10D")}}],
                                          "columnHeaders": [{"properties": {"fontColor": color(INK2),
                                                                            "fontSize": lit("10D")}}],
                                          "total": [{"properties": {"totals": lit("false")}}]}},
           title=title)


# ---------------- Page 1: Overview
page("overview")
textbox("title", 24, 10, 1232, 74, [
    ("Freddie Mac mortgage credit risk", "20pt", INK, True),
    ("150,000 real mortgages from 2007, 2012 and 2019, followed to June 2026. Calm years: the model was close. "
     "2007 crisis: real losses far above even the stress case.",
     "10pt", INK2, False)])
tiles = [("2007 Realised Loss", "2007 loans: lost in first 24 months", "Caption 2007"),
         ("2019 Realised Loss", "2019 loans: really lost, 24 months", "Caption 2019"),
         ("AUC 2019", "Model ranking power on 2019 (AUC)", "Caption AUC"),
         ("LGD All Defaults", "Share of balance lost per default (LGD)", "Caption LGD")]
for i, (m, t, cap) in enumerate(tiles):
    x = 24 + i * 312
    card(f"kpi{i}", x, 92, 296, 92, m, t, size="26D")
    caption(f"kpi{i}cap", x, 184, 296, 36, cap)

slicer("segSlicer", 24, 228, 290, 56, "vintage_curve", "segment", "Credit score band")
slicer("ruleSlicer", 330, 228, 290, 56, "Default rule", "Rule", "Default rule")
visual("vintageChart", 24, 290, 600, 396, {"visualType": "lineChart", "query": {"queryState": {
    "Category": {"projections": [cref("vintage_curve", "loan_age", "Loan age (months)", active=True)]},
    "Series": {"projections": [cref("vintage_curve", "vintage", "Vintage")]},
    "Y": {"projections": [mref("Cumulative Default %")]}}},
    "objects": {**AXES, "lineStyles": [{"properties": {"strokeWidth": lit("2D")}}]}},
       title="How fast each year's loans defaulted (cumulative, by loan age)")

el_measures = [("Model as built", BLUE), ("Recalibrated to normal times", GREEN),
               ("Recalibrated + downturn LGD (stress)", ORANGE), ("Really lost", GREY)]
visual("elChart", 640, 228, 616, 458, {"visualType": "clusteredColumnChart", "query": {"queryState": {
    "Category": {"projections": [cref("expected_loss", "vintage", "Vintage", active=True)]},
    "Y": {"projections": [mref(m) for m, _ in el_measures]}}},
    "objects": {**AXES, "labels": [{"properties": {"show": lit("true"), "fontSize": lit("8D")}}],
                "dataPoint": [{"properties": {"fill": color(c)}, "selector": {"metadata": f"_Measures.{m}"}}
                              for m, c in el_measures]}},
    title="Expected loss vs really lost, first 24 months (% of money lent)")
textbox("foot1", 24, 690, 1232, 26, [(
    "Source: Freddie Mac Single-Family Loan-Level Dataset, 50,000-loan samples per vintage. Aggregates only. "
    "Default = first month 90+ days late, foreclosure, or a loss sale. Expected loss = PD × LGD × EAD.",
    "8pt", MUTED, False)])

# ---------------- Page 2: Model & losses
page("model")
textbox("title2", 24, 10, 1232, 60, [
    ("The default model and the losses", "20pt", INK, True),
    ("Which traits predict default, how well the model's predictions match reality, how loans slip and recover, "
     "and how much is lost when they fail.", "10pt", INK2, False)])
visual("ivChart", 24, 78, 400, 360, {"visualType": "barChart", "query": {
    "queryState": {"Category": {"projections": [cref("pd_iv", "trait", "Trait", active=True)]},
                   "Series": {"projections": [cref("pd_iv", "Status")]},
                   "Y": {"projections": [mref("Information Value")]}},
    "sortDefinition": {"sort": [{"field": {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}},
                                                       "Property": "Information Value"}},
                                 "direction": "Descending"}]}},
    "objects": {**AXES, "labels": [{"properties": {"show": lit("true"), "fontSize": lit("8D")}}]}},
    title="Which borrower traits predict default (information value)")
slicer("setSlicer", 440, 78, 300, 56, "pd_calibration", "Loans shown", "Loans shown")
visual("calibChart", 440, 138, 400, 300, {"visualType": "clusteredColumnChart", "query": {"queryState": {
    "Category": {"projections": [cref("pd_calibration", "band", "Risk band (1 = riskiest 10%)", active=True)]},
    "Y": {"projections": [mref("Predicted"), mref("Actual")]}}},
    "objects": {**AXES, "categoryAxis": [{"properties": {"axisType": lit("'Categorical'"), "showAxisTitle": lit("true"),
                                                          "fontSize": lit("9D")}}],
                "dataPoint": [{"properties": {"fill": color(BLUE)}, "selector": {"metadata": "_Measures.Predicted"}},
                                      {"properties": {"fill": color(GREY)}, "selector": {"metadata": "_Measures.Actual"}}]}},
    title="Predicted vs actual default rate, by risk band")
table_visual("rollTable", 856, 78, 400, 360, "Where loans went next month (roll rates)", [
    cref("roll_rate", "cut_value", "Group"), mref("30 → 60 next month"), mref("60 → 90+ next month"),
    mref("90+ → current next month")])
table_visual("metricsTable", 24, 450, 560, 150, "Model accuracy", [
    cref("pd_metrics", "Loans tested"), cref("pd_metrics", "loans", "Loans"),
    cref("pd_metrics", "bad_rate_pct", "Actual %"), cref("pd_metrics", "avg_pd_pct", "Predicted %"),
    cref("pd_metrics", "auc", "AUC"), cref("pd_metrics", "gini", "Gini"), cref("pd_metrics", "ks", "KS"),
    cref("pd_metrics", "psi_vs_train", "PSI")])
table_visual("lgdTable", 600, 450, 656, 236, "When a loan defaults, how much is lost (LGD counts cures as 0)", [
    cref("lgd", "cut_value", "Segment"), cref("lgd", "defaults", "Defaults"),
    cref("lgd", "cure_rate_pct", "Cured %"), cref("lgd", "lgd_pct", "LGD %"),
    cref("lgd", "severity_pct", "Severity %"), cref("lgd", "unresolved", "Unresolved"),
    cref("lgd", "total_loss_musd", "Lost $M")])
textbox("guide", 24, 606, 560, 110, [
    ("How to read this page", "10pt", INK, True),
    [("AUC: ", "8pt", INK, True), ("chance the model ranks a random defaulter above a random non-defaulter "
                                   "(0.5 = coin flip). ", "8pt", INK2, False),
     ("PSI: ", "8pt", INK, True), ("how much the loan mix drifted from training (<0.1 stable). ", "8pt", INK2, False)],
    [("LGD vs severity: ", "8pt", INK, True), ("LGD counts cured loans as zero loss; severity is the loss on loans "
                                               "sold at a loss only. Over-90% LTV loans lose less because mortgage "
                                               "insurance pays part.", "8pt", INK2, False)]])

PAGE_NAMES = {"overview": "Overview", "model": "Model & losses"}
for name, visuals in PAGES.items():
    pdir = RP / "definition/pages" / name
    wjson(pdir / "page.json", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json",
        "name": name, "displayName": PAGE_NAMES[name], "displayOption": "FitToPage", "height": 720, "width": 1280,
        "objects": {"background": [{"properties": {"color": color("#F9F9F7"), "transparency": lit("0D")}}]}})
    for v in visuals:
        wjson(pdir / "visuals" / v["name"] / "visual.json", v)
wjson(RP / "definition/pages/pages.json", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json",
    "pageOrder": list(PAGES), "activePageName": "overview"})
wjson(RP / "definition/version.json", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json",
    "version": "2.0.0"})
VERSIONS = {"visual": "2.11.0", "report": "3.4.0", "page": "2.3.1"}
wjson(RP / "definition/report.json", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.3.0/schema.json",
    "themeCollection": {
        "baseTheme": {"name": BASE_THEME, "reportVersionAtImport": VERSIONS, "type": "SharedResources"},
        "customTheme": {"name": "FMCR_Theme.json", "reportVersionAtImport": VERSIONS, "type": "RegisteredResources"}},
    "objects": {"outspacePane": [{"properties": {"expanded": lit("false")}}]},
    "resourcePackages": [
        {"name": "SharedResources", "type": "SharedResources",
         "items": [{"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json", "type": "BaseTheme"}]},
        {"name": "RegisteredResources", "type": "RegisteredResources",
         "items": [{"name": "FMCR_Theme.json", "path": "FMCR_Theme.json", "type": "CustomTheme"}]}],
    "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized",
                 "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True,
                 "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
wjson(RP / "StaticResources/RegisteredResources/FMCR_Theme.json", {
    "name": "Freddie Mac Credit Risk",
    "dataColors": [BLUE, ORANGE, GREEN, "#EDA100", "#E87BA4", "#008300", "#6250D6", "#E34948"],
    "background": "#FFFFFF", "foreground": INK, "tableAccent": BLUE,
    "textClasses": {"label": {"fontFace": "Segoe UI", "color": INK2},
                    "title": {"fontFace": "Segoe UI Semibold", "color": INK2}}})
theme_dst = RP / f"StaticResources/SharedResources/BaseThemes/{BASE_THEME}.json"
theme_dst.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(THEME_SRC, theme_dst)
wjson(RP / "definition.pbir", {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
wjson(RP / ".platform", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
    "metadata": {"type": "Report", "displayName": NAME},
    "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"fmcr/{NAME}/report"))}})
wjson(OUT / f"{NAME}.pbip", {"version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                             "settings": {"enableAutoRecovery": True}})
write(OUT / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")
print("wrote", sum(1 for _ in OUT.rglob("*") if _.is_file()), "files;", len(MEASURES), "measures;",
      sum(len(v) for v in PAGES.values()), "visuals on", len(PAGES), "pages")
