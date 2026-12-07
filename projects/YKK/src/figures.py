"""ROLE C (Thomas) - every figure in the report, from one script.

    python -m src.figures        # writes reports/figures/*.png

Reads reports/metrics.csv and the contract files. No figure is drawn by hand.
While any input is synthetic (config.using_mock()), every figure carries a
SYNTHETIC DATA stamp in the image itself, so it cannot reach the report by
mistake.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")                      # files only, no window

import matplotlib.pyplot as plt
import pandas as pd

from src import config

# Validated categorical slots 1-2 (blue, orange) plus neutral inks.
BLUE, ORANGE = "#257de0", "#f47230"
BASELINE_GREY = "#9a9a9a"
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e7e7e7"
RAIN_MM = 1.0                              # a "rainy day" for figure 1
DPI = 200

# metrics.csv model id -> (label, uses weather)
MODELS = {
    "b1_same_weekday_month": ("B1  same weekday & month", False),
    "b2_same_day_last_week": ("B2  same day last week", False),
    "ridge": ("Ridge", True),
    "boosting": ("Gradient boosting", True),
}

plt.rcParams.update({
    "font.size": 10, "text.color": TEXT, "axes.labelcolor": TEXT_2,
    "xtick.color": TEXT_2, "ytick.color": TEXT_2, "axes.edgecolor": GRID,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlelocation": "left", "axes.titlesize": 12, "axes.titleweight": "bold",
})


def _titles(ax: plt.Axes, title: str, subtitle: str) -> None:
    """Bold title, grey subtitle under it, both left-aligned on the plot."""
    ax.set_title(title, pad=24)
    ax.text(0, 1.03, subtitle, transform=ax.transAxes, fontsize=9,
            color=TEXT_2, ha="left", va="bottom")


def _finish(fig: plt.Figure, name: str, source: str) -> None:
    """Source line, synthetic stamp if needed, save."""
    mock = config.using_mock()
    fig.text(0.01, 0.01, f"Source: {source}" + (" — SYNTHETIC mock data" if mock else ""),
             fontsize=8, color=TEXT_2, ha="left", va="bottom")
    if mock:
        fig.text(0.5, 0.5, "SYNTHETIC DATA\nnot for the report", fontsize=34,
                 color="#ec4647", alpha=0.22, ha="center", va="center",
                 rotation=20, fontweight="bold", zorder=10)
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    path = config.FIGURES / name
    fig.savefig(path, dpi=DPI, facecolor="white")
    plt.close(fig)
    print(f"{'SYNTHETIC ' if mock else ''}figure -> {path}")


def fig_demand_vs_temperature() -> None:
    """Scatter: daily rentals against mean temperature. The motivation figure."""
    daily = pd.read_csv(config.daily_path(), parse_dates=["date"])
    rainy = daily["precip_mm"] >= RAIN_MM

    fig, ax = plt.subplots(figsize=(7, 4.4))
    fig.subplots_adjust(left=0.11, right=0.97, top=0.84, bottom=0.17)
    for mask, colour, marker, label in [
        (~rainy, BLUE, "o", f"Dry day (< {RAIN_MM:g} mm)"),
        (rainy, ORANGE, "^", f"Rainy day (≥ {RAIN_MM:g} mm)"),
    ]:
        ax.scatter(daily.loc[mask, "temp_mean"], daily.loc[mask, "rentals"],
                   s=9, c=colour, marker=marker, alpha=0.55, linewidths=0,
                   label=f"{label}, n = {mask.sum():,}")

    ax.set_xlabel("Daily mean temperature (°C)")
    ax.set_ylabel("Rentals per day")
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    ax.set_ylim(bottom=0)
    ax.grid(color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left", markerscale=2, fontsize=9)
    start, end = daily["date"].min(), daily["date"].max()
    _titles(ax, "Rentals rise with temperature and drop on rainy days",
            f"Ddareungi, Seoul — one point per day, {start:%b %Y} to {end:%b %Y}")
    _finish(fig, "demand_vs_temperature.png",
            "Seoul Open Data Plaza (KOGL 1), Open-Meteo (CC BY 4.0)")


def fig_mae_comparison() -> None:
    """Bar chart: MAE of B1, B2, ridge, boosting on the test year. The H1 figure."""
    path = config.REPORTS / "metrics.csv"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run `python -m src.evaluate` first (B7)")
    metrics = pd.read_csv(path)
    h1 = metrics[(metrics["hypothesis"] == "H1") & (metrics["metric"] == "mae")]
    mae = h1.set_index("model")["value"].astype(float)
    missing = set(MODELS) - set(mae.index)
    if missing:
        raise ValueError(f"metrics.csv has no H1 MAE for {sorted(missing)}")
    meta = metrics[metrics["model"] == "-"].set_index("metric")["value"]

    order = list(MODELS)[::-1]                 # B1 on top
    values = [mae[m] for m in order]
    colours = [BLUE if MODELS[m][1] else BASELINE_GREY for m in order]
    best_baseline = min(mae[m] for m, (_, w) in MODELS.items() if not w)

    fig, ax = plt.subplots(figsize=(7, 3.6))
    fig.subplots_adjust(left=0.30, right=0.93, top=0.78, bottom=0.2)
    bars = ax.barh([MODELS[m][0] for m in order], values, color=colours,
                   height=0.55, edgecolor="white", linewidth=2)
    for bar, model, value in zip(bars, order, values):
        note = ""
        if MODELS[model][1]:
            note = f"   {100 * (value - best_baseline) / best_baseline:+.0f}% vs best baseline"
        ax.text(bar.get_width(), bar.get_y() + bar.get_height() / 2,
                f"  {value:,.0f}{note}", va="center", fontsize=9, color=TEXT)

    ax.set_xlabel("Mean absolute error, rentals per day (lower is better)")
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    ax.set_xlim(0, max(values) * 1.45)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    for label in ax.get_yticklabels():
        label.set_color(TEXT)
    title = "H1 — forecast error on the held-out test year"
    sub = "Grey: no weather.  Blue: uses weather."
    if "test_starts" in meta and "n_test_days" in meta:
        sub += f"  Test: {int(float(meta['n_test_days']))} days from {meta['test_starts']}."
    _titles(ax, title, sub)
    _finish(fig, "mae_comparison.png", "reports/metrics.csv (python -m src.evaluate)")


def main() -> None:
    config.FIGURES.mkdir(parents=True, exist_ok=True)
    fig_demand_vs_temperature()
    fig_mae_comparison()


if __name__ == "__main__":
    main()
