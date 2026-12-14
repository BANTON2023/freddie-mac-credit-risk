# What 150,000 Freddie Mac mortgages teach about credit risk

**Data:** Freddie Mac Single-Family Loan-Level Dataset: 50,000-loan samples of the 2007, 2012 and 2019 vintages, tracked monthly through June 2026 (9.5 million loan-months). Only aggregates are shown, as Freddie Mac's terms require.

**Interactive dashboard:** https://claude.ai/artifact/1NUbyUShmZyMGGrQTfjRiw

## The question

If a lender had built a credit model in normal times, how well would it have predicted losses, and where would it have failed?

## Five findings

**1. The year a loan is made matters more than almost anything about the borrower.**
Within 3 years, 9.2% of 2007 loans had defaulted, against 0.9% of 2012 loans. 2007 borrowers looked worse at origination, but the main reason is that they met falling house prices and a recession. → `outputs/vintage_curves.png`

**2. COVID looked like a crisis in delinquency, but not in losses.**
In 2020–21, 63% of loans 60 days late rolled to 90+ days (44% in the 2008–11 crisis). But 9.3% of 90+ loans returned to current each month, against 3.7% in the crisis, and 97% of 2019 defaults cured. If COVID payment pauses are not counted as defaults, 2019's 3-year default rate falls from 4.9% to 1.9%. → `outputs/roll_rates.png`

**3. A simple scorecard ranks risk well, even on years it never saw.**
A logistic regression on six traits known at origination (credit score, debt-to-income, LTV, rate spread, mortgage insurance, number of borrowers) reached AUC 0.853 on held-out loans and 0.717 on 2019 loans. Three traits were deliberately left out because they stood in for the calendar year rather than for risk: channel, loan size and loan purpose. Dropping them *raised* the 2019 AUC from 0.690 to 0.717 and halved population drift (PSI 0.129 to 0.070). → `outputs/pd_scorecard.png`

**4. Its level was wrong until it was recalibrated to normal times.**
The model learned from a crisis-heavy mix, so it predicted 2.54% for 2019 against a real 1.22%. I shifted it so the average on 2012 loans matched 2012's real rate. That uses nothing from 2019, and it brought 2019 to 1.03%. In expected-loss terms, 2019's estimate went from 0.23% to 0.09% of money lent, against 0.07% actually lost.

**5. In a crisis, everything fails together.**
2007 loans lost 2.16% of their balance in just 24 months, 3.7× the stress estimate (recalibrated PD with 2007's own downturn LGD). More borrowers defaulted *and* each default lost more (LGD 37.5% in 2007 against 11.4% for 2012). Mortgage insurance helped: loans above 90% LTV lost 36% when sold, against 59% for 61–80% LTV. → `outputs/expected_loss.png`

## What I would tell a credit committee

- Trust the model's **ranking**, not its **level**. Recalibrate the level to the current environment and monitor it with PSI.
- Plan capital with **downturn LGD and stress scenarios**, not average-times expected loss. Even the stress case understated 2007 by about 4×.
- Treat **forbearance** separately from default, or a temporary payment pause will look like a credit crisis.
- Watch model inputs that stand in for the calendar year (channel, loan size). They improve the fit on past data and hurt the forecast.

## Limits

- Three vintages, 50,000 loans each, not the full population.
- 2019's loss data is still young: about half its defaults are unresolved.
- LGD uses Freddie Mac's reported actual loss and leaves out the time value of money and workout costs not in that figure.
- The PD horizon is 24 months. Lifetime expected loss (as in CECL/IFRS 9) would need the vintage curves as well.

## How it was built

SQLite in layers (staging → intermediate → marts), with 25 data tests that each return the bad rows (zero rows = pass). Python with numpy only for the scorecard (logistic regression fitted by iteratively reweighted least squares, WoE binning), and matplotlib for the charts. See `README.md` for the steps and how to rerun them.
