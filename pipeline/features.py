"""Compute red flags, CRI and model features; write data/processed/tenders.parquet."""
from pathlib import Path

import pandas as pd

from src import flags as F

IN_FILE = Path("data/interim/awards.parquet")
OUT = Path("data/processed")
OUT.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT / "tenders.parquet"

KEEP = ["award_id", "tender_id", "lot_row_nr", "year", "title", "procedure_type", "supply_type",
        "cpv", "cpv_division", "buyer_id", "buyer_name", "buyer_type", "buyer_nuts",
        "supplier_key", "supplier_name", "bids_count", "n_winning_bids",
        "call_date", "bid_deadline", "award_date", "submission_days", "decision_days",
        "value_eur", "value_source", "value_suspect", "supplier_share", "buyer_hhi",
        *F.FLAGS, "cri", "n_flags_available", "ot_single_bid", "notice_url"]

df = pd.read_parquet(IN_FILE)
df["award_id"] = df["tender_id"] + "_" + df["lot_row_nr"].astype(str) + "_" + df.groupby(
    ["tender_id", "lot_row_nr"]).cumcount().astype(str)

df["submission_days"], df["decision_days"] = F.periods(df)
df["flag_single_bid"] = F.single_bid(df)
df["flag_non_open"] = F.non_open(df)
df["flag_no_call"] = F.no_call(df)
df["flag_short_submission"] = F.short_submission(df)
df["flag_decision_period"] = F.decision_period(df)
df["supplier_share"], df["flag_concentration"] = F.concentration(df)
df["buyer_hhi"] = F.buyer_hhi(df)

df["cri"] = df[F.FLAGS].mean(axis=1, skipna=True)
df["n_flags_available"] = df[F.FLAGS].notna().sum(axis=1)

# zstd keeps the file under Hugging Face's 10 MB limit for plain (non-LFS) files
df[KEEP].to_parquet(OUT_FILE, index=False, compression="zstd")

# ---- summary ----
print(f"Wrote {OUT_FILE}  ({OUT_FILE.stat().st_size / 1e6:.1f} MB, {len(df):,} rows)\n")
print("Flag rate (among computable) and coverage:")
summary = pd.DataFrame({"rate": df[F.FLAGS].mean(), "coverage": df[F.FLAGS].notna().mean()})
print(summary.round(3).to_string())
print("\nMean CRI by year:")
print(df.groupby("year")["cri"].mean().round(3).to_string())

# validation: our single-bid flag vs OpenTender's own indicator (0 = single bid, 100 = not)
v = df[df["ot_single_bid"].isin([0, 100]) & df["flag_single_bid"].notna()]
agree = (v["flag_single_bid"] == (v["ot_single_bid"] == 0)).mean()
print(f"\nSingle-bid agreement with OpenTender indicator: {agree:.1%} on {len(v):,} rows")