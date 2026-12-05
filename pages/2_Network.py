"""Network: buyer-supplier graph around a selected organization."""
import math

import networkx as nx
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.data import SERIES_COLORS, load_edges, load_nodes
from src.relationships import DESCRIPTIONS, TYPES

st.set_page_config(page_title="Network", layout="wide")

BUYER_COLOR = SERIES_COLORS[0]      # blue
SUPPLIER_COLOR = SERIES_COLORS[1]   # orange
# Edge color by the pair's mean risk index
RISK_BANDS = [
    ("Pair CRI below 0.2", 0.0, 0.2, "#c4c4c4"),
    ("Pair CRI 0.2 to 0.4", 0.2, 0.4, "#f2a600"),
    ("Pair CRI 0.4 or more", 0.4, 1.01, "#ec4647"),
]
HOP2_PER_PARTNER = 5
SMALL_CLUSTER_MAX = 100


def fmt_eur(v) -> str:
    if pd.isna(v):
        return "unknown"
    if v >= 1e9:
        return f"€{v / 1e9:,.2f} bn"
    if v >= 1e6:
        return f"€{v / 1e6:,.1f} M"
    return f"€{v:,.0f}"


def fmt_num(v, fmt: str = "{:,.0f}") -> str:
    return "n/a" if pd.isna(v) else fmt.format(v)


def edge_hover(row: pd.Series) -> str:
    """Plain-language summary of one buyer-supplier relationship."""
    return (
        f"<b>{row['buyer_name']}</b><br>→ <b>{row['supplier_name']}</b><br>"
        f"<i>{row['relationship_type']}</i><br>"
        f"Tenders won: {fmt_num(row['n_tenders'])} "
        f"({fmt_num(row['tender_share_of_buyer'], '{:.0%}')} of the buyer's tenders)<br>"
        f"Contracts: {fmt_num(row['n_contracts'])}<br>"
        f"Value: {fmt_eur(row['value_eur'])} "
        f"({fmt_num(row['share_of_buyer'], '{:.0%}')} of the buyer's spending)<br>"
        f"Single-bid share: {fmt_num(row['single_bid_share'], '{:.0%}')}<br>"
        f"Mean CRI: {fmt_num(row['mean_cri'], '{:.2f}')}<br>"
        f"Years: {fmt_num(row['first_year'], '{:.0f}')}–{fmt_num(row['last_year'], '{:.0f}')}"
    )


st.title("Buyer–supplier network")
st.markdown(
    "Pick a buyer or a supplier to see who it contracts with. Node size shows total contract "
    "value, and edge color shows the mean risk index (CRI) of the pair's contracts. "
    "**Hover the middle of a line** to see what kind of relationship it is."
)
st.sidebar.caption(
    "The network covers all years, 2021–2026. The filters on the other pages do not apply here."
)

edges = load_edges().copy()
nodes = load_nodes().copy()

# Some organizations have no name in the source data: fall back to their id
nodes["name"] = nodes["name"].fillna("(unnamed) " + nodes["org_id"].astype(str))
edges["buyer_name"] = edges["buyer_name"].fillna("(unnamed) " + edges["buyer_id"].astype(str))
edges["supplier_name"] = edges["supplier_name"].fillna(
    "(unnamed) " + edges["supplier_key"].astype(str))
node_info = nodes.set_index("node")

with st.expander("What do the relationship types mean?"):
    st.markdown("\n".join(f"- **{t}:** {DESCRIPTIONS[t]}" for t in TYPES))
    st.caption(
        "Types are judged from the buyer's side. For buyers with only a few tenders, almost any "
        "contract is a large share of their spending, so 'One large contract' is common there."
    )

c1, c2, c3 = st.columns([1, 3, 1])
role = c1.radio("Organization type", ["Buyer", "Supplier"], horizontal=True)
candidates = nodes[nodes["role"] == role.lower()].sort_values("n_tenders", ascending=False)
labels = dict(zip(
    candidates["node"],
    candidates["name"] + " (" + candidates["n_tenders"].fillna(0).astype(int).astype(str) + " tenders)",
))
selected = c2.selectbox(
    "Organization (most active first)",
    list(labels),
    format_func=lambda n: labels[n],
    key=f"org_{role}",   # separate state per role, so switching never keeps a stale choice
)
max_partners = c3.slider("Max partners shown", 5, 100, 30, 5)

