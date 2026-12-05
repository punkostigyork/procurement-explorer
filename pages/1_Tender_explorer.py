"""Tender explorer: search, sort and inspect individual awards and their red flags."""
import pandas as pd
import streamlit as st

from src.data import FLAG_LABELS, load_tenders, sidebar_filters
from src.explain import reasons
from src.flags import FLAGS

st.set_page_config(page_title="Tender explorer", layout="wide")

MAX_ROWS = 1000
LOW_EVIDENCE_MAX_FLAGS = 2   # a CRI based on this many flags or fewer is shown as low evidence
# Primary sort column plus a tie-breaker, both descending
SORT_OPTIONS = {
    "Risk index (CRI)": ["cri", "anomaly_pct"],
    "Anomaly score": ["anomaly_pct", "cri"],
    "Value": ["value_eur", "cri"],
    "Most recent": ["award_date", "cri"],
}
TABLE_COLS = ["award_date", "title", "buyer_name", "supplier_name", "value_eur",
              "procedure_type", "bids_count", "cri", "n_flags_available", "anomaly_pct"]


def fmt_eur(v) -> str:
    if pd.isna(v):
        return "unknown"
    if v >= 1e6:
        return f"€{v / 1e6:,.1f} M"
    return f"€{v:,.0f}"


def fmt_date(v) -> str:
    return "unknown" if pd.isna(v) else pd.Timestamp(v).strftime("%Y-%m-%d")


def fmt_days(v) -> str:
    return "unknown" if pd.isna(v) else f"{int(v)} days"


def flag_status(v) -> str:
    if pd.isna(v):
        return "Not computable"
    return "Raised" if v == 1 else "Not raised"


st.title("Tender explorer")
st.markdown(
    "Search awarded contracts, sort them by risk, and select a row to see which red flags "
    "it raised and what makes it unusual. Each row is one award: a lot and its winning supplier."
)

df = sidebar_filters(load_tenders())

c1, c2 = st.columns([3, 1])
query = c1.text_input("Search title, buyer or supplier",
                      placeholder="e.g. kórház, MÁV, Duna Aszfalt")
sort_label = c2.selectbox("Sort by", list(SORT_OPTIONS))

if query.strip():
    q = query.strip()
    match = (
        df["title"].str.contains(q, case=False, na=False, regex=False)
        | df["buyer_name"].str.contains(q, case=False, na=False, regex=False)
        | df["supplier_name"].str.contains(q, case=False, na=False, regex=False)
    )
    df = df[match]

df = df.sort_values(SORT_OPTIONS[sort_label], ascending=False, na_position="last")
view = df.head(MAX_ROWS).reset_index(drop=True)

st.caption(f"{len(df):,} awards match; showing the first {len(view):,}.")

event = st.dataframe(
    view[TABLE_COLS],
    hide_index=True,
    width="stretch",
    height=420,
    on_select="rerun",
    selection_mode="single-row",
    column_config={
        "award_date": st.column_config.DateColumn("Award date", format="YYYY-MM-DD"),
        "title": st.column_config.TextColumn("Title", width="large"),
        "buyer_name": st.column_config.TextColumn("Buyer", width="medium"),
        "supplier_name": st.column_config.TextColumn("Supplier", width="medium"),
        "value_eur": st.column_config.NumberColumn("Value (EUR)", format="%.0f"),
        "procedure_type": st.column_config.TextColumn("Procedure"),
        "bids_count": st.column_config.NumberColumn("Bids", format="%d"),
        "cri": st.column_config.ProgressColumn(
            "Risk index (CRI)", min_value=0.0, max_value=1.0, format="%.2f"),
        "n_flags_available": st.column_config.NumberColumn(
            "Flags computable", format="%d of 6",
            help="How many of the six flags could be computed. A CRI based on few flags "
                 "rests on little evidence."),
        "anomaly_pct": st.column_config.ProgressColumn(
            "Anomaly percentile", min_value=0.0, max_value=1.0, format="%.2f"),
    },
)

