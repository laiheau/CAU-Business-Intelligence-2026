"""SYNTHETIC stand-in data. NOT REAL SEOUL DATA.

Writes data/mock/daily.csv and data/mock/forecast.csv with exactly the columns
in CONTRACTS.md, so roles B and C can build and test before role A has the real
files. The numbers are plausible, not true: no figure from here may appear in
the report or the demo.

    python -m src.mockdata

Once data/processed/daily.csv exists, config.daily_path() picks it up on its own
and the mock file stops being read.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import config

SEED = 0
# Mon..Sun. Commuting keeps weekdays flat, Friday peaks, Sunday is quietest.
WEEKDAY_FACTOR = np.array([1.00, 1.00, 1.01, 1.02, 1.06, 0.95, 0.82])
HOLIDAYS = {"01-01", "03-01", "05-05", "06-06", "08-15", "10-03", "10-09", "12-25"}


def make_daily(start: str = "2022-01-01", end: str = "2026-11-30") -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    d = pd.date_range(start, end, freq="D")
    n = len(d)

    season = np.sin((d.dayofyear.to_numpy() - 100) / 365.0 * 2 * np.pi)
    temp = 12.5 + 13.0 * season + rng.normal(0, 3.0, n)
    precip = np.where(rng.random(n) < 0.25, rng.exponential(6.0, n), 0.0)
    wind = np.abs(rng.normal(2.2, 0.8, n))
    humidity = np.clip(60 + 12 * season + rng.normal(0, 10, n), 20, 100)
    holiday = np.array([1 if f"{m:02d}-{day:02d}" in HOLIDAYS else 0
                        for m, day in zip(d.month, d.day)])

    growth = 1.0 + 0.05 * (d.year.to_numpy() - 2022)
    # The parabola has to be wide enough that winter does not sit on the floor:
    # at /20 with a 0.15 floor, 85% of December was pinned to the same value and
    # every winter day looked identical. /28 puts December near 0.43 of summer,
    # which is roughly the real Ddareungi seasonal ratio, and keeps day-to-day
    # weather variation visible inside a winter fortnight.
    temp_effect = np.clip(1 - ((temp - 22) / 28.0) ** 2, 0.25, 1.0)
    rain_effect = 1.0 / (1.0 + 0.09 * precip)
    base = (60_000 * growth * WEEKDAY_FACTOR[d.dayofweek.to_numpy()]
            * temp_effect * rain_effect * np.where(holiday == 1, 0.9, 1.0))
    rentals = np.clip(base * rng.normal(1.0, 0.09, n), 500, None)

    out = pd.DataFrame({
        "date": d.strftime("%Y-%m-%d"),
        "rentals": rentals.round().astype(int),
        "temp_mean": temp.round(1),
        "temp_max": (temp + rng.uniform(2, 6, n)).round(1),
        "temp_min": (temp - rng.uniform(2, 6, n)).round(1),
        "precip_mm": precip.round(1),
        "wind_mean": wind.round(1),
        "humidity": humidity.round().astype(int),
        "weekday": d.dayofweek.to_numpy(),
        "month": d.month.to_numpy(),
        "is_holiday": holiday,
    })
    return out[config.DAILY_COLUMNS]


def make_forecast(daily: pd.DataFrame) -> pd.DataFrame:
    """A plausible 14-day forecast, in the shape role B will deliver."""
    rng = np.random.default_rng(SEED + 1)
    last = pd.Timestamp(daily["date"].iloc[-1])
    d = pd.date_range(last + pd.Timedelta(days=1), periods=config.HORIZON_DAYS, freq="D")

    typical = daily["rentals"].tail(config.TYPICAL_WINDOW).mean()
    shape = WEEKDAY_FACTOR[d.dayofweek.to_numpy()] * rng.normal(1.0, 0.18, len(d))
    yhat = np.clip(typical * shape, 500, None).round().astype(int)

    index = (100 * yhat / typical).round().astype(int)
    flag = np.where(index < config.MAINTAIN_BELOW, "MAINTAIN",
                    np.where(index > config.REINFORCE_ABOVE, "REINFORCE", "NORMAL"))

    out = pd.DataFrame({
        "date": d.strftime("%Y-%m-%d"),
        "yhat": yhat,
        "lo80": (yhat * 0.82).round().astype(int),
        "hi80": (yhat * 1.18).round().astype(int),
        "index": index,
        "flag": flag,
    })
    return out[config.FORECAST_COLUMNS]


def main() -> None:
    config.MOCK.mkdir(parents=True, exist_ok=True)
    daily = make_daily()
    forecast = make_forecast(daily)
    daily.to_csv(config.MOCK / "daily.csv", index=False)
    forecast.to_csv(config.MOCK / "forecast.csv", index=False)
    print(f"SYNTHETIC DATA - not real. {len(daily)} days "
          f"{daily['date'].iloc[0]}..{daily['date'].iloc[-1]}")
    print(f"  {config.MOCK / 'daily.csv'}")
    print(f"  {config.MOCK / 'forecast.csv'}  ({len(forecast)} days)")


if __name__ == "__main__":
    main()
