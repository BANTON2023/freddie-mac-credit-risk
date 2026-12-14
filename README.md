# Freddie Mac Mortgage Credit Risk

Real-data follow-on to the synthetic `credit-risk-analytics` project. It uses Freddie Mac's **Single-Family Loan-Level Dataset**: 30-year fixed-rate mortgages with their origination details and every monthly payment status. The goal is to answer the questions a lender's credit risk team asks:

1. **Cohorts (vintages):** how do loans from 2007 perform compared with 2012 or 2019, month by month?
2. **Roll rates:** what share of loans 30 days late become 60, 90 days late, or recover?
3. **PD model:** which borrower and loan traits predict a 90+ day default within 24 months?
4. **Loss:** when a loan defaults, how much is lost (LGD), and what is the expected loss?

> **Expected Loss = PD × LGD × EAD**

**Results:** five findings in [REPORT.md](REPORT.md); study plan in [LEARNING.md](LEARNING.md); Power BI report [powerbi/FreddieMacCreditRisk.pbix](powerbi/FreddieMacCreditRisk.pbix) (built by `scripts/build_powerbi.py`); interactive dashboard at https://claude.ai/artifact/1NUbyUShmZyMGGrQTfjRiw (private until shared).

## The simple story (start here)

**Banks lend people money to buy houses. Most people pay it back. Some don't, and the bank loses money. This project asks: can we guess who won't pay, and how much the bank will lose?**

1. **Get real records.** Freddie Mac shared 150,000 real home loans from 2007, 2012 and 2019, with every monthly payment: paid, or late.
2. **Sort them into labelled boxes.** The records go into a database in layers: raw → cleaned → one line per loan → answers.
3. **Check for mistakes.** 25 automatic checks make sure nothing is missing, doubled or impossible. All pass.
4. **Decide what "failed to pay" means.** 90 days late, or the house taken back. COVID payment pauses are counted both ways.
5. **Follow each year's loans as they grow up.** 2007 loans went bad about 10 times as often as 2012 loans, because house prices fell and jobs were lost.
6. **Watch people slip and recover.** Once someone is 60 days late, how often do they get worse? How often do they catch up?
7. **Build a guessing machine.** A score from facts known on day one (credit score, debts, deposit size) ranks who is riskier. It works on 2019 loans it never saw.
8. **Count the lost money.** When a loan fails, how much does the bank really lose after selling the house? Then compare the guess with what really happened.
9. **Tell the story.** [REPORT.md](REPORT.md) has the five findings, the dashboard shows them as charts, and [LEARNING.md](LEARNING.md) is a study plan with videos for each step.

**The big lesson:** in normal years the guess was very close (0.09% expected vs 0.07% lost). In the 2007 crisis, real losses were almost 4 times even the "bad times" guess, because more people failed *and* each failure cost more.

## Data rules (read before sharing anything)

Freddie Mac's terms allow free non-commercial research use and publishing results, but **forbid redistributing the dataset or anything that could recreate any part of it**, and forbid any attempt to identify a borrower.

- Raw files, the database and loan-level tables stay on this PC. `.gitignore` keeps them out of git.
- Only aggregated results (rates by vintage, month, segment) may be published.
- Cite the source: *Freddie Mac Single-Family Loan-Level Dataset*.

## Steps

| # | Step | Who | Status |
|---|---|---|---|
| 1 | Register on Freddie Mac Clarity and download sample files | You | ✅ 2007, 2012, 2019 |
| 2 | Load the pipe-delimited files into SQLite (staging layer) | Claude + you | ✅ |
| 3 | Data checks: row counts, missing codes (9999 = not available), duplicates | Claude + you | ✅ 9 tests pass |
| 4 | Loan-month performance table: delinquency, default flag, payoff | Claude + you | ✅ 14 tests pass |
| 5 | Vintage curves: cumulative default rate by origination year and loan age | Claude + you | ✅ 17 tests pass |
| 6 | Roll-rate matrix: month-to-month movement between delinquency buckets | Claude + you | ✅ 21 tests pass |
| 7 | PD scorecard: WoE/IV binning, logistic regression, AUC/Gini/KS | Claude + you | ✅ 22 tests pass |
| 8 | LGD from actual losses, then expected loss by segment | Claude + you | ✅ 25 tests pass (full run 2026-12-14) |
| 9 | Write-up and dashboard from the aggregated outputs | Claude + you | ✅ [REPORT.md](REPORT.md) + dashboard |