f1, f2 = st.columns([3, 2])
types_shown = f1.multiselect("Relationship types shown", TYPES, default=TYPES)
two_hop = f2.checkbox(
    f"Also show each partner's other partners (top {HOP2_PER_PARTNER} by value, 2 hops)",
    value=False,
)

own_col = "buyer_node" if role == "Buyer" else "supplier_node"
other_col = "supplier_node" if role == "Buyer" else "buyer_node"

all_direct = edges[edges[own_col] == selected]
ego = (
    all_direct[all_direct["relationship_type"].isin(types_shown)]
    .sort_values("value_eur", ascending=False, na_position="last")
    .head(max_partners)
)
if ego.empty:
    st.info("No relationships of the selected types for this organization.")
    st.stop()

parts = [ego]
if two_hop:
    partners = ego[other_col].unique()
    hop = edges[edges[other_col].isin(partners) & (edges[own_col] != selected)]
    hop = hop[hop["relationship_type"].isin(types_shown)]
    hop = (hop.sort_values("value_eur", ascending=False, na_position="last")
              .groupby(other_col).head(HOP2_PER_PARTNER))
    parts.append(hop)
sub = pd.concat(parts).drop_duplicates(["buyer_node", "supplier_node"])

# ---- Headline numbers ----
me = node_info.loc[selected]
m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric("Tenders", fmt_num(me["n_tenders"]))
m2.metric("Partners", fmt_num(me["degree"]))
m3.metric("Total value", fmt_eur(me["value_eur"]))
m4.metric("Top partner's share", fmt_num(me["top_partner_share"], "{:.0%}"))
m5.metric("Mean CRI", fmt_num(me["mean_cri"], "{:.2f}"))
m6.metric("Cluster size", fmt_num(me["component_size"]))

type_counts = all_direct["relationship_type"].value_counts().reindex(TYPES, fill_value=0)
st.caption("Relationships by type: " + " · ".join(f"{t}: {n}" for t, n in type_counts.items()))

if me["component_size"] < SMALL_CLUSTER_MAX:
    st.warning(
        f"This organization belongs to an isolated cluster of {int(me['component_size'])} "
        "organizations that contract only with each other in this data."
    )

# ---- Graph ----
G = nx.Graph()
G.add_edges_from(zip(sub["buyer_node"], sub["supplier_node"]))
pos = nx.spring_layout(G, seed=42, k=1.5 / math.sqrt(max(len(G), 1)), iterations=100)

fig = go.Figure()

# Edges, colored by risk band
for label, lo, hi, color in RISK_BANDS:
    cri = sub["mean_cri"].fillna(0)
    band = sub[(cri >= lo) & (cri < hi)]
    xs, ys = [], []
    for b, s in zip(band["buyer_node"], band["supplier_node"]):
        xs += [pos[b][0], pos[s][0], None]
        ys += [pos[b][1], pos[s][1], None]
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=label,
                             line=dict(width=1.5, color=color), hoverinfo="skip"))

# Invisible markers at edge midpoints carry the relationship hover
mid_x = [(pos[b][0] + pos[s][0]) / 2 for b, s in zip(sub["buyer_node"], sub["supplier_node"])]
mid_y = [(pos[b][1] + pos[s][1]) / 2 for b, s in zip(sub["buyer_node"], sub["supplier_node"])]
fig.add_trace(go.Scatter(
    x=mid_x, y=mid_y, mode="markers", showlegend=False,
    marker=dict(size=14, color="rgba(0,0,0,0)"),
    text=[edge_hover(row) for _, row in sub.iterrows()],
    hovertemplate="%{text}<extra></extra>",
))

# Nodes
graph_nodes = list(G.nodes)
max_value = node_info.loc[graph_nodes, "value_eur"].max()
max_value = max_value if pd.notna(max_value) and max_value > 0 else 1.0

