"""Model and method: indicator definitions, anomaly-model evaluation, ablation, limitations."""
import pandas as pd
import plotly.express as px
import streamlit as st

from src.data import FLAG_LABELS, SERIES_COLORS, load_eval
from src.flags import FLAGS

st.set_page_config(page_title="Model and method", layout="wide")

VARIANT_LABELS = {
    "A_missing_on": "A: with missing-value indicators",
    "B_missing_off": "B: without indicators (final)",
    "C_no_procedure": "C: without procedure type",
}

ev = load_eval()
final = ev["final"]
final_name = ev["model"]["final_variant"]

st.title("Model and method")
st.markdown(
    "How the risk indicators are defined, how the anomaly model was evaluated without labels, "
    "and which data-quality decisions shaped the results."
)

# ---- 1. Indicators ----
st.header("1. Red-flag indicators")
st.markdown(
    "Each award gets up to six binary flags. The **risk index (CRI)** is the share of "
    "*computable* flags that are raised, so a missing field lowers coverage, not the score."
)
st.dataframe(
    pd.DataFrame({
        "Flag": list(FLAG_LABELS.values()),
        "Definition": [
            "Only one bid received",
            "Negotiated (with or without publication), outright award, approaching bidders, other",
            "No call for tender published (source indicator; not computed from June 2025)",
            "Shortest 10% of call-to-deadline periods within the same procedure type and year",
            "Shortest or longest 10% of deadline-to-award periods, same procedure type and year",
            "Supplier holds over 50% of the buyer's spending; buyer has at least 3 tenders",
        ],
        "Why it signals risk": [
            "No real competition took place",
            "Fewer firms could take part",
            "The market was not informed",
            "Only insiders can prepare a bid in time",
            "Rushed or stalled evaluation",
            "Possible favoritism",
        ],
    }),
    hide_index=True, width="stretch",
)