## Step 1: get the data

1. Open https://www.freddiemac.com/research/datasets/sf-loanlevel-dataset
2. Register and sign in to **Clarity Data Intelligence** (free). Create the account yourself.
3. In **Data Download**, get the **sample** files: `sample_YYYY.zip`, a random 50,000 loans per year.
   Start with **2007** (crisis vintage), **2012** (post-crisis) and **2019** (recent, includes COVID forbearance).
4. Also download the **File Layout** (`file_layout_*.xlsx`) and **File Headers** (`file_headers_*.zip`) from the same page.
5. Put every downloaded file, still zipped, into `data/raw/`.

Each sample zip holds `sample_orig_YYYY.txt` (one row per loan) and `sample_perf_YYYY.txt` (one row per loan per month). The files are pipe-delimited (`|`) with no header row.

## Layout

```
data/raw/          downloaded zips (never committed)
data/reference/    file layout and headers (never committed)
sql/01_staging/    typed, cleaned copies of the raw files
sql/02_intermediate/ loan-month logic: delinquency buckets, default, payoff
sql/03_marts/      vintages, roll rates, PD, LGD, expected loss
sql/04_tests/      data tests (zero bad rows = pass)
scripts/           loaders and model scripts
outputs/           aggregated results only
docs/              beginner walkthrough
```

## Run it

```powershell
python scripts/load_raw.py          # step 2: zips -> raw tables (~3 min)
python scripts/run_pipeline.py      # build SQL layers + run tests (~3 min)
python scripts/profile_data.py > outputs/step3_profile.txt   # step 3: data profile
python scripts/chart_vintages.py    # step 5: outputs/vintage_curves.png + vintage_curve.csv
python scripts/chart_roll_rates.py  # step 6: outputs/roll_rates.png + roll_rate.csv
python scripts/pd_scorecard.py      # step 7: PD scorecard -> outputs/pd_*.csv, pd_metrics.txt, pd_scorecard.png
python scripts/expected_loss.py     # step 8: EL = PD x LGD x EAD -> outputs/expected_loss.*
python scripts/build_powerbi.py     # step 9: Power BI report -> powerbi/FreddieMacCreditRisk.pbip (open, refresh, save as .pbix)
```

The database (about 2.5 GB) is written to `%USERPROFILE%\freddie-data\freddie.db`, outside OneDrive, so OneDrive doesn't try to sync it. Set `FREDDIE_DB` to put it somewhere else.

## Step 3 findings

- 150,000 loans (50,000 per vintage), 9.5 million loan-months, performance through June 2026.
- **2007 is the crisis vintage:** 16.5% of loans were ever 90+ days late, 5% ended in REO (foreclosure sale). 15% had credit scores below 660.
- **2012:** only 3.4% ever 90+ days late. 35% of loans have no DTI because they are HARP refinances (100% of HARP loans lack DTI), so DTI needs a "HARP" group, not deletion.
- **2019:** 5.6% ever 90+ days late, but 83% of those first hit 90+ during the COVID window (Apr 2020 to Dec 2021), when forbearance counted as missed payments. The default definition must handle this.

## Step 4 findings

Default = first month 90+ days late, REO, or a credit-loss ending (codes 02, 03, 09). A second rule ignores 90+ months spent in forbearance (an agreed payment pause).

| Vintage | Default rate | Ignoring forbearance | Avg age at default |
|---|---|---|---|
| 2007 | 16.5% | 16.4% | 43 months |
| 2012 | 3.4% | 2.5% | 70 months |
| 2019 | 5.6% | **2.8%** | 19 months |

- Half of 2019's "defaults" were COVID payment pauses. The model in step 7 will use the ex-forbearance rule for 2019-era loans.
- Credit score separates risk in every vintage: in 2007, 35% of loans below 660 defaulted vs 5% at 760+.

## Step 5 findings: vintage curves

