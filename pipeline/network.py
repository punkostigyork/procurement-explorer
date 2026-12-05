"""Buyer-supplier network: edge list and node statistics for the app's Network page."""
from pathlib import Path

import networkx as nx
import pandas as pd

from src.relationships import TYPES, classify

DATA = Path("data/processed")
TENDERS_FILE = DATA / "tenders.parquet"
SCORES_FILE = DATA / "scores.parquet"
EDGES_FILE = DATA / "edges.parquet"
NODES_FILE = DATA / "nodes.parquet"

# Dependency is judged on distinct tenders, not contracts: one joint purchase
# (e.g. energy for many small institutions) can create many lots with one supplier.
MIN_TENDERS_DEPENDENCY = 10

df = pd.read_parquet(TENDERS_FILE)
scores = pd.read_parquet(SCORES_FILE)
df = df.merge(scores[["award_id", "anomaly_score"]], on="award_id", how="left")

# ---- Edges: one row per buyer-supplier pair ----
edges = (
    df.groupby(["buyer_id", "supplier_key"], as_index=False)
    .agg(
        buyer_name=("buyer_name", "first"),
        supplier_name=("supplier_name", "first"),
        n_contracts=("award_id", "size"),
        n_tenders=("tender_id", "nunique"),
        value_eur=("value_eur", "sum"),
        single_bid_share=("flag_single_bid", "mean"),
        mean_cri=("cri", "mean"),
        max_anomaly=("anomaly_score", "max"),
        first_year=("year", "min"),
        last_year=("year", "max"),
    )
)
buyer_total = edges.groupby("buyer_id")["value_eur"].transform("sum")
supplier_total = edges.groupby("supplier_key")["value_eur"].transform("sum")
edges["share_of_buyer"] = (edges["value_eur"] / buyer_total).where(buyer_total > 0)
edges["share_of_supplier"] = (edges["value_eur"] / supplier_total).where(supplier_total > 0)

# Share of the buyer's distinct tenders that this supplier won (basis of "repeat winner")
buyer_tenders = df.groupby("buyer_id")["tender_id"].nunique()
edges["tender_share_of_buyer"] = edges["n_tenders"] / edges["buyer_id"].map(buyer_tenders)
edges["relationship_type"] = classify(
    edges["n_tenders"], edges["tender_share_of_buyer"], edges["share_of_buyer"]
)

# ---- Graph and connected components ----
# Prefix node ids so a buyer and a supplier with the same id never collide
edges["buyer_node"] = "B:" + edges["buyer_id"].astype(str)
edges["supplier_node"] = "S:" + edges["supplier_key"].astype(str)

G = nx.Graph()
G.add_edges_from(zip(edges["buyer_node"], edges["supplier_node"]))

component_id = {}
component_size = {}
for i, comp in enumerate(sorted(nx.connected_components(G), key=len, reverse=True)):
    for node in comp:
        component_id[node] = i
        component_size[node] = len(comp)

# ---- Nodes: one row per organization ----
buyers = (
    edges.groupby("buyer_node", as_index=False)
    .agg(
        org_id=("buyer_id", "first"),
        name=("buyer_name", "first"),
        degree=("supplier_key", "nunique"),
        n_contracts=("n_contracts", "sum"),
        value_eur=("value_eur", "sum"),
        top_partner_share=("share_of_buyer", "max"),
    )
    .rename(columns={"buyer_node": "node"})
)
buyers["role"] = "buyer"
buyer_stats = df.groupby("buyer_id").agg(
    n_tenders=("tender_id", "nunique"),
    mean_cri=("cri", "mean"),
    single_bid_rate=("flag_single_bid", "mean"),
)
buyers = buyers.merge(buyer_stats, left_on="org_id", right_index=True, how="left")

suppliers = (
    edges.groupby("supplier_node", as_index=False)
    .agg(
        org_id=("supplier_key", "first"),
        name=("supplier_name", "first"),
        degree=("buyer_id", "nunique"),
        n_contracts=("n_contracts", "sum"),
        value_eur=("value_eur", "sum"),
        top_partner_share=("share_of_supplier", "max"),
    )
    .rename(columns={"supplier_node": "node"})
)
suppliers["role"] = "supplier"
supplier_stats = df.groupby("supplier_key").agg(
    n_tenders=("tender_id", "nunique"),
    mean_cri=("cri", "mean"),
    single_bid_rate=("flag_single_bid", "mean"),
)
suppliers = suppliers.merge(supplier_stats, left_on="org_id", right_index=True, how="left")

nodes = pd.concat([buyers, suppliers], ignore_index=True)
nodes["component_id"] = nodes["node"].map(component_id)
nodes["component_size"] = nodes["node"].map(component_size)

edges.to_parquet(EDGES_FILE, index=False, compression="zstd")
nodes.to_parquet(NODES_FILE, index=False, compression="zstd")

# ---- summary ----
largest = max(component_size.values())
n_components = len(set(component_id.values()))
print(f"Wrote {EDGES_FILE} ({EDGES_FILE.stat().st_size / 1e6:.1f} MB) "
      f"and {NODES_FILE} ({NODES_FILE.stat().st_size / 1e6:.1f} MB)\n")
print(f"Edges (buyer-supplier pairs): {len(edges):,}")
print(f"Nodes: {len(buyers):,} buyers, {len(suppliers):,} suppliers")
print(f"Connected components: {n_components:,}; largest has {largest:,} nodes "
      f"({largest / G.number_of_nodes():.1%} of all)")

print("\nRelationship types (pairs, share of value, mean CRI):")
type_summary = (
    edges.groupby("relationship_type")
    .agg(pairs=("buyer_id", "size"), value_eur=("value_eur", "sum"), mean_cri=("mean_cri", "mean"))
    .reindex(TYPES)
)
type_summary["value_share"] = type_summary["value_eur"] / type_summary["value_eur"].sum()
print(type_summary[["pairs", "value_share", "mean_cri"]].round(3).to_string())

print("\nComponent size distribution (small isolated clusters):")
sizes = pd.Series(component_size).groupby(pd.Series(component_id)).first()
print(sizes.value_counts().sort_index().head(10).to_string())

print(f"\nBuyers most dependent on one supplier (>= {MIN_TENDERS_DEPENDENCY} distinct tenders):")
dependent = (
    buyers[buyers["n_tenders"] >= MIN_TENDERS_DEPENDENCY]
    .sort_values(["top_partner_share", "n_tenders"], ascending=False)
    .head(10)[["name", "n_tenders", "n_contracts", "degree", "top_partner_share", "mean_cri"]]
)
print(dependent.to_string(index=False, max_colwidth=45))