for role_name, color, symbol in [("buyer", BUYER_COLOR, "circle"),
                                 ("supplier", SUPPLIER_COLOR, "square")]:
    ns = [n for n in graph_nodes if node_info.loc[n, "role"] == role_name]
    if not ns:
        continue
    info = node_info.loc[ns]
    sizes = 10 + 30 * np.sqrt(info["value_eur"].fillna(0) / max_value)
    hover = [
        f"<b>{row['name']}</b><br>{role_name.capitalize()}<br>"
        f"Tenders: {fmt_num(row['n_tenders'])}<br>"
        f"Partners: {fmt_num(row['degree'])}<br>"
        f"Total value: {fmt_eur(row['value_eur'])}<br>"
        f"Mean CRI: {fmt_num(row['mean_cri'], '{:.2f}')}"
        for _, row in info.iterrows()
    ]
    fig.add_trace(go.Scatter(
        x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns],
        mode="markers", name=f"{role_name.capitalize()}s",
        marker=dict(size=sizes, color=color, symbol=symbol,
                    line=dict(width=[3 if n == selected else 1 for n in ns], color="#191919")),
        text=hover, hovertemplate="%{text}<extra></extra>",
    ))

fig.add_annotation(x=pos[selected][0], y=pos[selected][1], text=f"<b>{me['name']}</b>",
                   showarrow=True, arrowhead=0, ax=0, ay=-40, bgcolor="white")
fig.update_layout(
    template="plotly_white", height=620, margin=dict(t=10, b=10, l=10, r=10),
    xaxis=dict(visible=False), yaxis=dict(visible=False),
    legend=dict(orientation="h", y=-0.05),
)
st.plotly_chart(fig, width="stretch")
st.caption(
    f"Showing {len(ego)} of {len(all_direct)} direct partners (largest by value, selected types)"
    + (", plus their other partners" if two_hop else "")
    + ". Hover a node, or the middle of a line, for details."
)

# ---- Partner table ----
st.subheader("Partners")
partner_name = "supplier_name" if role == "Buyer" else "buyer_name"
share_col = "share_of_buyer" if role == "Buyer" else "share_of_supplier"
table = ego.rename(columns={partner_name: "partner"})[
    ["partner", "relationship_type", "n_tenders", "tender_share_of_buyer", "n_contracts",
     "value_eur", share_col, "single_bid_share", "mean_cri", "first_year", "last_year"]
]
st.dataframe(
    table, hide_index=True, width="stretch",
    column_config={
        "partner": st.column_config.TextColumn("Partner", width="large"),
        "relationship_type": st.column_config.TextColumn("Relationship"),
        "n_tenders": st.column_config.NumberColumn("Tenders", format="%d"),
        "tender_share_of_buyer": st.column_config.NumberColumn(
            "Share of buyer's tenders", format="%.2f"),
        "n_contracts": st.column_config.NumberColumn("Contracts", format="%d"),
        "value_eur": st.column_config.NumberColumn("Value (EUR)", format="%.0f"),
        share_col: st.column_config.ProgressColumn(
            "Share of selected org's value", min_value=0.0, max_value=1.0, format="%.2f"),
        "single_bid_share": st.column_config.NumberColumn("Single-bid share", format="%.2f"),
        "mean_cri": st.column_config.NumberColumn("Mean CRI", format="%.2f"),
        "first_year": st.column_config.NumberColumn("From", format="%d"),
        "last_year": st.column_config.NumberColumn("To", format="%d"),
    },
)
st.caption(
    "A high value share can come from one very large contract rather than many tenders "
    "going to the same partner. The relationship type and the number of tenders tell them apart."
)

# ---- Isolated clusters ----
with st.expander("Small isolated clusters (organizations that only contract with each other)"):
    small = nodes[(nodes["component_size"] >= 3) & (nodes["component_size"] < SMALL_CLUSTER_MAX)]
    clusters = (
        small.groupby("component_id")
        .agg(
            size=("node", "size"),
            buyers=("role", lambda s: int((s == "buyer").sum())),
            suppliers=("role", lambda s: int((s == "supplier").sum())),
            mean_cri=("mean_cri", "mean"),
            members=("name", lambda s: "; ".join(s.head(6)) + (" …" if len(s) > 6 else "")),
        )
        .sort_values("mean_cri", ascending=False)
        .reset_index(drop=True)
    )
    st.dataframe(
        clusters, hide_index=True, width="stretch",
        column_config={
            "size": st.column_config.NumberColumn("Organizations", format="%d"),
            "buyers": st.column_config.NumberColumn("Buyers", format="%d"),
            "suppliers": st.column_config.NumberColumn("Suppliers", format="%d"),
            "mean_cri": st.column_config.NumberColumn("Mean CRI", format="%.2f"),
            "members": st.column_config.TextColumn("Members (first 6)", width="large"),
        },
    )