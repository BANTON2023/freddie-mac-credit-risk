# Learning plan: understand this project deeply

This is the "learning phase" for the Freddie Mac project. Finishing a project fast is easy; being able to explain every part of it in an interview is the goal.

**How to use it:** do one module at a time, in order. For each one: watch the videos, open the file named under **Look at it in the project**, then answer the **Check yourself** questions out loud without notes. A module is done when you can answer all of them. Then do the interview practice at the bottom.

About 10–12 hours in total. Every video link below was checked on 2026-12-14 (title and channel confirmed); YouTube videos can disappear, so if one is gone, search its title.

| Module | Topic | Project step | Time |
|---|---|---|---|
| 0 | Mortgages and the 2008 crisis | background | 1 h |
| 1 | The data and the "toy box" (layered SQL, tests) | steps 1–3 | 1.5 h |
| 2 | What "default" means | step 4 | 45 min |
| 3 | Vintage (cohort) curves | step 5 | 1 h |
| 4 | Roll rates | step 6 | 1 h |
| 5 | The PD scorecard | step 7 | 3 h |
| 6 | LGD and EAD | step 8 | 1 h |
| 7 | Expected loss, recalibration and stress | step 8 | 1.5 h |
| 8 | Interview practice | all | 1 h |

---

## Module 0: Mortgages and the 2008 crisis

**Why it matters here:** 2007 loans are one of the three groups in this project. You can't explain why they failed without knowing what happened in 2008.