st.download_button(
    f"Download these {len(view):,} rows (CSV)",
    view[TABLE_COLS + FLAGS].to_csv(index=False).encode("utf-8"),
    file_name="procurement_awards.csv",
    mime="text/csv",
)

selected = event.selection.rows
if not selected:
    st.info("Select a row in the table to see its details, red flags and what makes it unusual.")
    st.stop()

r = view.iloc[selected[0]]
n_flags = int(r["n_flags_available"])
low_evidence = n_flags <= LOW_EVIDENCE_MAX_FLAGS

st.divider()
st.subheader(r["title"])

m1, m2, m3, m4 = st.columns(4)
m1.metric("Value", fmt_eur(r["value_eur"]))
m2.metric("Bids received", "unknown" if pd.isna(r["bids_count"]) else int(r["bids_count"]))
m3.metric(
    "Risk index (CRI)" + (" · low evidence" if low_evidence else ""),
    "n/a" if pd.isna(r["cri"]) else f"{r['cri']:.2f}",
    help=f"Based on {n_flags} of 6 flags.",
)
m4.metric("Anomaly percentile", "n/a" if pd.isna(r["anomaly_pct"]) else f"{r['anomaly_pct']:.0%}")

if low_evidence:
    st.warning(
        f"Low evidence: this risk index is based on only {n_flags} of 6 flags. The others "
        "could not be computed (missing dates, or a buyer with fewer than 3 tenders), so "
        "read the score with caution."
    )

# ---- Why is this award unusual? ----
st.markdown("**Why is this award unusual?**")
peer_text = (f"Compared with {int(r['peer_size']):,} similar awards "
             f"(peer group: {r['peer_group']}).") if pd.notna(r["peer_size"]) else ""
award_reasons = reasons(r)
if award_reasons:
    st.markdown(peer_text + "\n" + "\n".join(f"- {s}" for s in award_reasons))
else:
    st.markdown(
        peer_text + " No single feature is extreme for its peer group; any unusualness "
        "comes from the combination of features."
    )
st.caption(
    "Peer comparison of six key features within the same procedure type and market "
    "(CPV division). It is a plain-language approximation: the anomaly model weighs all "
    "features together."
)

left, right = st.columns(2)

with left:
    st.markdown("**Award facts**")
    share = r["supplier_share"]
    facts = pd.DataFrame({
        "Field": ["Buyer", "Buyer type", "Supplier", "Procedure", "CPV code", "Year",
                  "Call published", "Bid deadline", "Award date",
                  "Submission period", "Decision period",
                  "Supplier's share of buyer spending", "Value source"],
        "Value": [
            r["buyer_name"], r["buyer_type"], r["supplier_name"], r["procedure_type"],
            r["cpv"], str(r["year"]),
            fmt_date(r["call_date"]), fmt_date(r["bid_deadline"]), fmt_date(r["award_date"]),
            fmt_days(r["submission_days"]), fmt_days(r["decision_days"]),
            "unknown" if pd.isna(share) else f"{share:.0%}",
            f"{r['value_source']}{' (flagged as suspect)' if r['value_suspect'] else ''}",
        ],
    })
    st.dataframe(facts, hide_index=True, width="stretch")

with right:
    st.markdown("**Red flags**")
    flags = pd.DataFrame({
        "Flag": [FLAG_LABELS[f] for f in FLAGS],
        "Status": [flag_status(r[f]) for f in FLAGS],
    })
    st.dataframe(flags, hide_index=True, width="stretch")
    st.caption(
        f"Risk index (CRI) = share of computable flags that are raised "
        f"({n_flags} of 6 computable for this award). The concentration flag needs a buyer "
        "with at least 3 tenders, so it can be 'Not computable' even when the supplier's "
        "share is shown above."
    )

if isinstance(r["notice_url"], str) and r["notice_url"].startswith("http"):
    st.link_button("Open the official award notice", r["notice_url"])