# Planning maintenance and rebalancing days

**Forecasting Seoul public-bike demand from weather**

Business Intelligence — Fall 2026 · Chung-Ang University · Prof. Jason J. Jung

Gauthier Fagot · Leo Barbier · Thomas Ly Bingler

<!--
Report skeleton (C5, #26). Every rubric section is a heading.
Lines starting with "> TODO" wait for a result or for real data: each names the
issue that unblocks it. Delete each TODO when it is filled; none may survive
submission. No number from data/mock/ may appear here.
-->

---

## 1. Question

A Seoul public-bike operator plans its crews two weeks ahead. Two kinds of crew
compete for the same days:

- **maintenance** takes bikes out of service, so it belongs on quiet days;
- **rebalancing** moves bikes between empty and full stations, so it is needed
  most on busy days.

A wrong call has a cost on either side. Maintenance on a busy day removes bikes
when riders want them. A missed rebalancing leaves stations empty or full.
Extra crews on a quiet day are paid hours with nothing to do. The planner
therefore needs to know, for each of the next 14 days, whether it will be
quiet, ordinary or busy.

Demand for Ddareungi swings with the season, the weekday and the weather. The
season and the weekday are known in advance, and a planner can already use
them: "a Tuesday in December is usually quiet". What is not known is whether
the weather adds anything to that.

**Research question.** Does a weather model forecast daily Ddareungi rentals
better than the same-weekday, same-month average of past years?

| | Hypothesis | Test | Version |
| --- | --- | --- | --- |
| **H1** | Weather reduces forecast error against both baselines | MAE on the last 12 months | v1 |
| **H2** | Temperature and rain carry the gain | Ablation and permutation importance | v2 |
| **H3** | The effect differs by age group and pass type | One model per rider group | v2, optional |
| **H4** | It holds on districts left out of training | Leave-districts-out test | v2, optional |

H1 is the question. H2 explains it. H3 and H4 are secondary and are reported
only if they were run.

**What the system delivers.** A 14-day calendar of expected rentals with an
80% interval, each day flagged `MAINTAIN`, `NORMAL` or `REINFORCE`. The tool
ranks the days; the planner decides.

## 2. Data

| Source | What we take | Period | Licence |
| --- | --- | --- | --- |
| Seoul Open Data Plaza — Ddareungi daily usage | rentals per day | 2022 – June 2026 | KOGL type 1 |
| Seoul Open Data Plaza — station list | station position, for H4 | current | to confirm |
| Open-Meteo archive | daily weather for Seoul (37.57 N, 126.98 E) | same as rentals | CC BY 4.0, non-commercial |
| Open-Meteo forecast | the next 16 days of weather | rolling | CC BY 4.0, non-commercial |

The weather variables are the daily mean, maximum and minimum temperature,
total precipitation, mean wind speed and mean relative humidity. Calendar
features are the weekday, the month and a Korean public-holiday flag.

The pipeline reduces everything to **one row per calendar day** with no gaps
(`data/processed/daily.csv`, schema in `CONTRACTS.md`). Daily rather than
hourly, because crews are planned by the day; and city-wide rather than per
station, because the decision is how many crews to send, not where.

Nothing is redistributed: `data/` is not in the repository and every reader
re-downloads from source with `python -m src.data` and `python -m src.features`.

> TODO(A5, #5): actual row count, date range, columns dropped, known gaps,
> and how the Korean headers were translated.
>
> TODO(A1, #1): if the Seoul download stayed blocked, say here that we used
> plan B, the UCI Seoul bike-sharing dataset (hourly, 8,760 rows) aggregated
> to days, and what that changes: one year only, so no test year in the
> sense of section 3.
>
> TODO(A9, #9, v2): data-quality findings — duplicate dates, zero-rental
> days, the COVID years.

## 3. Method

### 3.1 Baselines

A weather model is only useful if it beats what a planner can already do
without one. Two baselines, neither of which sees the weather:

- **B1 — same weekday and month, past years.** The mean of rentals on, say,
  every Tuesday in December in the training years. This is seasonality and the
  weekly cycle, and is the baseline H1 names.
- **B2 — the same day last week.** The rentals seven days earlier. Over a
  14-day horizon the second week has no observed value seven days back, so the
  most recent observed day of the form *date − 7k* is reused. Forecasts are
  never fed back into the baseline.

### 3.2 Models

Both models receive the six weather variables, the weekday, the month and the
holiday flag.

- **Regularized linear model.** Ridge regression. Weather variables are
  standardized; weekday and month are one-hot encoded so the model does not
  read them as magnitudes. The penalty is chosen by cross-validation inside
  the training years only (`RidgeCV`, 13 values from 10⁻³ to 10³).
- **Gradient boosting.** scikit-learn's `HistGradientBoostingRegressor`
  (400 iterations, learning rate 0.05, at least 10 days per leaf), with
  weekday and month declared as categorical. It can learn non-linear effects
  such as demand rising with temperature and falling again in the heat.

### 3.3 Evaluation protocol

- **Time split.** The last 12 months are the test set. Everything before is
  training. The data are never shuffled: shuffling would let the model see
  next week when predicting this week.
- **Nothing is tuned on the test year.** Hyper-parameters are fixed or chosen
  inside the training years.
- **Metric for H1: mean absolute error (MAE)** in rentals per day, for B1, B2,
  ridge and boosting on the same test days. MAE is in the unit the planner
  thinks in, and is not dominated by a few extreme days.
- **Decision-matched metrics (v2).** Average error is not the decision. We
  also measure: the share of days flagged as quietest or busiest 20% that
  really were; whether the 80% interval covers 80% of actual days; and the
  rank correlation of days within each 14-day window, since the planner
  orders days rather than reading levels.
- **Where it fails (v2).** MAE split by rain, freezing days, heat and
  holidays.

### 3.4 From prediction to calendar

1. The model with the lower test-year MAE is refitted on all the data.
2. It predicts the next 14 days from the Open-Meteo forecast weather.
3. **80% interval.** On the test year, each actual is divided by its
   prediction; the 10th and 90th percentiles of these ratios scale each new
   prediction into a lower and an upper bound. A ratio rather than a fixed
   number of rentals, because errors grow with demand: a fixed band wide
   enough for a summer day would be absurd on a winter one.
4. **Demand index.** `100 × predicted / typical`, where *typical* is the mean
   daily rentals over the last 365 days. 100 is an ordinary day of the past
   year.
5. **Flags.** Index below 85: `MAINTAIN`. Above 115: `REINFORCE`. Otherwise
   `NORMAL`. The thresholds are a starting point for the planner, not a
   finding of this study.

The calendar is a Streamlit dashboard (`app.py`), described in section 6.

## 4. Results

> TODO(B7, #16): fill from `reports/metrics.csv` produced on **real** data.
> The table below is the H1 answer. Do not copy the mock numbers.

| Model | Uses weather | Test-year MAE (rentals/day) | vs best baseline |
| --- | --- | --- | --- |
| B1 same weekday and month | no | | |
| B2 same day last week | no | | |
| Ridge | yes | | |
| Gradient boosting | yes | | |

Test year: _from_ … _to_ … (_n_ days). Training: _n_ days.

> TODO(C6, #27): Figure 1, `figures/demand_vs_temperature.png` — why weather
> should matter. Figure 2, `figures/mae_comparison.png` — the H1 answer.

**H1.** > TODO(B7): one sentence: supported or not, by how much, against which
baseline.

**H2.** > TODO(B8, #17, v2): ablation — MAE without temperature, without rain,
without both; permutation importance.

**Decision-matched metrics.** > TODO(B9, #18, v2): extreme-day hit rate,
interval coverage, rank correlation per 14-day window.

**Where it fails.** > TODO(B10, #19, v2): MAE by condition.

**Forecast-weather realism.** > TODO(B11, #20, v2): test-year MAE with noise
added to the weather to imitate a 14-day forecast. Reported as the realistic
figure; the H1 table is the upper bound.

**H3, H4.** > TODO(B12, #21, v2, optional): or one line saying they were not
run.

## 5. Limitations

- **The test uses observed weather; the calendar uses forecast weather.** The
  models are trained and tested on the weather that actually happened, but
  the planner gets a forecast, which is less accurate the further ahead it
  looks — and at 14 days, much less. The H1 result is therefore an upper
  bound on what weather adds in use. Section 4 estimates the gap by adding
  noise to the weather (B11).
- **Rentals are not demand.** We observe trips that happened. A rider who
  found an empty station is not counted, so on busy days the true demand is
  higher than the label, and the model learns that ceiling.
- **The baselines are deliberately simple.** Beating them shows that weather
  adds information over the calendar, not that our models are the best
  possible forecaster.
- **The flag thresholds are not optimized.** 85 and 115 were set by
  judgement. We have no data on crew costs, so we cannot choose them by the
  cost of a wrong call.
- **One city, no events.** Festivals, strikes, marathons or a new metro line
  are not in the features; the model will miss them.
- **Structural change.** The network kept growing and COVID changed habits in
  2020–2022. Training on 2022 onwards and testing on the most recent year
  limits this, but a model fitted on the past assumes the past still holds.
- **A city-wide total hides the stations.** A normal day for the city can
  still be a bad day for one district.

> TODO(B7, B10): add any limitation the results reveal, such as a season or a
> condition where the models do worse than B1.

## 6. Implications

**For the planner.** The dashboard replaces "a Tuesday in December is usually
quiet" with a ranked fortnight: which two or three days are the best for
maintenance, which ones need extra rebalancing, and how sure the forecast is
about each. The 80% interval matters as much as the number: a day whose
interval crosses a threshold is a day to keep flexible.

> TODO(B7): state the operational gain in the planner's terms once known —
> for example, how many of the truly quietest days of a fortnight the
> calendar finds, against B1.

**If weather does not beat the baselines.** That is a useful answer too: the
operator can plan from the calendar alone, which is cheaper and needs no
forecast feed.

**The calendar as a recommender.** A weather regression on its own is a
forecast, not a business-intelligence system; what makes this one is that its
output is a recommendation tied to a decision. The **user need** is the
planner's: every two weeks, choose which days receive maintenance crews and
which receive extra rebalancing crews, with limited crews and no way to see
the weather that far ahead. The **system decision** turns data into that
choice: it predicts each day's rentals from the weather forecast and the
calendar, expresses the prediction as an index against a typical day, ranks
the fourteen days, and recommends an action for each — `MAINTAIN`, `NORMAL`
or `REINFORCE` — together with an 80% interval that says how far to trust
it. The **user outcome** is crews on the right days: maintenance done when
few riders are affected, stations rebalanced when they would otherwise run
empty or full, fewer paid hours wasted on quiet days. This framing changes
how the system should be judged. MAE measures the forecast, but the planner
only acts on the ranking, so the measure that matches the recommendation is
whether the days we flag really were among the quietest and busiest of the
fortnight (the extreme-day hit rate and the rank correlation of section 3.3).
And because it recommends rather than decides, the planner keeps the final
say: the system narrows a choice of fourteen days to a few candidates, and
the person accountable for the crews makes the call.

## 7. Ethics

- **Privacy.** We use only daily city-wide counts. No trip, rider, card or
  location trace is read or stored, so no person can be identified.
- **Fairness.** A city-wide plan can serve busy central districts at the
  expense of quieter ones, if crews follow the total. The flags say *when*,
  not *where*; deciding where remains the operator's, and it should check
  that rebalancing does not consistently skip the same areas. H3 and H4
  would be the first evidence on who the model serves less well.
- **Workers.** The calendar affects when crews work. It recommends; it does
  not schedule anyone, and staffing decisions stay with people.
- **Licences.** Seoul data under KOGL type 1, which permits reuse with
  attribution. Open-Meteo under CC BY 4.0 for non-commercial use: this
  project is coursework; a commercial deployment would need Open-Meteo's
  paid licence.

## 8. Governance

- **Human in the loop.** The tool ranks days; the planner decides and can
  override any flag. The dashboard says so on its first line.
- **Honest uncertainty.** Every prediction is shown with its 80% interval,
  and the dashboard lists its sources and limits.
- **No synthetic numbers in front of a decision.** Development used generated
  stand-in data. Whenever the dashboard reads any of it, it shows a red
  SYNTHETIC DATA banner. No figure in this report comes from it.
- **Reproducibility.** Code, the commands to run it and the data contracts are
  in the repository; anyone can re-download the sources and regenerate every
  number and figure in this report.
- **Ownership and refresh.** > TODO(C10, #31, v2): owner, retraining schedule,
  and when to stop trusting the model (for example, if test MAE drifts above
  B1).
- **Use of AI.** Claude Code was used for repository scaffolding, code review
  and drafting. Every generated file was read and tested by its owner before
  it was merged, and every number here comes from code we ran.

## References

- Seoul Open Data Plaza. *Seoul public bike (Ddareungi) usage information*.
  Korea Open Government Licence type 1.
- Open-Meteo. *Historical Weather API* and *Weather Forecast API*. CC BY 4.0.
- Pedregosa, F. et al. (2011). Scikit-learn: Machine learning in Python.
  *Journal of Machine Learning Research*, 12, 2825–2830.

> TODO(A1): if plan B was used, cite the UCI Seoul Bike Sharing Demand
> dataset instead of the Seoul daily usage files.
