"""ROLE B (Leo) - the two weather models, and the 14-day forecast file.

    python -m src.model          # writes data/processed/forecast.csv

That file is the handoff to role C. Its columns are frozen: see CONTRACTS.md.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src import config

# Weather features plus the calendar columns that carry seasonality.
WEATHER = ["temp_mean", "temp_max", "temp_min", "precip_mm", "wind_mean", "humidity"]
CALENDAR = ["weekday", "month"]
FEATURES = WEATHER + CALENDAR + ["is_holiday"]


def load_daily() -> pd.DataFrame:
    """The feature table - real if role A has it, mock otherwise."""
    df = pd.read_csv(config.daily_path(), parse_dates=["date"])
    return df.sort_values("date").reset_index(drop=True)


def fit_ridge(train: pd.DataFrame):
    """Regularized linear model.

    Weather is standardized; weekday and month are one-hot so the model does
    not read them as magnitudes. RidgeCV picks alpha by cross-validation inside
    the training years only.
    """
    preprocess = ColumnTransformer(
        [("weather", StandardScaler(), WEATHER),
         # No drop="first": sklearn refuses to combine it with
         # handle_unknown="ignore", and ridge is regularized anyway.
         ("calendar", OneHotEncoder(handle_unknown="ignore"), CALENDAR)],
        remainder="passthrough",
    )
    pipeline = Pipeline([
        ("preprocess", preprocess),
        ("ridge", RidgeCV(alphas=np.logspace(-3, 3, 13))),
    ])
    return pipeline.fit(train[FEATURES], train["rentals"])


def fit_boosting(train: pd.DataFrame):
    """Gradient boosting. sklearn's own - no extra dependency."""
    estimator = HistGradientBoostingRegressor(
        max_iter=400,
        learning_rate=0.05,
        min_samples_leaf=10,
        categorical_features=CALENDAR,
        random_state=0,
    )
    return estimator.fit(train[FEATURES], train["rentals"])


def predict(fitted, frame: pd.DataFrame) -> np.ndarray:
    return np.asarray(fitted.predict(frame[FEATURES]), dtype=float)


def interval(ratios, yhat) -> tuple[np.ndarray, np.ndarray]:
    """80% prediction interval from validation residual quantiles, on the ratio
    scale: `ratios` are y_true / y_pred on data the model did not train on.

    Measured as counts instead, the band is one fixed width for every day. The
    model misses by more on busy days, so a year's errors give a band around
    13k rentals wide and lopsided upward - which is a reasonable share of a
    58k summer day but nearly as large as a 16k December day, implying demand
    might double in midwinter. As a ratio the band scales with the day.

    Role C displays the bounds; B9 measures whether they really cover 80%.
    """
    low, high = np.quantile(np.asarray(ratios, dtype=float), [0.10, 0.90])
    yhat = np.asarray(yhat, dtype=float)
    return yhat * low, yhat * high


def flag_days(yhat, typical: float) -> tuple[np.ndarray, np.ndarray]:
    """Return (index, flag) using config.MAINTAIN_BELOW / REINFORCE_ABOVE.

    `typical` is the mean of the last config.TYPICAL_WINDOW days, as
    CONTRACTS.md specifies, so the index is measured against the year and not
    against the forecast window. A whole winter fortnight can therefore come
    back MAINTAIN, and a whole summer one REINFORCE. Kept deliberately: the
    index is a KPI, not an instruction, and the planner decides the action. A
    holiday or a storm can still move a single day against its season.
    """
    index = np.round(100.0 * np.asarray(yhat, dtype=float) / typical).astype(int)
    flag = np.where(index < config.MAINTAIN_BELOW, "MAINTAIN",
                    np.where(index > config.REINFORCE_ABOVE, "REINFORCE", "NORMAL"))
    return index, flag


def horizon(days: int = config.HORIZON_DAYS, today: str | None = None) -> pd.DatetimeIndex:
    """The planner's window: `days` days starting today, Seoul time.

    Not the days after the last row of daily.csv: Seoul publishes rentals
    about five months late, so those days are already past. The model needs
    no recent rentals to predict - only weather and calendar - so the gap
    between the end of the history and today does not stop it.
    """
    start = (pd.Timestamp(today) if today is not None
             else pd.Timestamp.now(tz=config.TZ).normalize().tz_localize(None))
    return pd.date_range(start, periods=days, freq="D")


