"""ROLE A (Gauthier) - get the raw files onto disk and into one row per day.

Nobody else imports this module. Its only output is
data/processed/daily_raw.csv with columns: date, rentals.

    python -m src.data              # download what is missing, then aggregate
    python -m src.data --no-download
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd
import requests

from src import config

# --- Source: Seoul Open Data Plaza, "서울시 공공자전거 따릉이 이용정보(일별)" -----
DATASET_ID = "OA-15246"
DATASET_URL = f"https://data.seoul.go.kr/dataList/{DATASET_ID}/F/1/datasetView.do"
# The page's downloadFile(seq) submits this form; a plain POST does the same.
DOWNLOAD_URL = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do"
FIRST_MONTH = "2022-01"
LAST_MONTH = "2026-06"
RAW_DIR = config.RAW / "rentals"
AGG_DIR = config.RAW / "rentals_agg"   # one small aggregate per raw file

# Korean headers -> English. Only the columns we keep are listed. Headers vary
# over the years (연령대코드 in 2022 H1, 연령대 after; " 이용건수" with a
# leading space), so they are stripped before lookup and both names map.
COLUMNS = {
    "대여일자": "date",
    "대여구분코드": "pass_type",
    "연령대코드": "age_group",
    "연령대": "age_group",
    "이용건수": "rentals",
}
# Values of 대여구분코드 (pass type), for A8 / H3. The labels were renamed in
# mid-2022 (정기 -> 정기권, ...) and time-limited variants were added later;
# they collapse into five groups. Anything unlisted (e.g. BIL_021, 65 rentals
# in 4.5 years) becomes "other".
PASS_TYPES = {
    "정기": "season_pass", "정기권": "season_pass",
    "일일(회원)": "day_pass", "일일권": "day_pass", "일일권(3시간)": "day_pass",
    "일일(비회원)": "day_pass_guest", "일일권(비회원)": "day_pass_guest",
    "일일권(비회원 3시간)": "day_pass_guest",
    "단체": "group", "단체권": "group",
    "가족권": "family_pass", "가족권(2시간)": "family_pass",
    "가족권(3시간)": "family_pass",
}
# Values of 연령대코드 (age group). 기타 = not declared.
AGE_GROUPS = {
    "~10대": "under_20", "10대": "under_20", "20대": "20s", "30대": "30s",
    "40대": "40s", "50대": "50s", "60대": "60s", "70대이상": "70_plus",
    "기타": "unknown",
}
GROUP_KEYS =["date", "pass_type", "age_group"]


# --- A1: download -----------------------------------------------------------

def list_files() -> pd.DataFrame:
    """The dataset page's file table: one row per monthly file, with its month.

    Filenames are inconsistent over the years (`_2606.csv`, `_22.06.csv`, ...),
    so the month is read from the last four digits before `.csv`. Files that do
    not name a single month (multi-month bundles before 2022) are dropped.
    """
    html = requests.get(DATASET_URL, timeout=60).text
    rows = []
    for name, seq in re.findall(
            r'<span title="([^"]+)" onclick="javascript:downloadFile\(\'(\d+)\'\);">',
            html):
        m = re.search(r"_(\d{2})\.?(\d{2})\.csv$", name)
        if m:
            rows.append({"month": f"20{m.group(1)}-{m.group(2)}",
                         "seq": seq, "name": name})
    files = pd.DataFrame(rows).drop_duplicates("month").sort_values("month")
    if files.empty:
        raise RuntimeError(f"no file found on {DATASET_URL}: page layout changed?")
    return files.reset_index(drop=True)


def download_rentals(first: str = FIRST_MONTH, last: str = LAST_MONTH) -> None:
    """Fetch the Ddareungi daily usage files into data/raw/rentals/.

    One CSV per month, about 200 MB each (9.4 GB for 2022-01 to 2026-06). A file
    already on disk with the server's size is skipped, so the call can be
    interrupted and rerun.
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    files = list_files()
    files = files[(files["month"] >= first) & (files["month"] <= last)]
    expected = pd.period_range(first, last, freq="M").strftime("%Y-%m")
    missing = sorted(set(expected) - set(files["month"]))
    if missing:
        raise RuntimeError(f"months not listed on the Seoul page: {missing}")

    for row in files.itertuples():
        out = RAW_DIR / f"ddareungi_daily_{row.month}.csv"
        with requests.post(DOWNLOAD_URL,
                           data={"infId": DATASET_ID, "seq": row.seq, "infSeq": "1"},
                           stream=True, timeout=120) as r:
            r.raise_for_status()
            size = int(r.headers.get("Content-Length", -1))
            if out.exists() and out.stat().st_size == size:
                print(f"{row.month}: already there")
                continue
            part = out.with_suffix(".part")
            with open(part, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    f.write(chunk)
            if size >= 0 and part.stat().st_size != size:
                raise RuntimeError(f"{row.month}: truncated download")
            part.rename(out)
            print(f"{row.month}: {size / 1e6:.0f} MB -> {out.name}")


# --- A2: load and aggregate -------------------------------------------------

def _read_raw(path: Path) -> pd.DataFrame:
    """One monthly file, reduced to rentals per date x pass type x age group.

    The files are CP949 (Korean Windows), with `\\N` for missing values.
    """
    for encoding in ("cp949", "utf-8-sig"):
        try:
            df = pd.read_csv(path, encoding=encoding,
                             usecols=lambda c: c.strip() in COLUMNS,
                             dtype=str, na_values=["\\N"], keep_default_na=False)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"{path.name}: unknown encoding")
    df = df.rename(columns=lambda c: COLUMNS[c.strip()])
    if sorted(df.columns) != sorted(set(COLUMNS.values())):
        raise ValueError(f"{path.name}: unexpected header {list(df.columns)}")
    df["rentals"] = pd.to_numeric(df["rentals"].str.replace(",", ""), errors="raise")
    df["date"] = pd.to_datetime(df["date"].str.strip(), format="mixed").dt.strftime("%Y-%m-%d")
    df["pass_type"] = df["pass_type"].str.strip().map(PASS_TYPES).fillna("other")
    df["age_group"] = (df["age_group"].str.strip().map(AGE_GROUPS)
                         .fillna(df["age_group"]).fillna("unknown"))
    return df.groupby(GROUP_KEYS, as_index=False)["rentals"].sum()