# ---- 2. Final model ----
st.header("2. Anomaly model")
st.markdown(
    f"An **Isolation Forest** ({ev['model']['n_estimators']} trees, contamination "
    f"{ev['model']['contamination']:.0%}, seed {ev['model']['random_state']}) scores how unusual "
    f"each of the {ev['model']['n_rows']:,} awards is, from value, timing, concentration, market "
    "and buyer features. **Bid count and the flags are not model inputs**, so single bidding and "
    "the CRI can serve as independent checks, since there are no ground-truth corruption labels."
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Spearman ρ (anomaly vs CRI)", f"{final['spearman_vs_cri']:.2f}")
k2.metric("Single-bid lift, top 5%", f"{final['single_bid_lift']:.2f}×",
          help=f"Single-bid rate among the top 5% anomalies is {final['single_bid_rate_top']:.1%}, "
               f"against {ev['single_bid_rate_overall']:.1%} overall.")
k3.metric("Single-bid lift, open procedures only", f"{final['single_bid_lift_open']:.2f}×",
          help=f"Based on {final['n_top_open']} open-procedure awards in the top 5%.")
k4.metric("LogReg single-bid AUC (2025)", f"{final['logreg_auc_2025']:.2f}",
          help="Secondary supervised check: predict single bidding from the same features, "
               "train 2021–2024, test 2025.")

st.markdown(
    "**Reading:** the anomaly score agrees moderately with the rule-based index, and its top 5% "
    "are single-bid about 1.6 times as often as average. Within open procedures it does **not** "
    "find more single bidding, so it is a **complementary 'unusualness' ranking**, not a "
    "corruption detector."
)

# ---- 3. Ablation ----
st.header("3. Ablation: which features drive the anomalies?")
abl = pd.DataFrame(ev["ablation"]).T
abl.index = abl.index.map(VARIANT_LABELS)
st.dataframe(
    abl[["n_features", "spearman_vs_cri", "single_bid_lift", "single_bid_lift_open",
         "n_top_open", "logreg_auc_2025"]].rename(columns={
        "n_features": "Features",
        "spearman_vs_cri": "Spearman vs CRI",
        "single_bid_lift": "Single-bid lift",
        "single_bid_lift_open": "Lift, open only",
        "n_top_open": "Open awards in top 5%",
        "logreg_auc_2025": "LogReg AUC 2025",
    }),
    width="stretch",
)

lifts = pd.DataFrame({VARIANT_LABELS[k]: v["flag_lifts"] for k, v in ev["ablation"].items()})
lifts.index = lifts.index.map(FLAG_LABELS)
lifts_long = lifts.reset_index(names="Flag").melt(
    id_vars="Flag", var_name="Variant", value_name="Lift")
fig = px.bar(
    lifts_long, x="Flag", y="Lift", color="Variant", barmode="group", log_y=True,
    color_discrete_sequence=SERIES_COLORS,
    category_orders={"Flag": list(FLAG_LABELS.values()),
                     "Variant": list(VARIANT_LABELS.values())},
    hover_data={"Lift": ":.2f"},
)
fig.add_hline(y=1, line_dash="dash", line_color="#666666",
              annotation_text="1× = no lift", annotation_position="top left")
fig.update_layout(template="plotly_white", height=420, margin=dict(t=10, b=10),
                  xaxis_title=None, yaxis_title="Flag rate in top 5% ÷ overall rate (log)",
                  legend_title=None, legend=dict(orientation="h", y=-0.25))
st.plotly_chart(fig, width="stretch")

st.markdown(
    "- **A** isolates **data gaps**: missing-value indicators make rare missing fields look "
    "anomalous (highest no-call lift, few open procedures in the top 5%).\n"
    "- **B** isolates **unusual procedures**: negotiated procedures dominate the top 5%, which "
    "gives the best agreement with the CRI. This is the final model.\n"
    "- **C** isolates **large or unusual construction projects**: without procedure type, the "
    "top anomalies have many bids, so the single-bid lift falls below 1.\n\n"
    "The aggregate metrics are stable, but the exact top-10 list changes with small settings "
    "such as feature order, so the list below should be read as examples."
)

# ---- 4. Top 10 ----
st.header("4. Top 10 anomalies of the final model (one per tender)")
top10 = pd.DataFrame(ev["top10"])
st.dataframe(
    top10[["year", "title", "buyer_name", "supplier_name", "value_eur", "procedure_type",
           "bids_count", "cri"]],
    hide_index=True, width="stretch",
    column_config={
        "year": st.column_config.NumberColumn("Year", format="%d"),
        "title": st.column_config.TextColumn("Title", width="large"),
        "buyer_name": "Buyer",
        "supplier_name": "Supplier",
        "value_eur": st.column_config.NumberColumn("Value (EUR)", format="%.0f"),
        "procedure_type": "Procedure",
        "bids_count": st.column_config.NumberColumn("Bids", format="%d"),
        "cri": st.column_config.NumberColumn("CRI", format="%.2f"),
    },
)

# ---- 5. Data-quality decisions ----
st.header("5. Data-quality decisions")
st.markdown(
    "- **One row per award** (lot × winning supplier), from the OpenTender Hungary export, "
    "2021–2026, awarded lots only.\n"
    "- **Consortia and joint purchases:** a bid's price was first counted once per consortium "
    "member and per joint buyer, which inflated totals about twofold. Each bid's price is now "
    "split evenly across the rows that share it.\n"
    "- **Suspect values:** awards above 100 × the median of their CPV division are marked, not "
    "removed. Most are real megaprojects; a few look like data errors.\n"
    "- **Per-year thresholds:** short-submission and decision-period flags compare tenders "
    "within the same procedure type *and year*, so year-level shifts do not inflate them.\n"
    "- **No-call flag cut at June 2025:** from that month, open procedures (which legally "
    "require a call) suddenly lack a linked call in 30–65% of cases while the open-procedure "
    "share stays stable. That points to a source linkage gap, not to behaviour; the "
    "hypothesis of a policy change after the 2026 change of government was tested against "
    "the monthly data and rejected.\n"
    "- **Dependency uses distinct tenders:** joint purchases split into many lots made small "
    "institutions look fully dependent on one supplier."
)

# ---- 6. Limitations ----
st.header("6. Limitations")
st.markdown(
    "- These are **risk indicators**, not evidence of wrongdoing. Some single bidding is "
    "structural, e.g. in energy markets with few licensed suppliers.\n"
    "- Coverage is limited to what OpenTender links and publishes; 2026 runs to the November "
    "export, and recent call notices are incompletely linked.\n"
    "- Organization matching relies on source IDs and normalized names, without full entity "
    "resolution.\n"
    "- Value-based concentration is sensitive to single very large or erroneous contracts.\n"
    "- The anomaly model has no labels; its evaluation uses proxies (CRI, single bidding)."
)