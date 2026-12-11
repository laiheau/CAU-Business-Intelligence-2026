"""ROLE A (Gauthier) - A9: data-quality checks on everything role A produces.

Run after `src.data`, `src.features` and `src.stations`. Prints each check and
writes reports/data_quality.md. Nothing is removed from the data here: the
checks say what is in it, and the README says what we kept and why.

    python -m src.quality                # checks on the local files
    python -m src.quality --crosscheck   # + compare monthly totals with
                                         #   Seoul's own monthly dataset
"""
from __future__ import annotations

import argparse

import pandas as pd

from src import config
from src import data

# "서울시 공공자전거 따릉이 이용정보(월별)": the same rentals, published per
# month by Seoul. An independent total to check our daily sums against.
MONTHLY_DATASET = "OA-15248"
MONTHLY_DIR = config.RAW / "monthly"
LOW_DAY = 10_000          # rentals; days below this are listed one by one
OUTLIER_RATIO = 0.4       # a day under 40% of its weekday-month median


def _table(df: pd.DataFrame) -> str:
    """A markdown table, without the optional `tabulate` dependency."""
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    rule = "|" + "---|" * len(df.columns)
    body = ["| " + " | ".join(map(str, r)) + " |" for r in df.itertuples(index=False)]
    return "\n".join([head, rule, *body])


def completeness(daily: pd.DataFrame) -> list[str]:
    dates = pd.to_datetime(daily["date"])
    full = pd.date_range(dates.min(), dates.max(), freq="D")
    nulls = int(daily.isna().sum().sum())
    return [f"- {len(daily)} days, {daily['date'].min()} to {daily['date'].max()}.",
            f"- Missing dates: {len(full.difference(dates))}. "
            f"Duplicate dates: {int(daily['date'].duplicated().sum())}. "
            f"Empty cells: {nulls}.",
            f"- Days with zero rentals: {int((daily['rentals'] == 0).sum())}."]


def low_days(daily: pd.DataFrame) -> list[str]:
    """Very low days and outliers against their weekday-month median."""
    d = daily.copy()
    median = d.groupby(["weekday", "month"])["rentals"].transform("median")
    d["vs_median"] = (d["rentals"] / median).round(2)
    flagged = d[(d["rentals"] < LOW_DAY) | (d["vs_median"] < OUTLIER_RATIO)]
    cols = ["date", "rentals", "vs_median", "precip_mm", "temp_mean", "is_holiday"]
    dry = flagged[flagged["precip_mm"] < 1]
    return [f"- Days under {LOW_DAY:,} rentals: {int((d['rentals'] < LOW_DAY).sum())}.",
            f"- Days under {OUTLIER_RATIO:.0%} of the median for their weekday and month:"
            f" {int((d['vs_median'] < OUTLIER_RATIO).sum())}, of which"
            f" {int((flagged['precip_mm'] >= 1).sum())} with rain (>= 1 mm).",
            "", "The ten lowest against their median:", "",
            _table(flagged[cols].sort_values("vs_median").head(10)),
            "", "Flagged days without rain - each needs another explanation:", "",
            _table(dry[cols].sort_values("date"))]


def weather_ranges(daily: pd.DataFrame) -> list[str]:
    cols = ["temp_mean", "temp_max", "temp_min", "precip_mm", "wind_mean", "humidity"]
    s = daily[cols].describe().loc[["min", "max"]].T.reset_index(names="variable")
    bad = int(((daily["temp_min"] > daily["temp_mean"]) |
               (daily["temp_mean"] > daily["temp_max"])).sum())
    return [f"Days where min <= mean <= max fails: {bad}.", "", _table(s)]


def consistency(daily: pd.DataFrame) -> list[str]:
    """The H3 and H4 files must add up to the daily total, day by day, except
    on the days whose total was patched (data.MISSING_RENTALS)."""
    out = []
    for name, path in [("rentals_by_group.csv", config.PROCESSED / "rentals_by_group.csv"),
                       ("rentals_by_district.csv", config.PROCESSED / "rentals_by_district.csv")]:
        if not path.exists():
            out.append(f"- `{name}`: not built yet.")
            continue
        gaps = data.split_gaps(pd.read_csv(path, dtype={"date": str}), daily)
        unexpected = {d: v for d, v in gaps.items() if data.MISSING_RENTALS.get(d) != v}
        known = ", ".join(f"{d} short by {v:,}" for d, v in gaps.items() if d not in unexpected)
        out.append(f"- `{name}`: {len(unexpected)} unexpected days differ from `daily.csv`"
                   + (f"; known: {known} (truncated source file)." if known else "."))
    return out


