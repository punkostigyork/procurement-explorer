"""Peer-comparison data for per-award explanations: percentile and median of key
features within similar awards (same procedure type and market)."""
from pathlib import Path

import pandas as pd

from src.explain import EXTREME, FEATURES, MIN_PEER_SIZE, reasons

DATA = Path("data/processed")
IN_FILE = DATA / "tenders.parquet"
SCORES_FILE = DATA / "scores.parquet"
OUT_FILE = DATA / "explanations.parquet"

df = pd.read_parquet(IN_FILE)

# Peer group: procedure type x CPV division; small groups fall back to procedure type only
procedure = df["procedure_type"].fillna("UNKNOWN")
fine = procedure + " | CPV " + df["cpv_division"].fillna("??")
fine_size = fine.map(fine.value_counts())
df["peer_group"] = fine.where(fine_size >= MIN_PEER_SIZE, procedure)
df["peer_size"] = df["peer_group"].map(df["peer_group"].value_counts())

out = df[["award_id", "peer_group", "peer_size"]].copy()
groups = df.groupby("peer_group")
for col in FEATURES:
    out[f"pct_{col}"] = groups[col].rank(pct=True)
    out[f"med_{col}"] = groups[col].transform("median")

out.to_parquet(OUT_FILE, index=False, compression="zstd")

# ---- summary ----
pct_cols = [f"pct_{c}" for c in FEATURES]
extreme = (out[pct_cols] >= EXTREME) | (out[pct_cols] <= 1 - EXTREME)
print(f"Wrote {OUT_FILE} ({OUT_FILE.stat().st_size / 1e6:.1f} MB, {len(out):,} rows)\n")
print(f"Peer groups: {out['peer_group'].nunique():,}; "
      f"median group size {int(out['peer_size'].median()):,}")
print(f"Awards with at least one unusual feature: {extreme.any(axis=1).mean():.1%}")
print("Share of awards where each feature is unusual:")
print(extreme.mean().rename(lambda c: c.removeprefix("pct_")).round(3).to_string())

# Example: explanations for the three most anomalous awards
scores = pd.read_parquet(SCORES_FILE)
top = (df.merge(scores[["award_id", "anomaly_score"]], on="award_id")
         .merge(out.drop(columns=["peer_group", "peer_size"]), on="award_id")
         .nlargest(3, "anomaly_score"))
print("\nExamples (top 3 anomalies):")
for _, row in top.iterrows():
    print(f"\n- {row['title'][:70]} ({row['peer_group']}, {row['peer_size']:,} peers)")
    for sentence in reasons(row) or ["(no single extreme feature; the combination is unusual)"]:
        print(f"    {sentence}")