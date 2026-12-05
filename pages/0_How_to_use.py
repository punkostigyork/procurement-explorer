"""User guide: how to use the site and how to read its numbers."""
import pandas as pd
import streamlit as st

from src.data import FLAG_LABELS
from src.relationships import DESCRIPTIONS, TYPES

st.set_page_config(page_title="How to use", layout="wide")

st.title("How to use this site")
st.markdown(
    "This site helps you find Hungarian public contracts (2021–2026) that **deserve a closer "
    "look**. It does not decide whether anything is corrupt. It combines six red-flag rules, an "
    "anomaly model and a buyer–supplier network, and explains each result in plain language."
)
st.info(
    "Every score here is a **risk indicator**: a reason to look closer, never proof. Many "
    "flagged contracts have ordinary explanations, such as an energy market with only one "
    "licensed supplier."
)

# ---- Walkthroughs ----
st.header("Three ways to start")

st.subheader("1. Find the riskiest contracts in a market")
st.markdown(
    "1. In the sidebar, pick a **CPV division** (the market; e.g. 45 = construction, "
    "72 = IT services, 33 = medical equipment) and optionally a **year range**.\n"
    "2. Open **Tender explorer** and sort by **Risk index (CRI)**.\n"
    "3. Check the **Flags computable** column: a CRI of 1.00 based on 2 of 6 flags is much "
    "weaker evidence than 0.80 based on 5 of 6.\n"
    "4. Click a row to see which flags fired and **why the award is unusual** compared with "
    "similar awards.\n"
    "5. Use **Open the official award notice** to read the source document."
)

st.subheader("2. Check one buyer or supplier")
st.markdown(
    "1. Open **Network**, choose **Buyer** or **Supplier**, and pick the organization "
    "(type in the dropdown to search).\n"
    "2. Read the headline numbers: how many partners, what share the **top partner** gets, "
    "and the mean CRI.\n"
    "3. **Hover the middle of a line** to read that relationship's story, or filter to "
    "**Repeat winner** only.\n"
    "4. In the **Partners** table, compare the value share with the number of tenders: a "
    "high share from one large contract means something different from many tenders won.\n"
    "5. A yellow warning means the organization sits in a **small isolated cluster** that "
    "only contracts within itself."
)

st.subheader("3. Understand the big picture")
st.markdown(
    "1. **Overview** shows totals and how single bidding and each red flag change by year.\n"
    "2. Use the sidebar filters to compare, e.g. buyer types or procedure types.\n"
    "3. **Model and method** explains how the scores are computed, how well the anomaly model "
    "works, and the data-quality decisions behind the numbers."
)

# ---- How to read the numbers ----
st.header("How to read the numbers")

st.markdown(
    "- **Award:** one awarded lot and its winning supplier. A tender with 3 lots, or a lot "
    "won by a consortium of 2 companies, gives several awards.\n"
    "- **Risk index (CRI), 0 to 1:** the share of the six red flags that are raised, counting "
    "only the flags that could be computed. 0.5 means half of the computable flags fired.\n"
    "- **Flags computable / low evidence:** some flags need data that is missing (e.g. dates). "
    "A CRI based on 2 or fewer flags is marked **low evidence**.\n"
    "- **Anomaly percentile, 0 to 1:** how unusual the award is overall compared with all "
    "awards, from a machine-learning model (Isolation Forest). 0.99 = more unusual than 99% of "
    "awards. *Unusual* is not the same as *risky*: a very large construction project can be "
    "unusual and perfectly normal.\n"
    "- **Why is this award unusual?** Up to three features where the award is extreme (below "
    "the 10th or above the 90th percentile) compared with **similar awards**: same procedure "
    "type and market.\n"
    "- **Network colours:** blue circles are buyers, orange squares are suppliers; node size "
    "shows total contract value; line colour shows the pair's mean CRI (grey below 0.2, "
    "yellow 0.2–0.4, red 0.4 or more)."
)

st.subheader("The six red flags")
st.dataframe(
    pd.DataFrame({
        "Flag": list(FLAG_LABELS.values()),
        "Raised when": [
            "Only one bid was received",
            "The procedure limits who can bid (negotiated, outright award, approaching bidders)",
            "No call for tender was published (not computed for awards from June 2025)",
            "The bidding window is among the shortest 10% for that procedure type and year",
            "The time to decide is among the shortest or longest 10% (same procedure, year)",
            "The supplier gets over 50% of the buyer's spending (buyer with 3+ tenders)",
        ],
    }),
    hide_index=True, width="stretch",
)

st.subheader("Relationship types (Network page)")
st.dataframe(
    pd.DataFrame({"Type": TYPES, "Meaning": [DESCRIPTIONS[t] for t in TYPES]}),
    hide_index=True, width="stretch",
)

# ---- Glossary ----
st.header("Glossary")
st.dataframe(
    pd.DataFrame({
        "Term": [
            "OPEN", "RESTRICTED", "NEGOTIATED_WITH_PUBLICATION",
            "NEGOTIATED_WITHOUT_PUBLICATION", "APPROACHING_BIDDERS", "OUTRIGHT_AWARD",
            "DPS_PURCHASE", "CPV division", "HHI (buyer concentration)", "Lift",
        ],
        "Meaning": [
            "Open procedure: anyone can bid after a public call",
            "Anyone can apply, but only pre-selected firms may bid",
            "Negotiation with firms after a public notice",
            "Negotiation with chosen firms without a public notice",
            "The buyer directly invites selected firms to bid",
            "Contract awarded directly to one firm",
            "Purchase within a dynamic purchasing system (an open electronic list of suppliers)",
            "The first two digits of the EU product code (CPV): the market, e.g. 45 = construction",
            "0 to 1; how concentrated a buyer's spending is across suppliers (1 = one supplier)",
            "How many times more often something occurs in a group than overall (1× = no difference)",
        ],
    }),
    hide_index=True, width="stretch",
)

# ---- Limits ----
st.header("What this site cannot tell you")
st.markdown(
    "- Whether a contract was **actually** corrupt: only that it shows patterns that are more "
    "common in risky procurement.\n"
    "- Anything outside the source data: OpenTender publishes what it can link, and recent "
    "call notices are incompletely linked.\n"
    "- Who owns a company or how organizations are related: matching uses IDs and names only.\n\n"
    "Data: OpenTender (Government Transparency Institute), Hungary export, CC BY-NC-SA 4.0."
)