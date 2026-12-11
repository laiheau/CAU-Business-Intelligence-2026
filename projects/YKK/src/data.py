"""ROLE A (Gauthier) - get the raw files onto disk and into one row per day.

Nobody else imports this module. Its outputs are
data/processed/daily_raw.csv (date, rentals) and, for H3,
data/processed/rentals_by_group.csv (date, pass_type, age_group, rentals).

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
    "대여소번호": "station_id",
    "대여소": "station_name",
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
GROUP_KEYS = ["date", "pass_type", "age_group"]

# The 2025-02 file was cut at Excel's row limit (1,048,575 rows + header):
# sorted by date, it loses the second half of 28 February. The missing count
# is Seoul's own February total (monthly dataset OA-15248: 1,629,540) minus
# our sum of the file (1,582,385). Only the daily total is patched; the
# pass-type, age and district splits of that day stay partial. Verify with
# `python -m src.quality --crosscheck`.
EXCEL_ROW_LIMIT = 1_048_575
MISSING_RENTALS = {"2025-02-28": 47_155}


# --- A1: download -----------------------------------------------------------

def page_files(dataset_id: str) -> pd.DataFrame:
    """The file table of a Seoul Open Data Plaza dataset page.

    One row per file: name, seq and inf_seq, the three values the page's
    downloadFile(seq) posts to DOWNLOAD_URL. inf_seq differs between datasets
    (1 for the usage files, 2 for the station list), so it is read from the
    page's download form rather than assumed.
    """
    url = f"https://data.seoul.go.kr/dataList/{dataset_id}/F/1/datasetView.do"
    html = requests.get(url, timeout=60).text
    form = re.search(r'<form name="frmFile".*?</form>', html, re.S)
    inf_seq = re.search(r'name="infSeq" value="(\d+)"', form.group(0)) if form else None
    files = pd.DataFrame(
        re.findall(r'<span title="([^"]+)" onclick="javascript:downloadFile\(\'(\d+)\'\);">',
                   html),
        columns=["name", "seq"])
    if files.empty or inf_seq is None:
        raise RuntimeError(f"no file list on {url}: page layout changed?")
    return files.assign(inf_seq=inf_seq.group(1))


def download(dataset_id: str, seq: str, inf_seq: str, out: Path) -> bool:
    """Download one file of a dataset to `out`. Returns False if it was already
    there with the server's size, so interrupted runs can be resumed."""
    with requests.post(DOWNLOAD_URL,
                       data={"infId": dataset_id, "seq": seq, "infSeq": inf_seq},
                       stream=True, timeout=120) as r:
        r.raise_for_status()
        if "html" in r.headers.get("Content-Type", ""):
            raise RuntimeError(f"{dataset_id} seq {seq}: the server refused the download")
        size = int(r.headers.get("Content-Length", -1))
        if out.exists() and out.stat().st_size == size:
            return False
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_suffix(".part")
        with open(part, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
        if size >= 0 and part.stat().st_size != size:
            raise RuntimeError(f"{out.name}: truncated download")
        part.rename(out)
        return True


def list_files() -> pd.DataFrame:
    """The daily usage files, one row per month.

    Filenames are inconsistent over the years (`_2606.csv`, `_22.06.csv`, ...),
    so the month is read from the last four digits before `.csv`. Files that do
    not name a single month (multi-month bundles before 2022) are dropped.
    """
    files = page_files(DATASET_ID)
    month = files["name"].str.extract(r"_(\d{2})\.?(\d{2})\.csv$")
    files["month"] = "20" + month[0] + "-" + month[1]
    files = files.dropna(subset=["month"]).drop_duplicates("month")
    return files.sort_values("month").reset_index(drop=True)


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
        if download(DATASET_ID, row.seq, row.inf_seq, out):
            print(f"{row.month}: {out.stat().st_size / 1e6:.0f} MB -> {out.name}")
        else:
            print(f"{row.month}: already there")


# --- A2: load and aggregate -------------------------------------------------

def _read_raw(path: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """One monthly file, reduced to three small tables:

    - rentals per date x pass type x age group (A2, A8);
    - rentals per date x station (A7: districts; A9: network growth);
    - each station's name in that file.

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
    if len(df) == EXCEL_ROW_LIMIT:
        print(f"WARNING {path.name}: exactly {EXCEL_ROW_LIMIT:,} rows, probably cut "
              "at Excel's limit - check its total against Seoul's monthly dataset")
    df = df.rename(columns=lambda c: COLUMNS[c.strip()])
    if sorted(df.columns) != sorted(set(COLUMNS.values())):
        raise ValueError(f"{path.name}: unexpected header {list(df.columns)}")
    df["rentals"] = pd.to_numeric(df["rentals"].str.replace(",", ""), errors="raise")
    df["date"] = pd.to_datetime(df["date"].str.strip(), format="mixed").dt.strftime("%Y-%m-%d")
    df["pass_type"] = df["pass_type"].str.strip().map(PASS_TYPES).fillna("other")
    df["age_group"] = (df["age_group"].str.strip().map(AGE_GROUPS)
                         .fillna(df["age_group"]).fillna("unknown"))
    groups = df.groupby(GROUP_KEYS, as_index=False)["rentals"].sum()

    # Ids are 5 digits with leading zeros, except in the 2025-02 file.
    df["station_id"] = df["station_id"].str.strip().str.zfill(5)
    station_days = df.groupby(["date", "station_id"], as_index=False)["rentals"].sum()
    names = (df.groupby("station_id")["station_name"].last().str.strip()
               .reset_index())
    return groups, station_days, names


CACHES = ("groups", "station_days", "names")


def _raw_files() -> list[Path]:
    raws = sorted(RAW_DIR.glob("ddareungi_daily_*.csv"))
    if not raws:
        raise FileNotFoundError(f"nothing in {RAW_DIR}: run download_rentals() first")
    return raws


def _cached(path: Path, kind: str) -> Path:
    """One cache file (`kind` in CACHES) for one raw file, rebuilt with its
    two siblings if any of them is missing or older than the raw file."""
    files = {k: AGG_DIR / f"{k}_{path.name}" for k in CACHES}
    if any(not f.exists() or f.stat().st_mtime < path.stat().st_mtime
           for f in files.values()):
        AGG_DIR.mkdir(parents=True, exist_ok=True)
        for k, table in zip(CACHES, _read_raw(path)):
            table.to_csv(files[k], index=False)
    return files[kind]


def _load(kind: str) -> pd.DataFrame:
    return pd.concat(
        [pd.read_csv(_cached(p, kind), dtype={"date": str, "station_id": str})
           .assign(month=p.stem.removeprefix("ddareungi_daily_"))
         for p in _raw_files()],
        ignore_index=True)


def load_rentals() -> pd.DataFrame:
    """Read whatever download_rentals() left in data/raw/rentals/.

    Returns one row per date x pass type x age group with a rental count. The
    breakdown is kept for A8 (H3); to_daily() sums it away. Each raw file's
    aggregates are cached in data/raw/rentals_agg/, so only new files are parsed.
    """
    return _load("groups").drop(columns="month")


def load_station_days() -> pd.DataFrame:
    """Rentals per date x station: date, station_id, rentals."""
    return _load("station_days").drop(columns="month")


def load_station_names() -> pd.DataFrame:
    """Each station's name in each monthly file: station_id, station_name, month."""
    return _load("names")


def to_daily(raw: pd.DataFrame) -> pd.DataFrame:
    """Collapse to one row per calendar day: columns date (YYYY-MM-DD), rentals.

    No gaps. Assert that every date between min and max is present. Days in
    MISSING_RENTALS get their missing rentals added back.
    """
    daily = (raw.groupby("date", as_index=False)["rentals"].sum()
                .sort_values("date", ignore_index=True))
    for date, missing in MISSING_RENTALS.items():
        daily.loc[daily["date"] == date, "rentals"] += missing
    daily["rentals"] = daily["rentals"].astype(int)
    dates = pd.to_datetime(daily["date"])
    full = pd.date_range(dates.min(), dates.max(), freq="D")
    gaps = full.difference(dates)
    assert gaps.empty, f"{len(gaps)} missing days, first {gaps[:5].date.tolist()}"
    assert daily["date"].is_unique, "duplicate dates"
    return daily


def split_gaps(split: pd.DataFrame, daily: pd.DataFrame) -> dict[str, int]:
    """Days where a split file (by group, by district) does not add up to the
    daily total, with the shortfall. Should equal MISSING_RENTALS exactly."""
    sums = split.groupby("date")["rentals"].sum().reindex(daily["date"]).fillna(0)
    gap = daily.set_index("date")["rentals"] - sums.to_numpy()
    return {d: int(v) for d, v in gap[gap != 0].items()}


def by_group(raw: pd.DataFrame) -> pd.DataFrame:
    """A8: rentals per date x pass type x age group, for H3. Aggregated only.

    Group, family and unrecognised passes are under 1% of rentals each year,
    so they are pooled as "other". The grid is complete: a group with no
    rental on a day gets 0, so every series has one row per day.
    """
    major = {"season_pass", "day_pass", "day_pass_guest"}
    raw = raw.assign(pass_type=raw["pass_type"].where(raw["pass_type"].isin(major), "other"))
    grouped = raw.groupby(GROUP_KEYS)["rentals"].sum()
    grid = pd.MultiIndex.from_product(
        [sorted(raw["date"].unique()), sorted(raw["pass_type"].unique()),
         sorted(raw["age_group"].unique())], names=GROUP_KEYS)
    out = grouped.reindex(grid, fill_value=0).astype(int).reset_index()
    return out[GROUP_KEYS + ["rentals"]]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-download", action="store_true",
                        help="use the files already in data/raw/rentals/")
    args = parser.parse_args()
    if not args.no_download:
        download_rentals()
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    raw = load_rentals()
    daily = to_daily(raw)
    daily.to_csv(config.PROCESSED / "daily_raw.csv", index=False)
    print(f"{len(daily)} days, {daily['date'].min()} to {daily['date'].max()}"
          f" -> {config.PROCESSED / 'daily_raw.csv'}")

    groups = by_group(raw)
    gaps = split_gaps(groups, daily)
    assert gaps == MISSING_RENTALS, f"group split does not add up to the daily total: {gaps}"
    groups.to_csv(config.PROCESSED / "rentals_by_group.csv", index=False)
    print(f"{len(groups)} rows ({groups['pass_type'].nunique()} pass types x "
          f"{groups['age_group'].nunique()} age groups x {len(daily)} days)"
          f" -> {config.PROCESSED / 'rentals_by_group.csv'}")


if __name__ == "__main__":
    main()
