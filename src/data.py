"""Shared data loading, labels, colors and sidebar filters for the Streamlit pages."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

DATA = Path(__file__).resolve().parents[1] / "data" / "processed"

PARTIAL_YEAR = 2026
PARTIAL_LABEL = "2026 (to Nov)"

FLAG_LABELS = {
    "flag_single_bid": "Single bid",
    "flag_non_open": "Non-open procedure",
    "flag_no_call": "No call published",
    "flag_short_submission": "Short submission period",
    "flag_decision_period": "Unusual decision period",
    "flag_concentration": "Concentrated buyer-supplier tie",
}

# Categorical series colors, assigned in this fixed order (validated palette, light mode)
SERIES_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17",
                 "#6a4ce2", "#ec4647"]

FILTER_KEYS = ["f_years", "f_procedure", "f_buyer_type", "f_cpv", "f_min_cri"]


@st.cache_data
def load_tenders() -> pd.DataFrame:
    """Awards with their anomaly scores and peer-comparison columns."""
    df = pd.read_parquet(DATA / "tenders.parquet")
    scores = pd.read_parquet(DATA / "scores.parquet")
    explanations = pd.read_parquet(DATA / "explanations.parquet")
    return (df.merge(scores, on="award_id", how="left")
              .merge(explanations, on="award_id", how="left"))


@st.cache_data
def load_edges() -> pd.DataFrame:
    return pd.read_parquet(DATA / "edges.parquet")


@st.cache_data
def load_nodes() -> pd.DataFrame:
    return pd.read_parquet(DATA / "nodes.parquet")


@st.cache_data
def load_eval() -> dict:
    return json.loads((DATA / "eval.json").read_text())


def year_label(year: int) -> str:
    return PARTIAL_LABEL if year == PARTIAL_YEAR else str(year)


def _keep_filter_state() -> None:
    """Streamlit drops widget state when you switch pages; re-assigning keeps it."""
    for key in FILTER_KEYS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def sidebar_filters(df: pd.DataFrame) -> pd.DataFrame:
    """Draw the shared sidebar filters and return the filtered awards."""
    _keep_filter_state()
    st.sidebar.header("Filters")

    years = sorted(df["year"].dropna().unique().tolist())
    y0, y1 = st.sidebar.select_slider(
        "Years", options=years, value=(years[0], years[-1]), key="f_years"
    )
    procedures = st.sidebar.multiselect(
        "Procedure type", sorted(df["procedure_type"].dropna().unique()),
        key="f_procedure", placeholder="All",
    )
    buyer_types = st.sidebar.multiselect(
        "Buyer type", sorted(df["buyer_type"].dropna().unique()),
        key="f_buyer_type", placeholder="All",
    )
    cpvs = st.sidebar.multiselect(
        "CPV division (first 2 digits)", sorted(df["cpv_division"].dropna().unique()),
        key="f_cpv", placeholder="All",
    )
    min_cri = st.sidebar.slider(
        "Minimum risk index (CRI)", 0.0, 1.0, 0.0, 0.05, key="f_min_cri"
    )

    mask = df["year"].between(y0, y1)
    if procedures:
        mask &= df["procedure_type"].isin(procedures)
    if buyer_types:
        mask &= df["buyer_type"].isin(buyer_types)
    if cpvs:
        mask &= df["cpv_division"].isin(cpvs)
    if min_cri > 0:
        mask &= df["cri"].fillna(0).ge(min_cri)

    st.sidebar.caption(f"{int(mask.sum()):,} of {len(df):,} awards selected")
    st.sidebar.caption(
        "Data: OpenTender (Government Transparency Institute), Hungary, "
        "CC BY-NC-SA 4.0. Risk indicators are not proof of wrongdoing."
    )
    return df[mask]