![Vintage curves](outputs/vintage_curves.png)

Cumulative share of loans defaulted, by loan age (`sql/03_marts/mart_vintage_curve.sql`):

| Loan age | 2007 | 2012 | 2019 | 2019 ignoring pauses |
|---|---|---|---|---|
| 1 year | 1.2% | 0.2% | 2.3% | 0.3% |
| 2 years | 5.0% | 0.6% | 4.6% | 1.2% |
| 3 years | 9.2% | 0.9% | 4.9% | 1.9% |
| 5 years | 13.4% | 1.4% | 5.3% | 2.4% |
| 6.5 years | 14.8% | 1.7% | 5.6% | 2.7% |
| 10 years | 15.8% | 3.2% | | |

- **2007 went bad fast:** most of its defaults came in years 2 to 5 (2009-2012), as house prices fell.
- **2012 is the clean benchmark,** but its curve doubles between years 6.5 and 10. That's COVID in 2020, hitting it late in life.
- **2019's line jumps in year 1-2:** the COVID payment pauses. Ignoring them, 2019 looks like 2012 with a modest COVID bump.
- **Payoff matters as much as default:** half of 2019 loans paid off within 2 years (the 2020-21 refinance boom), so they could never default. Fast payoff keeps loss rates low.
- 3,879 loans defaulted, recovered and later paid off. They stay counted as defaults: a lender would have reserved for them at the time.

## Step 6 findings: roll rates

![Roll rates](outputs/roll_rates.png)

A roll rate is the share of loans in one lateness bucket this month that move to another bucket next month (`sql/03_marts/mart_roll_rate.sql`). Each row adds up to 100%.

| This month → next month | Crisis 2008-11 | Normal times | COVID 2020-21 |
|---|---|---|---|
| Current → 30 days late | 1.4% | 0.6% | 0.6% |
| 30 → 60 (rolls forward) | 23% | 17% | **37%** |
| 60 → 90+ (rolls into default) | 44% | 32% | **63%** |
| 60 → Current (cures) | 8.8% | 13% | 14% |
| 90+ → Current (cures from default) | 3.7% | 5.1% | **9.3%** |
| 90+ → REO or loss exit | 3.0% | 2.9% | 0.1% |

- **The crisis was a flood of new late loans:** 1 in 70 current loans missed a payment each month, more than twice the normal rate, and late loans cured less often.
- **COVID looked worse on paper but wasn't:** late loans rolled forward fast (paused payments are counted as missed), but cured almost twice as often as in normal times, and almost none ended in foreclosure (moratoriums).
- **Payment pauses explain it:** in a pause, 70% of 60-day-late loans rolled to 90+, versus 30% outside one.
- **90+ is sticky in every era:** about 9 in 10 stay 90+ the next month.
- 30 of 9.4 million monthly moves skip months in Freddie Mac's file (2007 loans only), so they're left out.
- Performance note: this PC has a spinning hard drive, so the 9.4-million-row transition table took hours to build. An SSD or the faster DuckDB engine would help for the full dataset.

## Step 7 findings: PD scorecard

![PD scorecard](outputs/pd_scorecard.png)

**Question:** on the day a loan is made, how likely is it to default within 24 months? Built from scratch in [scripts/pd_scorecard.py](scripts/pd_scorecard.py) with numpy only: binning, Weight of Evidence (WoE), Information Value (IV), logistic regression (IRLS), AUC/Gini/KS, calibration, PSI and a points table (600 points = 50:1 odds, +20 points doubles the odds).

- **Data:** `sql/03_marts/mart_pd_dataset.sql`. The target is default within 24 months under the ex-forbearance rule: 5.0% for 2007, 0.6% for 2012, 1.2% for 2019. Only facts known at origination are used.
- **Split:** model built on 2007 + 2012 (70% train, 30% test). 2019 is held back entirely as an **out-of-time** test.

| Set | Loans | Bad rate | AUC | Gini | KS | PSI |
|---|---|---|---|---|---|---|
| Train | 69,972 | 2.71% | 0.852 | 0.70 | 0.56 | 0.00 |
| Test (unseen loans) | 30,028 | 2.95% | 0.853 | 0.71 | 0.56 | 0.00 |
| Out-of-time 2019 | 50,000 | 1.22% | 0.717 | 0.43 | 0.31 | 0.07 |

