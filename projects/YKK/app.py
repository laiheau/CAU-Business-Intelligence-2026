"""ROLE C (Thomas) - the demo. A 14-day calendar a planner reads at a glance.

    streamlit run app.py

Reads data/processed/forecast.csv if role B has produced it, the mock file
otherwise. It never recomputes index or flag - those come from role B.
This is a working skeleton; role C owns it from here.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src import config

COLOUR = {
    "MAINTAIN": ("#1b4a6b", "#8ecbf0"),    # quiet - send maintenance
    "NORMAL": ("#f1f1f1", "#555555"),      # muted, so flagged days stand out
    "REINFORCE": ("#6b2b1b", "#f0a68e"),   # busy - add rebalancing
}
LABEL = {"MAINTAIN": "MAINTAIN", "NORMAL": "", "REINFORCE": "REINFORCE"}

st.set_page_config(page_title="Seoul bike - 14-day plan", layout="wide")


@st.cache_data
def load() -> tuple[pd.DataFrame, bool]:
    path = config.forecast_path()
    # Synthetic if either input is: B's model writes data/processed/forecast.csv
    # even when it was trained on data/mock/daily.csv.
    return pd.read_csv(path, parse_dates=["date"]), config.using_mock()


def contract_problems(df: pd.DataFrame) -> list[str]:
    """Check forecast.csv against CONTRACTS.md. Reads only; never recomputes."""
    problems = []
    if list(df.columns) != config.FORECAST_COLUMNS:
        problems.append(f"columns are {list(df.columns)}, "
                        f"expected {config.FORECAST_COLUMNS}")
        return problems
    if len(df) != config.HORIZON_DAYS:
        problems.append(f"{len(df)} rows, expected {config.HORIZON_DAYS}")
    unknown = set(df["flag"]) - set(config.FLAGS)
    if unknown:
        problems.append(f"unknown flag values {sorted(unknown)}")
    if not df["date"].is_monotonic_increasing:
        problems.append("dates are not sorted")
    return problems


forecast, is_mock = load()

st.title("Seoul public bikes - expected demand, next 14 days")
st.caption("Index: 100 = a typical day over the last 365 days. "
           "The tool ranks days; the planner decides.")

if is_mock:
    source = ("the forecast itself is mock data"
              if config.forecast_path().parent == config.MOCK
              else "the model was trained on mock data/mock/daily.csv")
    st.error("SYNTHETIC DATA - these are not real predictions: "
             f"{source}. Do not use them in the report, slides or video.",
             icon=":material/warning:")

problems = contract_problems(forecast)
if problems:
    st.error("forecast.csv breaks the contract in CONTRACTS.md: "
             + "; ".join(problems), icon=":material/error:")
    st.stop()

st.markdown(
    " &nbsp; ".join(
        f'<span style="background:{COLOUR[f][0]};color:{COLOUR[f][1]};'
        f'border-radius:4px;padding:2px 8px;font-size:13px">{f}</span> {meaning}'
        for f, meaning in [
            ("MAINTAIN", f"quiet (index < {config.MAINTAIN_BELOW}): send maintenance"),
            ("NORMAL", "usual crews"),
            ("REINFORCE", f"busy (index > {config.REINFORCE_ABOVE}): add rebalancing"),
        ]),
    unsafe_allow_html=True,
)


def cell(row: pd.Series) -> None:
    bg, fg = COLOUR[row["flag"]]
    st.markdown(
        f"""<div style="background:{bg};color:{fg};border-radius:8px;
             padding:10px;text-align:center;min-height:118px">
          <div style="font-size:12px;opacity:.75">{row['date']:%a %d %b}</div>
          <div style="font-size:30px;font-weight:600;line-height:1.3">{row['index']}</div>
          <div style="font-size:11px;opacity:.75">80%: {row['lo80']:,}–{row['hi80']:,}</div>
          <div style="font-size:11px;font-weight:600;margin-top:4px">{LABEL[row['flag']]}</div>
        </div>""",
        unsafe_allow_html=True,
    )


for week_start in range(0, len(forecast), 7):
    week = forecast.iloc[week_start:week_start + 7]
    for col, (_, row) in zip(st.columns(7), week.iterrows()):
        with col:
            cell(row)
    st.write("")

st.divider()
left, right = st.columns([2, 1])
with left:
    st.subheader("Predicted rentals")
    st.line_chart(forecast.set_index("date")[["lo80", "yhat", "hi80"]])
with right:
    st.subheader("Flagged days")
    flagged = forecast[forecast["flag"] != "NORMAL"]
    st.dataframe(flagged[["date", "index", "flag"]], hide_index=True,
                 width="stretch",
                 column_config={"date": st.column_config.DateColumn(
                     format="ddd DD MMM")})
    st.caption(f"MAINTAIN below index {config.MAINTAIN_BELOW}, "
               f"REINFORCE above {config.REINFORCE_ABOVE}.")

with st.expander("Sources and limits"):
    st.markdown("""
- Rentals: Seoul Open Data Plaza, Ddareungi daily usage (KOGL type 1).
- Weather: Open-Meteo (CC BY 4.0, non-commercial).
- Trained on observed weather, used on forecast weather, which is less accurate.
- Rentals are not unmet demand: an empty station hides it.
- One city, no event data.
""")
