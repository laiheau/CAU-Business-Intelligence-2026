"""ROLE A (Gauthier) - join weather and produce the contract file.

Reads data/processed/daily_raw.csv, writes data/processed/daily.csv with exactly
config.DAILY_COLUMNS. The moment this file exists, roles B and C stop reading
the mock data automatically - no edit needed on their side.

    python -m src.features
"""
from __future__ import annotations

import holidays
import pandas as pd
import requests

from src import config

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
# Verified reachable from our machines on 2026-12-06.
DAILY_VARS = ("temperature_2m_mean", "temperature_2m_max", "temperature_2m_min",
              "precipitation_sum", "wind_speed_10m_mean",
              "relative_humidity_2m_mean")
# Open-Meteo names -> CONTRACTS.md names.
RENAME = {
    "time": "date",
    "temperature_2m_mean": "temp_mean",
    "temperature_2m_max": "temp_max",
    "temperature_2m_min": "temp_min",
    "precipitation_sum": "precip_mm",
    "wind_speed_10m_mean": "wind_mean",
    "relative_humidity_2m_mean": "humidity",
}
WEATHER_COLUMNS = ["date", "temp_mean", "temp_max", "temp_min",
                   "precip_mm", "wind_mean", "humidity"]
WEATHER_CACHE = config.RAW / "weather.csv"


def _query(url: str, **params) -> pd.DataFrame:
    """One Open-Meteo daily request for Seoul, returned with contract names."""
    r = requests.get(url, timeout=60, params={
        "latitude": config.SEOUL_LAT,
        "longitude": config.SEOUL_LON,
        "daily": ",".join(DAILY_VARS),
        "timezone": config.TZ,
        "wind_speed_unit": "ms",          # CONTRACTS.md: m/s, not the km/h default
        **params,
    })
    r.raise_for_status()
    df = pd.DataFrame(r.json()["daily"]).rename(columns=RENAME)[WEATHER_COLUMNS]
    df["humidity"] = df["humidity"].round().astype("Int64")
    return df


def fetch_weather_archive(start: str, end: str) -> pd.DataFrame:
    """Open-Meteo archive for Seoul. Cache the response in data/raw/weather.csv.

    Returns date plus the six DAILY_VARS, renamed to the CONTRACTS.md names.
    The cache is reused only if it covers [start, end] with no missing value.
    """
    if WEATHER_CACHE.exists():
        cached = pd.read_csv(WEATHER_CACHE, dtype={"date": str})
        cached["humidity"] = cached["humidity"].astype("Int64")
        if cached["date"].min() <= start and cached["date"].max() >= end:
            window = cached[cached["date"].between(start, end)]
            if not window.isna().any().any():
                return window.reset_index(drop=True)
    df = _query(ARCHIVE_URL, start_date=start, end_date=end)
    missing = df[df.isna().any(axis=1)]
    if not missing.empty:
        raise RuntimeError(f"archive has gaps on {missing['date'].tolist()[:5]}")
    config.RAW.mkdir(parents=True, exist_ok=True)
    df.to_csv(WEATHER_CACHE, index=False)
    return df


def fetch_weather_forecast(days: int = config.HORIZON_DAYS) -> pd.DataFrame:
    """Open-Meteo 16-day forecast for Seoul, same columns as the archive.

    Role B needs this to predict the days that have no rentals yet. Returns
    the next `days` days starting today (Seoul time). Not cached: it changes
    every few hours.
    """
    if not 1 <= days <= 16:
        raise ValueError("Open-Meteo forecasts at most 16 days")
    # Ask for one spare day: the last day of the window is often incomplete.
    df = _query(FORECAST_URL, forecast_days=min(days + 1, 16)).head(days)
    if df.isna().any().any():
        raise RuntimeError("forecast has missing values")
    return df.reset_index(drop=True)


def is_holiday(dates: pd.Series) -> pd.Series:
    """Korean public holidays as 0/1, from the `holidays` package.

    Covers the fixed-date holidays, the lunar ones (Seollal, Chuseok, Buddha's
    birthday), substitute holidays, election days and one-off temporary
    holidays the government declares.
    """
    dates = pd.to_datetime(dates)
    kr = holidays.KR(years=range(dates.dt.year.min(), dates.dt.year.max() + 1))
    return dates.dt.date.map(lambda d: int(d in kr)).astype(int)


def build(rentals: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """Inner join on date, add weekday/month/is_holiday, return DAILY_COLUMNS."""
    df = rentals.merge(weather, on="date", how="inner", validate="one_to_one")
    lost = len(rentals) - len(df)
    assert lost == 0, f"{lost} rental days have no weather"
    dates = pd.to_datetime(df["date"])
    df["weekday"] = dates.dt.weekday
    df["month"] = dates.dt.month
    df["is_holiday"] = is_holiday(df["date"])
    return df.sort_values("date", ignore_index=True)[config.DAILY_COLUMNS]


def main() -> None:
    rentals = pd.read_csv(config.PROCESSED / "daily_raw.csv", dtype={"date": str})
    weather = fetch_weather_archive(rentals["date"].min(), rentals["date"].max())
    out = build(rentals, weather)
    assert list(out.columns) == config.DAILY_COLUMNS, "see CONTRACTS.md"
    out.to_csv(config.PROCESSED / "daily.csv", index=False)
    print(f"{len(out)} days -> {config.PROCESSED / 'daily.csv'}")


if __name__ == "__main__":
    main()
