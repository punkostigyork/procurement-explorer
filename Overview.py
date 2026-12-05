"""Overview page: headline numbers and trends of Hungarian public procurement risk indicators."""
import pandas as pd
import plotly.express as px
import streamlit as st

from src.data import (FLAG_LABELS, PARTIAL_YEAR, SERIES_COLORS, load_tenders,
                      sidebar_filters, year_label)
from src.flags import FLAGS

st.set_page_config(page_title="Procurement Explorer", layout="wide")

st.title("Hungarian Public Procurement Explorer")
st.markdown(
    "Awarded public contracts in Hungary, 2021–2026, scored with six corruption-risk "
    "indicators and an anomaly model. Each row is one award: a lot and its winning supplier."
)
st.info(
    "These are **risk indicators**, not evidence of corruption. A flagged tender is a "
    "reason to look closer, nothing more."
)

df = sidebar_filters(load_tenders())
if df.empty:
    st.warning("No awards match the current filters.")
    st.stop()

# ---- Headline numbers ----
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Awards", f"{len(df):,}")
c2.metric("Tenders", f"{df['tender_id'].nunique():,}")
c3.metric("Total value", f"€{df['value_eur'].sum() / 1e9:.1f} bn")
c4.metric("Single-bid rate", f"{df['flag_single_bid'].mean():.1%}")
c5.metric("Mean risk index (CRI)", f"{df['cri'].mean():.3f}")

# ---- Yearly aggregates ----
by_year = (
    df.groupby("year")
    .agg(
        awards=("award_id", "size"),
        value_bn=("value_eur", lambda s: s.sum() / 1e9),
        single_bid=("flag_single_bid", "mean"),
        cri=("cri", "mean"),
    )
    .reset_index()
)
by_year["Year"] = by_year["year"].map(year_label)

left, right = st.columns(2)

with left:
    st.subheader("Contract value by year")
    fig = px.bar(
        by_year, x="Year", y="value_bn",
        color_discrete_sequence=[SERIES_COLORS[0]],
        labels={"value_bn": "Total value (bn EUR)"},
        hover_data={"awards": ":,", "value_bn": ":.2f"},
    )
    fig.update_layout(template="plotly_white", height=360, margin=dict(t=10, b=10),
                      xaxis_title=None)
    st.plotly_chart(fig, width="stretch")

with right:
    st.subheader("Single bidding and risk index by year")
    rates = by_year.melt(
        id_vars=["Year"], value_vars=["single_bid", "cri"],
        var_name="Measure", value_name="Share",
    )
    rates["Measure"] = rates["Measure"].map(
        {"single_bid": "Single-bid rate", "cri": "Mean CRI (share of flags raised)"}
    )
    fig = px.line(
        rates, x="Year", y="Share", color="Measure", markers=True,
        color_discrete_sequence=SERIES_COLORS,
    )
    fig.update_traces(line_width=2, marker_size=8)
    fig.update_layout(template="plotly_white", height=360, margin=dict(t=10, b=10),
                      xaxis_title=None, yaxis_tickformat=".0%", legend_title=None,
                      legend=dict(orientation="h", y=-0.2))
    # Start at 0 so year-to-year changes are not visually exaggerated
    fig.update_yaxes(range=[0, rates["Share"].max() * 1.15])
    st.plotly_chart(fig, width="stretch")

# ---- Flag rates by year ----
st.subheader("How often each red flag fires, by year")
flag_rates = df.groupby("year")[FLAGS].mean().reset_index()
flag_rates["Year"] = flag_rates["year"].map(year_label)
flag_long = flag_rates.melt(id_vars=["Year"], value_vars=FLAGS,
                            var_name="Flag", value_name="Rate")
flag_long["Flag"] = flag_long["Flag"].map(FLAG_LABELS)
fig = px.line(
    flag_long, x="Year", y="Rate", color="Flag", markers=True,
    color_discrete_sequence=SERIES_COLORS,
    category_orders={"Flag": list(FLAG_LABELS.values())},
)
fig.update_traces(line_width=2, marker_size=8)
fig.update_layout(template="plotly_white", height=420, margin=dict(t=10, b=10),
                  xaxis_title=None, yaxis_title="Share of awards flagged (where computable)",
                  yaxis_tickformat=".0%", legend_title=None)
fig.update_yaxes(range=[0, flag_long["Rate"].max() * 1.15])
st.plotly_chart(fig, width="stretch")

st.caption(
    f"{PARTIAL_YEAR} covers awards up to the data export in November {PARTIAL_YEAR}. "
    "'No call published' is not computed for awards from June 2025: the source's "
    "call-notice linkage breaks there. Short-submission and decision-period flags mark the "
    "most extreme 10% within the same procedure type and year."
)

with st.expander("Yearly numbers as a table"):
    table = by_year[["Year", "awards", "value_bn", "single_bid", "cri"]].rename(columns={
        "awards": "Awards", "value_bn": "Value (bn EUR)",
        "single_bid": "Single-bid rate", "cri": "Mean CRI",
    })
    st.dataframe(table.round(3), hide_index=True, width="stretch")