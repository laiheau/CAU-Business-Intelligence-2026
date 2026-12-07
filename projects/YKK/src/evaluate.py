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


def main() -> None:
    raise NotImplementedError("B7")


if __name__ == "__main__":
    main()