**What drives default:** credit score (IV 1.34) far ahead of DTI, LTV, rate spread (the loan's rate versus others that month), mortgage insurance and number of borrowers. In points: a credit score of 662 or less scores 62, above 793 scores 153.

**Lessons**
1. **Strong-looking traits can be fake.** Channel had the second-highest IV (0.70), but "TPO (unspecified)" exists only in 2007, so it was really detecting "crisis year". Loan size and loan purpose had the same problem. Removing them cut the test AUC slightly (0.87 → 0.85) but **raised** 2019 AUC (0.69 → 0.72) and lowered population shift (PSI 0.13 → 0.07).
2. **Ranking holds up, the PD level doesn't.** On 2019 the score still sorts loans from risky to safe, but predicts 2.5% average PD against a real 1.2%: the riskiest 10% were predicted at 12%, actual 4%. A model built on crisis years overstates risk in calm years. Banks fix this with **recalibration** to the current economy (step 8, and IFRS 9 / CECL macro adjustments).
3. Missing-value bins with very few loans (31 missing credit scores, 2 missing LTVs) get points from smoothing, not real evidence.

## Step 8 findings: LGD and expected loss

### Loss given default (`sql/02_intermediate/int_default_resolution.sql`, `sql/03_marts/mart_lgd.sql`)

Each defaulted loan ends one of three ways: **cured** (caught up and later paid off, LGD 0), **loss exit** (sold at a loss; LGD = Freddie Mac's reported actual loss ÷ balance at default), or **unresolved** (still running, or ended with no loss figure; left out).

| | Defaults | Cured | LGD (cures = 0) | Severity (loss exits only) |
|---|---|---|---|---|
| All | 12,787 | 46% | 27.9% | 52.2% |
| 2007 | 8,265 | 31% | **37.5%** | 54.4% |
| 2012 | 1,723 | 65% | 11.4% | 32.8% |
| 2019 | 2,799 | 97% | 0.6% | 18.9% |
| LTV ≤60 | 1,376 | 69% | 17.1% | 55.2% |
| LTV >90 | 3,003 | 45% | 19.6% | **35.8%** (mortgage insurance pays part) |

Total realised losses in the three samples: $383 million, 95% of it from 2007 loans.

### Expected loss = PD × LGD × EAD (`scripts/expected_loss.py`)

![Expected loss](outputs/expected_loss.png)

Per loan: PD from the step 7 scorecard, LGD by LTV band, EAD = original balance × 0.984 (balance still owed at default, measured on real defaults). Shown as % of money lent, first 24 months.

| | 2007 | 2012 | 2019 |
|---|---|---|---|
| PD as built / recalibrated / actual | 4.00% / 1.67% / 4.99% | 1.43% / 0.57% / 0.57% | 2.54% / 1.03% / 1.22% |
| EL as built, normal LGD | 0.35% | 0.15% | 0.23% |
| EL recalibrated, normal LGD | 0.15% | 0.06% | **0.09%** |
| EL recalibrated, downturn LGD (stress) | 0.58% | 0.19% | 0.34% |
| **Realised loss** | **2.16%** | 0.11% | **0.07%** |

- **Recalibration** shifts the model so its average PD on 2012 loans equals 2012's real default rate (a log-odds shift of −0.95). It uses 2012 only, nothing from 2019, and doesn't change the ranking.
- **In calm times the recalibrated model is close:** 2019 expected 0.09% vs realised 0.07%. The model as built overstated it 3×.
- **In a crisis everything goes wrong at once:** 2007's realised loss (2.16%) was 4× even the stress case. More borrowers default *and* each default loses more, because house prices fall at the same time. This is why regulators demand downturn LGD and stress tests rather than trusting average-times models.
- **Early defaults lose more:** loans that default in their first 24 months lost more than the all-defaults LGD (2012: 0.11% realised vs 0.06% expected), because they have the least paid down and least equity.
- **2019's LGD is not trustworthy yet:** 97% cured during COVID support, and half its defaults are unresolved. Using it would understate future losses.
