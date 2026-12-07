"""ROLE B (Leo) - the evaluation protocol and the H1 result table.

    python -m src.evaluate       # writes reports/metrics.csv

Rule: the last config.TEST_MONTHS months are the test set and are never
shuffled. Anything tuned is tuned inside the training years, never on the test
set - RidgeCV picks its alpha by cross-validation on train only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import config


def time_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(train, test) cut at the last config.TEST_MONTHS months. No shuffling."""
    df = df.sort_values("date")
    cutoff = df["date"].max() - pd.DateOffset(months=config.TEST_MONTHS)
    train = df[df["date"] <= cutoff].reset_index(drop=True)
    test = df[df["date"] > cutoff].reset_index(drop=True)
    if train.empty or test.empty:
        raise ValueError(f"split at {cutoff.date()} left train={len(train)} "
                         f"test={len(test)}; not enough history")
    return train, test


def mae(y_true, y_pred) -> float:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    return float(np.mean(np.abs(y_true - y_pred)))


def interval_coverage(y_true, lo, hi) -> float:
    """Share of actuals inside the interval. Should be near 0.80."""
    y_true = np.asarray(y_true, dtype=float)
    inside = (y_true >= np.asarray(lo, dtype=float)) & (y_true <= np.asarray(hi, dtype=float))
    return float(np.mean(inside))


def extreme_day_hit_rate(y_true, y_pred, q: float = 0.2) -> dict:
    """The metric that matches the decision, not just average error.

    Of the days we flag as the quietest/busiest q, how many really were?
    """
    raise NotImplementedError("B9")


def errors_by_condition(test: pd.DataFrame, y_pred) -> pd.DataFrame:
    """MAE split by rain / no rain, freezing / hot, holiday / not."""
    raise NotImplementedError("B10")


def h1_table(daily: pd.DataFrame) -> pd.DataFrame:
    """MAE of both baselines and both weather models on the held-out last year.

    Returns the long format role C puts in the report:
    hypothesis, model, metric, value.
    """
    from src import baselines, model

    train, test = time_split(daily)
    test_dates = pd.DatetimeIndex(test["date"])
    y_true = test["rentals"].to_numpy(dtype=float)

    predictions = {
        "b1_same_weekday_month": baselines.b1_same_weekday_month(train, test_dates),
        "b2_same_day_last_week": baselines.b2_same_day_last_week(train, test_dates),
        "ridge": model.predict(model.fit_ridge(train), test),
        "boosting": model.predict(model.fit_boosting(train), test),
    }

    rows = [{"hypothesis": "H1", "model": name, "metric": "mae",
             "value": round(mae(y_true, pred), 1)}
            for name, pred in predictions.items()]
    rows += [
        {"hypothesis": "H1", "model": "-", "metric": "n_train_days", "value": len(train)},
        {"hypothesis": "H1", "model": "-", "metric": "n_test_days", "value": len(test)},
        {"hypothesis": "H1", "model": "-", "metric": "test_starts",
         "value": str(test["date"].min().date())},
    ]
    return pd.DataFrame(rows)


def main() -> None:
    from src import model

    daily = model.load_daily()
    if config.daily_path().parent == config.MOCK:
        print("WARNING: reading SYNTHETIC data - these numbers are not results.")

    table = h1_table(daily)
    config.REPORTS.mkdir(parents=True, exist_ok=True)
    table.to_csv(config.REPORTS / "metrics.csv", index=False)

    # "value" is object dtype because the table also carries a date string.
    scores = table[table["metric"] == "mae"].set_index("model")["value"].astype(float)
    print(scores.to_string())

    best_baseline = min(scores["b1_same_weekday_month"], scores["b2_same_day_last_week"])
    best_model = min(scores["ridge"], scores["boosting"])
    verdict = ("weather BEATS both baselines" if best_model < best_baseline
               else "weather does NOT beat the baselines")
    print(f"\nH1: {verdict} "
          f"(best weather MAE {best_model:.1f} vs best baseline {best_baseline:.1f}, "
          f"{100 * (best_baseline - best_model) / best_baseline:+.1f}%)")
    print(f"-> {config.REPORTS / 'metrics.csv'}")


if __name__ == "__main__":
    main()