def load_rentals() -> pd.DataFrame:
    """Read whatever download_rentals() left in data/raw/rentals/.

    Returns one row per date x pass type x age group with a rental count. The
    breakdown is kept for A8 (H3); to_daily() sums it away. Each raw file's
    aggregate is cached in data/raw/rentals_agg/, so only new files are parsed.
    """
    raws = sorted(RAW_DIR.glob("ddareungi_daily_*.csv"))
    if not raws:
        raise FileNotFoundError(f"nothing in {RAW_DIR}: run download_rentals() first")
    AGG_DIR.mkdir(parents=True, exist_ok=True)
    parts = []
    for path in raws:
        cache = AGG_DIR / path.name
        if not cache.exists() or cache.stat().st_mtime < path.stat().st_mtime:
            _read_raw(path).to_csv(cache, index=False)
        parts.append(pd.read_csv(cache, dtype={"date": str}))
    return pd.concat(parts, ignore_index=True)


def to_daily(raw: pd.DataFrame) -> pd.DataFrame:
    """Collapse to one row per calendar day: columns date (YYYY-MM-DD), rentals.

    No gaps. Assert that every date between min and max is present.
    """
    daily = (raw.groupby("date", as_index=False)["rentals"].sum()
                .sort_values("date", ignore_index=True))
    daily["rentals"] = daily["rentals"].astype(int)
    dates = pd.to_datetime(daily["date"])
    full = pd.date_range(dates.min(), dates.max(), freq="D")
    gaps = full.difference(dates)
    assert gaps.empty, f"{len(gaps)} missing days, first {gaps[:5].date.tolist()}"
    assert daily["date"].is_unique, "duplicate dates"
    return daily


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-download", action="store_true",
                        help="use the files already in data/raw/rentals/")
    args = parser.parse_args()
    if not args.no_download:
        download_rentals()
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    daily = to_daily(load_rentals())
    daily.to_csv(config.PROCESSED / "daily_raw.csv", index=False)
    print(f"{len(daily)} days, {daily['date'].min()} to {daily['date'].max()}"
          f" -> {config.PROCESSED / 'daily_raw.csv'}")


if __name__ == "__main__":
    main()