def future_weather(daily: pd.DataFrame, days: int = config.HORIZON_DAYS,
                   today: str | None = None) -> pd.DataFrame:
    """Weather for the next `days`, with the calendar columns filled in.

    Uses role A's Open-Meteo forecast once A3 lands. Until then it falls back to
    climatology: the mean of the same calendar day in previous years. The
    fallback is a stand-in, not a forecast, and it says so.
    """
    dates = horizon(days, today)
    last = daily["date"].max()
    if dates[0] - last > pd.Timedelta(days=1):
        print(f"history ends {last.date()}, forecasting from {dates[0].date()}"
              f" ({(dates[0] - last).days - 1} days unseen)")

    try:
        from src import features
        weather = features.fetch_weather_forecast(days)
        weather["date"] = pd.to_datetime(weather["date"])
        weather = weather[weather["date"].isin(dates)]
        if len(weather) != days:
            raise RuntimeError(
                f"Open-Meteo returned {len(weather)} of the {days} days"
                f" {dates[0].date()} to {dates[-1].date()}")
        source = "Open-Meteo forecast"
    except NotImplementedError:
        day_of_year = daily["date"].dt.dayofyear
        climatology = daily.groupby(day_of_year)[WEATHER].mean()
        weather = climatology.reindex(dates.dayofyear).reset_index(drop=True)
        # 29 Feb has no climatology in a run of non-leap years.
        weather = weather.fillna(daily[WEATHER].mean())
        weather.insert(0, "date", dates)
        source = "CLIMATOLOGY STAND-IN (role A has not landed A3 yet)"

    weather = weather.reset_index(drop=True)
    weather["weekday"] = pd.DatetimeIndex(weather["date"]).weekday
    weather["month"] = pd.DatetimeIndex(weather["date"]).month
    try:
        from src import features
        weather["is_holiday"] = features.is_holiday(weather["date"]).to_numpy()
    except NotImplementedError:
        weather["is_holiday"] = 0   # until A4 lands
    print(f"future weather: {source}")
    return weather


def main() -> None:
    from src import evaluate

    daily = load_daily()
    if config.daily_path().parent == config.MOCK:
        print("WARNING: reading SYNTHETIC data - this forecast is not a prediction.")

    # Pick the model on the held-out year, then refit it on everything.
    train, test = evaluate.time_split(daily)
    candidates = {"ridge": fit_ridge, "boosting": fit_boosting}
    scored = {}
    for name, fit in candidates.items():
        predicted = predict(fit(train), test)
        scored[name] = (evaluate.mae(test["rentals"], predicted), predicted)
    chosen = min(scored, key=lambda n: scored[n][0])
    print("test-year MAE: " + ", ".join(f"{n} {scored[n][0]:.0f}" for n in scored)
          + f"  -> using {chosen}")

    held_out = np.clip(scored[chosen][1], 1.0, None)
    ratios = test["rentals"].to_numpy(dtype=float) / held_out
    fitted = candidates[chosen](daily)

    ahead = future_weather(daily)
    yhat = predict(fitted, ahead)
    low, high = interval(ratios, yhat)
    typical = float(daily["rentals"].tail(config.TYPICAL_WINDOW).mean())
    index, flag = flag_days(yhat, typical)

    out = pd.DataFrame({
        "date": pd.DatetimeIndex(ahead["date"]).strftime("%Y-%m-%d"),
        "yhat": np.round(yhat).astype(int),
        "lo80": np.clip(np.round(low), 0, None).astype(int),
        "hi80": np.round(high).astype(int),
        "index": index,
        "flag": flag,
    })[config.FORECAST_COLUMNS]

    assert list(out.columns) == config.FORECAST_COLUMNS, "see CONTRACTS.md"
    assert len(out) == config.HORIZON_DAYS, f"{len(out)} rows, want {config.HORIZON_DAYS}"
    assert set(out["flag"]) <= set(config.FLAGS), sorted(set(out["flag"]))

    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    out.to_csv(config.PROCESSED / "forecast.csv", index=False)
    print(out.to_string(index=False))
    print(f"typical = {typical:.0f} rentals/day -> {config.PROCESSED / 'forecast.csv'}")


if __name__ == "__main__":
    main()