def network(daily: pd.DataFrame) -> list[str]:
    """Network growth: stations active per month, and rentals per station."""
    days = data.load_station_days()
    days["month"] = days["date"].str[:7]
    m = days.groupby("month").agg(stations=("station_id", "nunique"),
                                  rentals=("rentals", "sum"))
    m["rentals_per_station_day"] = (
        m["rentals"] / days.groupby("month")["date"].nunique() / m["stations"]).round(1)
    first, last = days["month"].min(), days["month"].max()
    per_station = days.groupby("station_id")["month"].agg(["min", "max", "nunique"])
    always = per_station["nunique"].eq(days["month"].nunique())
    share = days[days["station_id"].isin(per_station.index[always])]["rentals"].sum() \
        / days["rentals"].sum()
    rows = m.loc[[first, f"{first[:4]}-07", "2023-07", "2024-07", "2025-07", last]]
    return [f"- {per_station.shape[0]} distinct stations; active per month: "
            f"{m.loc[first, 'stations']} in {first}, {m.loc[last, 'stations']} in {last} "
            f"({m.loc[last, 'stations'] / m.loc[first, 'stations'] - 1:+.1%}).",
            f"- Opened after {first}: {int((per_station['min'] > first).sum())}. "
            f"Last seen before {last}: {int((per_station['max'] < last).sum())}. "
            f"Present every month: {int(always.sum())}, {share:.1%} of all rentals.",
            "", _table(rows.reset_index())]


def covid(daily: pd.DataFrame) -> list[str]:
    """2022 against the mean of 2023-2025, month by month."""
    d = daily.assign(year=daily["date"].str[:4].astype(int))
    m = d.groupby(["year", "month"])["rentals"].mean().unstack(0)
    ratio = (m[2022] / m[[2023, 2024, 2025]].mean(axis=1)).round(2)
    t = pd.DataFrame({"month": ratio.index, "2022 / mean 2023-2025": ratio.values})
    return ["Mean daily rentals in each month of 2022, relative to the same month "
            "in 2023-2025:", "", _table(t)]


def crosscheck(daily: pd.DataFrame) -> list[str]:
    """Our monthly sums against Seoul's monthly usage dataset (OA-15248)."""
    files = data.page_files(MONTHLY_DATASET)
    files = files[files["name"].str.contains(r"_2[2-6][._]", regex=True)]
    totals = []
    for row in files.itertuples():
        out = MONTHLY_DIR / f"monthly_{row.seq}.csv"
        data.download(MONTHLY_DATASET, row.seq, row.inf_seq, out)
        for enc in ("cp949", "utf-8-sig"):
            try:
                m = pd.read_csv(out, encoding=enc, dtype=str, keep_default_na=False)
                break
            except UnicodeDecodeError:
                continue
        m.columns = [c.strip() for c in m.columns]
        # The 2023 H2 file calls its first column 대여년월 instead of 대여일자.
        when = m["대여일자"] if "대여일자" in m.columns else m["대여년월"]
        month = when.str.replace(r"\D", "", regex=True).str[:6]
        n = pd.to_numeric(m["이용건수"].str.replace(",", ""), errors="coerce")
        totals.append(n.groupby(month).sum())
    seoul = pd.concat(totals).groupby(level=0).sum()
    seoul.index = seoul.index.str[:4] + "-" + seoul.index.str[4:]
    ours = daily.groupby(daily["date"].str[:7])["rentals"].sum()
    both = pd.DataFrame({"ours": ours, "seoul_monthly": seoul}).dropna()
    both["diff_pct"] = (100 * (both["ours"] / both["seoul_monthly"] - 1)).round(4)
    missing = sorted(set(ours.index) - set(both.index))
    return [f"- {len(both)} of {len(ours)} months compared"
            + (f" (not in the monthly dataset: {', '.join(missing)})" if missing else "") + ".",
            f"- Largest gap: {both['diff_pct'].abs().max():.4f}% "
            f"({both['diff_pct'].abs().idxmax()}). Total: ours {int(both['ours'].sum()):,}, "
            f"Seoul {int(both['seoul_monthly'].sum()):,}."]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--crosscheck", action="store_true",
                        help="download Seoul's monthly totals and compare (~0.5 GB)")
    args = parser.parse_args()
    daily = pd.read_csv(config.PROCESSED / "daily.csv", dtype={"date": str})

    sections = [("Completeness", completeness), ("Low days and outliers", low_days),
                ("Weather", weather_ranges), ("H3 and H4 files", consistency),
                ("Network growth", network), ("COVID and 2022", covid)]
    if args.crosscheck:
        sections.append(("Cross-check with Seoul's monthly totals", crosscheck))

    lines = ["# Data-quality checks", "",
             f"_Generated by `python -m src.quality{' --crosscheck' if args.crosscheck else ''}`"
             f" from `data/processed/`._", ""]
    for title, check in sections:
        lines += [f"## {title}", "", *check(daily), ""]
    report = "\n".join(lines)
    print(report)
    config.REPORTS.mkdir(parents=True, exist_ok=True)
    (config.REPORTS / "data_quality.md").write_text(report, encoding="utf-8")
    print(f"-> {config.REPORTS / 'data_quality.md'}")


if __name__ == "__main__":
    main()
