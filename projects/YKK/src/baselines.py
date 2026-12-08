"""ROLE B (Leo) - the two baselines H1 has to beat.

Both take the training history and the dates to predict, and return one
prediction per date. No weather is used here, on purpose.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def b1_same_weekday_month(train: pd.DataFrame, dates: pd.DatetimeIndex) -> np.ndarray:
    """Mean rentals on the same weekday and the same month in past years.

    Falls back to the same-month mean, then the global mean, when a combination
    never occurred in train.
    """
    # Rename the keys: both come from "date", and a MultiIndex with two levels
    # of the same name cannot be reindexed reliably.
    weekday = train["date"].dt.weekday.rename("weekday")
    month = train["date"].dt.month.rename("month")

    by_weekday_month = train.groupby([weekday, month])["rentals"].mean()
    by_month = train.groupby(month)["rentals"].mean()
    overall = float(train["rentals"].mean())

    key = pd.MultiIndex.from_arrays([dates.weekday, dates.month],
                                    names=["weekday", "month"])
    pred = by_weekday_month.reindex(key).to_numpy(dtype=float)
    month_fallback = by_month.reindex(dates.month).to_numpy(dtype=float)

    pred = np.where(np.isnan(pred), month_fallback, pred)
    pred = np.where(np.isnan(pred), overall, pred)
    return pred


def b2_same_day_last_week(train: pd.DataFrame, dates: pd.DatetimeIndex,
                          max_weeks: int = 8) -> np.ndarray:
    """Rentals 7 days earlier.

    Over a 14-day horizon the second week has no observed lag-7 value, so it
    reuses the last observed week instead: for a target date we take the most
    recent date in train of the form `date - 7k`. Predictions are never fed
    back into the baseline.
    """
    history = dict(zip(train["date"], train["rentals"].astype(float)))
    overall = float(train["rentals"].mean())

    out = np.empty(len(dates), dtype=float)
    for i, day in enumerate(dates):
        value = np.nan
        for weeks_back in range(1, max_weeks + 1):
            value = history.get(day - pd.Timedelta(days=7 * weeks_back), np.nan)
            if not pd.isna(value):
                break
        out[i] = overall if pd.isna(value) else value
    return out
