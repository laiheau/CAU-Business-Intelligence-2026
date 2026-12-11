"""ROLE A (Gauthier) - A7: map every rental station to one of Seoul's 25 districts.

Reads the station-day aggregates left by `python -m src.data` and Seoul's
station list, and writes, for H4:

- data/processed/stations.csv: station_id, station_name, district, lat, lon,
  first_day, last_day, rentals - one row per station seen in the rental files;
- data/processed/rentals_by_district.csv: date, district, rentals - one row per
  day and district, complete grid.

    python -m src.stations
"""
from __future__ import annotations

import pandas as pd

from src import config
from src import data

# "서울시 공공자전거 따릉이 대여소 정보": the station list, one snapshot every
# six months, with district, address and coordinates.
STATION_DATASET = "OA-13252"
STATION_DIR = config.RAW / "stations"
FIRST_SNAPSHOT = "2021-12"     # the last list before our rental data starts

DISTRICTS = {
    "종로구": "Jongno", "중구": "Jung", "용산구": "Yongsan", "성동구": "Seongdong",
    "광진구": "Gwangjin", "동대문구": "Dongdaemun", "중랑구": "Jungnang",
    "성북구": "Seongbuk", "강북구": "Gangbuk", "도봉구": "Dobong", "노원구": "Nowon",
    "은평구": "Eunpyeong", "서대문구": "Seodaemun", "마포구": "Mapo",
    "양천구": "Yangcheon", "강서구": "Gangseo", "구로구": "Guro", "금천구": "Geumcheon",
    "영등포구": "Yeongdeungpo", "동작구": "Dongjak", "관악구": "Gwanak",
    "서초구": "Seocho", "강남구": "Gangnam", "송파구": "Songpa", "강동구": "Gangdong",
}
UNMAPPED = "unmapped"


def download_station_lists() -> None:
    """Fetch every station-list snapshot since FIRST_SNAPSHOT into data/raw/stations/.

    Snapshots are named by their reference month, e.g. "(26.6월 기준)"; they
    are saved as stations_YYYY-MM.xlsx (or .csv for the one CSV snapshot).
    """
    files = data.page_files(STATION_DATASET)
    ref = files["name"].str.extract(r"\((\d{2})\.(\d{1,2})월")
    files["month"] = "20" + ref[0] + "-" + ref[1].str.zfill(2)
    files["ext"] = files["name"].str.extract(r"\.(xlsx|csv)$")[0]
    files = files.dropna(subset=["month", "ext"])
    files = files[files["month"] >= FIRST_SNAPSHOT].drop_duplicates("month")
    for row in files.itertuples():
        out = STATION_DIR / f"stations_{row.month}.{row.ext}"
        if data.download(STATION_DATASET, row.seq, row.inf_seq, out):
            print(f"station list {row.month} -> {out.name}")


def read_snapshot(path) -> pd.DataFrame:
    """One snapshot: station_id, district, lat, lon, snapshot.

    The sheet has five header rows merged over two levels; data rows are the
    ones whose first cell is a station number. Columns, in order: number,
    name, district, address, latitude, longitude.
    """
    if path.suffix == ".csv":
        raw = pd.read_csv(path, encoding="cp949", header=None, dtype=str)
    else:
        raw = pd.read_excel(path, header=None, dtype=str)
    raw = raw.iloc[:, :6]
    raw.columns = ["station_id", "name", "district", "address", "lat", "lon"]
    raw["station_id"] = raw["station_id"].str.strip()
    rows = raw[raw["station_id"].str.fullmatch(r"\d+", na=False)].copy()
    rows["station_id"] = rows["station_id"].str.zfill(5)
    rows["district"] = rows["district"].str.strip()
    rows["lat"] = pd.to_numeric(rows["lat"], errors="coerce")
    rows["lon"] = pd.to_numeric(rows["lon"], errors="coerce")
    rows["snapshot"] = path.stem.removeprefix("stations_")
    return rows[["station_id", "district", "lat", "lon", "snapshot"]]


def station_list() -> pd.DataFrame:
    """Every station in any snapshot, with its district from the latest one."""
    paths = sorted(STATION_DIR.glob("stations_*.*"))
    if not paths:
        raise FileNotFoundError(f"nothing in {STATION_DIR}: run download_station_lists()")
    snaps = pd.concat([read_snapshot(p) for p in paths], ignore_index=True)
    unknown = sorted(set(snaps["district"]) - set(DISTRICTS))
    if unknown:
        raise ValueError(f"district names not in Seoul's 25: {unknown}")
    return (snaps.sort_values("snapshot")
                 .drop_duplicates("station_id", keep="last")
                 .assign(district=lambda d: d["district"].map(DISTRICTS))
                 .reset_index(drop=True))


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Join the rental stations to the station list; aggregate by district."""
    days = data.load_station_days()
    names = data.load_station_names().sort_values("month").drop_duplicates(
        "station_id", keep="last")[["station_id", "station_name"]]
    seen = days.groupby("station_id").agg(
        first_day=("date", "min"), last_day=("date", "max"),
        rentals=("rentals", "sum")).reset_index()
    stations = (seen.merge(names, on="station_id", how="left")
                    .merge(station_list()[["station_id", "district", "lat", "lon"]],
                           on="station_id", how="left"))
    stations["district"] = stations["district"].fillna(UNMAPPED)
    stations = stations[["station_id", "station_name", "district", "lat", "lon",
                         "first_day", "last_day", "rentals"]]

    by_district = (days.merge(stations[["station_id", "district"]], on="station_id")
                       .groupby(["date", "district"])["rentals"].sum())
    grid = pd.MultiIndex.from_product(
        [sorted(days["date"].unique()), sorted(stations["district"].unique())],
        names=["date", "district"])
    by_district = by_district.reindex(grid, fill_value=0).astype(int).reset_index()
    return stations, by_district


def main() -> None:
    download_station_lists()
    stations, by_district = build()
    daily = pd.read_csv(config.PROCESSED / "daily_raw.csv", dtype={"date": str})
    gaps = data.split_gaps(by_district, daily)
    assert gaps == data.MISSING_RENTALS, f"districts do not add up to the daily total: {gaps}"

    stations.to_csv(config.PROCESSED / "stations.csv", index=False)
    by_district.to_csv(config.PROCESSED / "rentals_by_district.csv", index=False)
    lost = stations[stations["district"] == UNMAPPED]
    mapped = stations["district"].ne(UNMAPPED)
    print(f"{mapped.sum()} of {len(stations)} stations mapped to "
          f"{stations.loc[mapped, 'district'].nunique()} districts; "
          f"{len(lost)} unmapped, {lost['rentals'].sum() / stations['rentals'].sum():.2%}"
          f" of rentals -> {config.PROCESSED / 'stations.csv'}")
    print(f"{len(by_district)} rows -> {config.PROCESSED / 'rentals_by_district.csv'}")


if __name__ == "__main__":
    main()