**Watch**
- [What Is a Subprime Mortgage? (Jay Get It)](https://www.youtube.com/watch?v=2Al3xYd-HHo)
- [The real-life "Big Short" and the 2008 financial crisis (60 Minutes)](https://www.youtube.com/watch?v=JDhL1LjrgTA)
- [Loan-To-Value (LTV) Explained (Homespire, short)](https://www.youtube.com/watch?v=lTgDK1fBG-E)
- [Private Mortgage Insurance (PMI) Explained (Churchill Mortgage)](https://www.youtube.com/watch?v=CK4VoA--OcY)

**Words to own:** mortgage, LTV (loan ÷ house value), mortgage insurance (MI), FICO score, DTI (debt payments ÷ income), Freddie Mac (buys mortgages from banks).

**Check yourself**
1. A $200k loan on a $250k house: what is the LTV? Why does a higher LTV mean more risk?
2. Who does mortgage insurance protect, the borrower or the lender?
3. In one sentence: why did so many 2007 loans go bad?

---

## Module 1: The data and the "toy box"

**What this step decides:** whether every later number can be trusted. Bad data in = confident wrong answers out.

**Look at it in the project**
- `scripts/load_raw.py`: loads the zip files into SQLite.
- `sql/01_staging/` → `02_intermediate/` → `03_marts/`: raw → cleaned → one row per loan → answers.
- `sql/04_tests/`: 25 tests. Each one is a query that finds *bad* rows; zero rows means pass.
- `outputs/step3_profile.txt` (local only): the data profile.

**Watch**
- [SQL Window Functions Explained: Complete Guide 2026 (Tech With Avnish)](https://www.youtube.com/watch?v=0hBKaOJzXTo)
- [SQL Value Window Functions: LEAD, LAG (Data with Baraa)](https://www.youtube.com/watch?v=Jag6Eb2i-bQ): `int_loan_transition.sql` uses `LEAD` to find next month's status.

**Check yourself**
1. Why are there four SQL folders instead of one big query?
2. What does `test_orig_loan_unique` protect you from?
3. 34.8% of 2012 loans have no DTI. Why? (Hint: HARP refinances.) What would go wrong if you filled the blanks with 0?
4. Why can't the database or loan-level files go on GitHub?

---

## Module 2: What "default" means

**What this step decides:** the target. Every rate, curve and model depends on this one definition.

**Look at it in the project:** `sql/02_intermediate/int_loan_month.sql` and `int_loan_outcome.sql`.

Our rule: a loan defaults the **first month** it is 90+ days late, foreclosed (REO), or ends in a short sale / third-party sale / REO sale. A second version **doesn't count** 90+ months spent in a COVID payment pause (forbearance).

**Watch**
- [How Banks Define Good vs Bad Customers: Target Variable Creation (Analytics With Rajat)](https://www.youtube.com/watch?v=3nVRe-BYAbI)
- [CARES Act Mortgage Forbearance Q&A (Rob Berger)](https://www.youtube.com/watch?v=oZYs95BtJ5E)

**Check yourself**
1. Why 90 days, not 30?
2. 2019's default rate is 5.6% counting forbearance and 2.78% without. Which one is "right"? (Trick question: explain why it depends on what you're using it for.)
3. A loan defaults, catches up, then pays off. Did the lender lose money?

---

## Module 3: Vintage (cohort) curves

**What this step decides:** how risky each *year of lending* is, and how fast loans go bad as they age.

**Look at it in the project:** `sql/03_marts/mart_vintage_curve.sql`, `outputs/vintage_curves.png`, dashboard section "How fast each year's loans defaulted".

**Watch**
- [Credit Risk Scorecard Models Masterclass: EDA & Vintage Analysis (Analytics With Rajat)](https://www.youtube.com/watch?v=GpF7WqcWMRI)
- [Vintage Analysis (Cohort Analysis) in Python (Analytics With Rajat)](https://www.youtube.com/watch?v=Lzw0Hty5SNc)
- [CECL WARM, Probability of Default, and Vintage Analysis Simplified (Daniel Havey)](https://www.youtube.com/watch?v=L23nODR9Ops)

**Check yourself**
1. Why does a cumulative curve never go down? (There's a test for it: which one?)
2. At 3 years: 2007 = 9.2%, 2012 = 0.9%. Is that because 2007 borrowers were worse, or because of what happened after? How could you tell the two apart? (Hint: the FICO filter.)
3. Why do the curves stop at different ages?

---

## Module 4: Roll rates

**What this step decides:** once a loan slips, how likely it is to get worse or recover. Collections teams staff and act on these numbers.

**Look at it in the project:** `sql/02_intermediate/int_loan_transition.sql`, `sql/03_marts/mart_roll_rate.sql`, `outputs/roll_rates.png`.

**Watch**
- [Roll Rate Analysis (Data science Community)](https://www.youtube.com/watch?v=v2LT_0h2X5c)

**Check yourself**
1. 60 days late → 90+ next month: crisis 44%, normal 32%, COVID 63%. Why was COVID *worse* here, but losses were tiny?
2. What does "each row adds up to 100%" mean? Which test checks it?
3. Why did we drop the 30 transitions that skip a month?

---

## Module 5: The PD scorecard (biggest module)

**What this step decides:** a probability of default (PD) for each loan on the day it's made, from traits known that day.

**Look at it in the project:** `scripts/pd_scorecard.py`, `outputs/pd_iv.csv`, `pd_scorecard.csv` (the points table), `pd_metrics.csv`, `pd_scorecard.png`.

**Watch, in this order**
1. [Odds and Log(Odds), Clearly Explained (StatQuest)](https://www.youtube.com/watch?v=ARfXDSkQf1Y)
2. [StatQuest: Logistic Regression](https://www.youtube.com/watch?v=yIYKR4sgzI8)
3. [Logistic Regression Details Pt 2: Maximum Likelihood (StatQuest)](https://www.youtube.com/watch?v=BfKanl1aSG0)
4. [Weight of Evidence & Information Value (AnalyticsU)](https://www.youtube.com/watch?v=ntdiqgBFu4U)
5. [WOE and IV in Credit Risk Modeling (MinAI Edu)](https://www.youtube.com/watch?v=XakSGB0oHDs)
6. [ROC and AUC, Clearly Explained (StatQuest)](https://www.youtube.com/watch?v=4jRBRDbJemM)
7. [Credit Risk Modeling: PD Model with Scorecard, IV, VIF & Validation (Computer Tutorials)](https://www.youtube.com/watch?v=-lcO5HL1YZk)
8. [Population Stability Index in Credit Scoring (Prof. Manoel Gadi)](https://www.youtube.com/watch?v=r4W90z2LyyA)
9. [PSI for Scorecards: Monitor Model Drift in Python (Analytics With Rajat)](https://www.youtube.com/watch?v=iWJcITAge-c)

**Words to own:** WoE, IV, logistic regression, log-odds, AUC, Gini (= 2×AUC − 1), KS, calibration, PSI, out-of-time test, points / PDO.

**Check yourself**
1. FICO had IV 1.34, occupancy 0.003. What does that mean in plain words?
2. Channel had high IV but we threw it out. Why? Why did throwing it out make 2019 *better* (AUC 0.690 → 0.717)?
3. AUC 0.853 on test vs 0.717 on 2019. Which number would a bank care about more, and why?
4. On 2019 the model predicted 2.54% but 1.22% happened. Is the model "bad"? (Ranking vs level.)
5. PSI 0.070: is that stable or worrying? (Rule of thumb: <0.1 stable, 0.1–0.25 watch, >0.25 act.)
6. Read one row of `pd_scorecard.csv`: how many points does a FICO of 780 add?

---

## Module 6: LGD and EAD

**What this step decides:** when a loan does default, how much money is actually lost.

**Look at it in the project:** `sql/02_intermediate/int_loan_loss.sql`, `int_default_resolution.sql`, `sql/03_marts/mart_lgd.sql`, `outputs/lgd.csv`.

**Watch**
- [Probability of Default (PD) and Loss Given Default (LGD) Explained (Ryan O'Connell, CFA, FRM)](https://www.youtube.com/watch?v=otZ2C2KjdVM)
- [Calculating LGD (Finuture)](https://www.youtube.com/watch?v=6-QnlH8jids)

**Check yourself**
1. LGD 27.9% vs severity 52.2%: same defaults, different numbers. What's the difference? (Cures.)
2. Why do loans above 90% LTV lose *less* when sold than 61–80% LTV loans?
3. Why is 2019's LGD (0.6%) not trustworthy?
4. EAD factor 0.984: what does it mean, and why is it close to 1 for early defaults?

---

## Module 7: Expected loss, recalibration and stress

**What this step decides:** the dollar estimate a bank reserves and plans capital around.

**Look at it in the project:** `scripts/expected_loss.py`, `outputs/expected_loss.csv` and `.png`, dashboard section "Expected loss vs what was really lost".

**Watch**
- [PD, LGD, EAD and Expected Credit Loss With Practical Calculations (CandiMentor)](https://www.youtube.com/watch?v=wIYDUXBeIwk)
- [Calculating Expected Losses & loan loss provisioning under Basel, Excel (Stachanov)](https://www.youtube.com/watch?v=-kLGj2J-nIM)
- [What is stress testing? (Bank of England)](https://www.youtube.com/watch?v=XtihtTHVXTE)
- [Stress testing in banking under Basel rules, Excel (Stachanov)](https://www.youtube.com/watch?v=qWJjS5V0iTI)
- [Monitoring and Backtesting Credit Risk Models: PD, LGD, EAD (AnalyticsU)](https://www.youtube.com/watch?v=gyV1f-rC1lU)

**Check yourself**
1. Work one loan by hand: PD 2%, LGD 30%, balance $200k. Expected loss?
2. What did "recalibrate to 2012" change, and what did it *not* change?
3. Why didn't we use 2019 data to recalibrate?
4. 2007's real loss was 3.7× the stress case. Name the two things that went wrong at the same time.

---

## Module 8: Interview practice: the five findings in simple words

Say each one out loud in under 30 seconds. Then answer the follow-up. If you get stuck, go back to the linked module.

**1. "When a loan is made matters more than who it's made to."**
*Simple:* "Loans from 2007 went bad ten times as often as loans from 2012 in their first three years. The borrowers weren't ten times worse. 2007 loans ran straight into falling house prices and job losses."
*Follow-up:* "How do you know it's not just worse borrowers?" → Compare the same FICO band across years in the vintage chart. (Module 3)

**2. "COVID looked scary in late payments, but not in losses."**
*Simple:* "During COVID, lots of people stopped paying because of the payment-pause programme, so late-payment numbers jumped. But they caught up much more than in 2008: 97% of 2019 defaults cured. If you count pauses as defaults, you think it's a crisis when it isn't."
*Follow-up:* "So how should a bank treat forbearance?" → Track it separately from default. (Modules 2 and 4)

**3. "A simple model ranks risk well, even on years it never saw."**
*Simple:* "I built a scoring model from six things known the day the loan is made: credit score, debt-to-income, LTV, interest-rate premium, mortgage insurance and number of borrowers. It sorted risky from safe well on 2019 loans it had never seen. I removed three traits that were really just telling the model what year it was, and that made it *better* on new data."
*Follow-up:* "What's AUC?" → The chance that the model scores a random defaulter as riskier than a random non-defaulter. 0.5 is a coin flip; ours is 0.72 on 2019. (Module 5)

**4. "Trust the ranking, recalibrate the level."**
*Simple:* "The model learned mostly from crisis years, so it expected too many defaults in 2019. I adjusted it to match a normal year, 2012, without peeking at 2019. After that, the 2019 loss estimate was 0.09% against 0.07% actually lost. Very close."
*Follow-up:* "Why not just fit to 2019?" → That uses information you wouldn't have had when the loans were made. (Module 7)

**5. "In a crisis, everything breaks at once."**
*Simple:* "For 2007 loans, real losses in the first two years were almost four times our *stress* estimate. More people defaulted *and* each default lost more, because house prices were falling at the same time. That's why regulators make banks plan for bad times, not average times."
*Follow-up:* "What would you do differently?" → Link PD and LGD to house prices and unemployment (macro scenarios), and model the full loan life (CECL), not just 24 months. (Modules 6 and 7)

**Bonus questions interviewers ask**
- [10 Real Interview Questions on Model Development in Credit Risk (Risk Modelling Hub)](https://www.youtube.com/watch?v=45qE1gOlO1A): watch, pause before each answer, and answer it yourself first.

---

## What you'll be ready for next

After this plan you can explain a full PD/LGD/EAD workflow on real data. Natural next projects at this level: macro-linked stress testing (PD and LGD driven by house prices and unemployment), lifetime expected loss (CECL / IFRS 9 staging), or a behavioural scorecard that uses payment history.
