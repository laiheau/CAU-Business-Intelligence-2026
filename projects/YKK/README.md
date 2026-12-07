# YKK — Planning maintenance and rebalancing days

Business Intelligence — Fall 2026 · Chung-Ang University · Prof. Jason J. Jung

Gauthier Fagot · Leo Barbier · Thomas Ly Bingler

## Project overview

A Seoul public-bike operator schedules crews two weeks ahead. Maintenance on a
busy day costs available bikes; a missed rebalancing leaves stations empty or
full; extra crews on a quiet day is wasted payroll. The planner needs to know
which of the next 14 days will be quiet and which will be busy.

**Research question.** Does a weather model forecast daily Ddareungi rentals
better than the same-weekday, same-month average of past years?

**Output.** A 14-day calendar of expected demand with an 80% interval, flagging
each day `MAINTAIN`, `NORMAL` or `REINFORCE`. The tool ranks days; the planner
decides.

| | Hypothesis | Version |
| --- | --- | --- |
| **H1** | Weather reduces forecast error against both baselines | v1 |
| **H2** | Temperature and rain carry the gain (ablation) | v2 |
| **H3** | The effect differs by age group and pass type | v2, optional |
| **H4** | It holds on districts left out of training | v2, optional |

Baselines: **B1** same weekday and month in past years, **B2** the same day last
week. Models: a regularized linear model and gradient boosting. Tested on the
last 12 months, never shuffled.

## Roles

| | Owner | Owns | Delivers |
| --- | --- | --- | --- |
| **A** | Gauthier Fagot | `src/data.py`, `src/features.py` | `data/processed/daily.csv` |
| **B** | Leo Barbier | `src/baselines.py`, `src/model.py`, `src/evaluate.py` | `data/processed/forecast.csv`, `reports/metrics.csv` |
| **C** | Thomas Ly Bingler | `app.py`, `src/figures.py`, README, report, video | the demo and the submission |

No two roles edit the same file. The interfaces between them are two CSV files,
frozen in [CONTRACTS.md](CONTRACTS.md). `src/config.py` is shared and changes
only by agreement of all three.

## Why nobody waits

`src/mockdata.py` writes a synthetic but schema-valid `daily.csv` and
`forecast.csv` into `data/mock/`. `config.daily_path()` and
`config.forecast_path()` return the real file if it exists and the mock one
otherwise, so **role B can model and role C can build the dashboard before role
A has downloaded anything**, and both switch to real data with no code change.

The mock numbers are plausible, not true. No figure from `data/mock/` may appear
in the report, the slides or the demo video. The dashboard prints a red
synthetic-data warning whenever it is reading one.

## Environment

Python 3.13. Every command below runs from `projects/YKK/`.

```bash
cd projects/YKK
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run

Steps in order. Each one reads the previous one's file; when that file does not
exist yet, `config.daily_path()` / `config.forecast_path()` fall back to
`data/mock/`, which is why the mock step comes first.

| # | Command | Role | Reads | Writes | Status |
| --- | --- | --- | --- | --- | --- |
| 0 | `.venv/bin/python -m src.mockdata` | — | — | `data/mock/daily.csv`, `data/mock/forecast.csv` | works |
| 1 | `.venv/bin/python -m src.data` | A | Seoul Open Data Plaza | `data/raw/`, `data/processed/daily_raw.csv` | not yet (A1, A2) |
| 2 | `.venv/bin/python -m src.features` | A | `daily_raw.csv`, Open-Meteo | `data/processed/daily.csv` | not yet (A3, A4) |
| 3 | `.venv/bin/python -m src.model` | B | `daily.csv` (or mock) | `data/processed/forecast.csv` | done on branch `v1`, not on `main` yet |
| 4 | `.venv/bin/python -m src.evaluate` | B | `daily.csv` (or mock) | `reports/metrics.csv` | done on branch `v1`, not on `main` yet |
| 5 | `.venv/bin/python -m src.figures` | C | `daily.csv`, `metrics.csv` | `reports/figures/*.png` | works; figure 2 needs step 4 first |
| 6 | `.venv/bin/streamlit run app.py` | C | `forecast.csv` (or mock) | the dashboard, on http://localhost:8501 | works |

Steps 1 and 2 need network access. A step marked "not yet" stops with
`NotImplementedError` and the issue number; the steps after it still run on the
mock data.

**Today, the shortest path to something on screen:**

```bash
.venv/bin/python -m src.mockdata
.venv/bin/streamlit run app.py
```

**Mock data leaks forward. Read this before using any number.** Until step 2
has produced `data/processed/daily.csv`, steps 3 and 4 train on
`data/mock/daily.csv` but still write to `data/processed/` and `reports/`.
Those files look real and are not. The dashboard checks both inputs
(`config.using_mock()`) and shows a red SYNTHETIC DATA banner in either case.
Delete `data/processed/forecast.csv` and `reports/metrics.csv` after every run
on mock data, and rerun steps 3 to 5 once `daily.csv` exists.

## Data and licensing

| Source | What we take | Licence |
| --- | --- | --- |
| Seoul Open Data Plaza — Ddareungi daily usage | rentals by day, 2022–Jun 2026 | KOGL type 1 |
| Seoul Open Data Plaza — station list | station position, for H4 | to confirm |
| Open-Meteo | daily weather since 1940, 16-day forecast | CC BY 4.0, non-commercial |

`data/` is git-ignored and nothing is redistributed here; every reader
re-downloads from source. Aggregated data only — no rider is identifiable. If
the Seoul download stays blocked, plan B is the UCI hourly bike dataset
aggregated to days, and this table says so.

## Feedback reflection

_Role C: one row per improvement the instructor asked for in the 25–27 November
meeting, with its status. 10 of the 100 rubric points._

| Asked | What we did | Status |
| --- | --- | --- |
| | | |

## Contributions

<!-- contributions:begin -->
_Generated by `python scripts/contributions.py --write` on 2026-12-07 from the GitHub issues and the git history of every branch. Commit and line counts are context, not a measure of contribution: the work is the issues closed._

| Member | Role | Owns | Issues closed (v1 / v2) | Commits | Lines + / − |
| --- | --- | --- | --- | --- | --- |
| Gauthier Fagot (@gauthierfagot) | A | data download and cleaning, weather join -> `daily.csv` | 0/5 / 0/4 | 0 | 0 / 0 |
| Leo Barbier (@laiheau) | B | baselines, models, interval, flags, evaluation -> `forecast.csv`, `metrics.csv` | 7/7 / 0/5 | 7 | 1066 / 58 |
| Thomas Ly Bingler (@terra894) | C | dashboard, figures, README, report, video, slides | 0/7 / 0/5 | 0 | 0 / 0 |

Issues closed:

- **Gauthier Fagot**: no issue closed yet.
- **Leo Barbier**: #10 B1 · The two baselines, #11 B2 · Time split and MAE, #12 B3 · Ridge model, #13 B4 · Gradient boosting, #14 B5 · 80% prediction interval, #15 B6 · Flag days and write `forecast.csv` — the handoff to C, #16 B7 · The H1 result table.
- **Thomas Ly Bingler**: no issue closed yet.

Other authors in the history (course staff scaffolding, not team work): junglecture.
<!-- contributions:end -->

## AI use

Claude Code was used for repository scaffolding and code review. Every
generated file was read and tested by its owner before merging.
