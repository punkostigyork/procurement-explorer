"""Isolation Forest anomaly scores for awards, with an ablation over feature sets,
evaluated against the rule-based red flags."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.flags import FLAGS

DATA = Path("data/processed")
IN_FILE = DATA / "tenders.parquet"
SCORES_FILE = DATA / "scores.parquet"
EVAL_FILE = DATA / "eval.json"

SEED = 42
N_TREES = 300
CONTAMINATION = 0.05
TOP_SHARE = 0.05
TOP_N_REVIEW = 10

# Bid count and the binary flags are never model inputs,
# so single bidding and the CRI can serve as independent checks.
NUMERIC = [
    "log_value",
    "submission_days",
    "decision_days",
    "supplier_share",
    "buyer_hhi",
    "n_winning_bids",
    "award_month",
]
BASE_CATEGORICAL = ["cpv_division", "buyer_type", "supply_type"]

# Ablation: which feature set makes the anomaly score most useful?
#   A: missing-value indicators on       -> forest flags data gaps
#   B: indicators off                    -> forest mostly isolates rare procedure types
#   C: indicators off, no procedure type -> forest flags large/unusual construction projects
# B is final: best agreement with the CRI and a clear interpretation. In no variant does
# the score find more single bidding within open procedures, so it is presented as a
# complementary "unusualness" ranking, not a corruption detector.
VARIANTS = {
    "A_missing_on": {"missing_indicators": True, "procedure_type": True},
    "B_missing_off": {"missing_indicators": False, "procedure_type": True},
    "C_no_procedure": {"missing_indicators": False, "procedure_type": False},
}
FINAL_VARIANT = "B_missing_off"


def build_features(df: pd.DataFrame, missing_indicators: bool,
                   procedure_type: bool) -> pd.DataFrame:
    X = pd.DataFrame(index=df.index)
    X["log_value"] = np.log1p(df["value_eur"])
    X["submission_days"] = df["submission_days"]
    X["decision_days"] = df["decision_days"]
    X["supplier_share"] = df["supplier_share"]
    X["buyer_hhi"] = df["buyer_hhi"]
    X["n_winning_bids"] = df["n_winning_bids"]
    X["award_month"] = pd.to_datetime(df["award_date"]).dt.month
    for col in NUMERIC:
        if missing_indicators:
            X[f"{col}_missing"] = X[col].isna().astype(int)
        X[col] = X[col].fillna(X[col].median())
    categorical = BASE_CATEGORICAL + (["procedure_type"] if procedure_type else [])
    cats = pd.get_dummies(
        df[categorical].fillna("MISSING").astype(str),
        prefix=categorical,
        dtype=int,
    )
    return pd.concat([X, cats], axis=1)


def lift(top: pd.Series, flag: pd.Series) -> float:
    """Flag rate among top anomalies divided by the overall flag rate (computable rows only)."""
    ok = flag.notna()
    return float(flag[top & ok].mean() / flag[ok].mean())


def fit_and_evaluate(df: pd.DataFrame, X: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    forest = IsolationForest(
        n_estimators=N_TREES,
        contamination=CONTAMINATION,
        random_state=SEED,
        n_jobs=-1,
    )
    forest.fit(X)
    scores = pd.DataFrame(index=df.index)
    scores["anomaly_score"] = -forest.score_samples(X)       # higher = more anomalous
    scores["anomaly_pct"] = scores["anomaly_score"].rank(pct=True)
    scores["is_anomaly"] = forest.predict(X) == -1

    top = scores["anomaly_pct"] >= 1 - TOP_SHARE
    open_proc = df["procedure_type"].eq("OPEN")
    y = df["flag_single_bid"]

    ok = df["cri"].notna()
    rho, _ = spearmanr(scores.loc[ok, "anomaly_score"], df.loc[ok, "cri"])

    # Secondary supervised check: predict single bid, train 2021-2024, test 2025
    train = df["year"].le(2024) & y.notna()
    test = df["year"].eq(2025) & y.notna()
    clf = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
    clf.fit(X[train], y[train])
    auc = roc_auc_score(y[test], clf.predict_proba(X[test])[:, 1])

    metrics = {
        "n_features": int(X.shape[1]),
        "spearman_vs_cri": round(float(rho), 3),
        "single_bid_rate_top": round(float(y[top].mean()), 3),
        "single_bid_lift": round(lift(top, y), 3),
        "single_bid_lift_open": round(lift(top[open_proc], y[open_proc]), 3),
        "n_top": int(top.sum()),
        "n_top_open": int((top & open_proc).sum()),
        "logreg_auc_2025": round(float(auc), 3),
        "flag_lifts": {f: round(lift(top, df[f]), 3) for f in FLAGS},
    }
    return metrics, scores


df = pd.read_parquet(IN_FILE)
y = df["flag_single_bid"]

ablation = {}
final_scores = None
for name, cfg in VARIANTS.items():
    X = build_features(df, **cfg)
    metrics, scores = fit_and_evaluate(df, X)
    ablation[name] = {**cfg, **metrics}
    print(f"{name}: {X.shape[1]} features, Spearman {metrics['spearman_vs_cri']:.3f}")
    if name == FINAL_VARIANT:
        final_scores = scores

df = df.join(final_scores)

# Top anomalies for hand review: one row per tender,
# so multi-winner frameworks don't fill the list
top10_cols = [
    "award_id", "tender_id", "year", "title", "buyer_name", "supplier_name",
    "value_eur", "procedure_type", "bids_count", "n_winning_bids",
    "submission_days", "decision_days", "supplier_share", "cri", "anomaly_score",
]
top10 = (
    df.sort_values("anomaly_score", ascending=False)
    .drop_duplicates("tender_id")
    .head(TOP_N_REVIEW)[top10_cols]
)

model_info = {
    "type": "IsolationForest",
    "n_estimators": N_TREES,
    "contamination": CONTAMINATION,
    "random_state": SEED,
    "final_variant": FINAL_VARIANT,
    "n_rows": int(len(df)),
}
results = {
    "model": model_info,
    "top_share": TOP_SHARE,
    "single_bid_rate_overall": round(float(y.mean()), 3),
    "final": ablation[FINAL_VARIANT],
    "ablation": ablation,
    "top10": json.loads(top10.to_json(orient="records", date_format="iso")),
}

score_cols = ["award_id", "anomaly_score", "anomaly_pct", "is_anomaly"]
df[score_cols].to_parquet(SCORES_FILE, index=False)
EVAL_FILE.write_text(json.dumps(results, indent=2, ensure_ascii=False))

# ---- summary ----
print(f"\nWrote {SCORES_FILE} and {EVAL_FILE}")
print(f"Single-bid rate overall: {y.mean():.3f}\n")

summary_cols = [
    "n_features", "spearman_vs_cri", "single_bid_lift", "single_bid_lift_open",
    "n_top_open", "logreg_auc_2025",
]
table = pd.DataFrame(ablation).T[summary_cols]
print("Ablation:")
print(table.to_string())

print("\nFlag lifts in the top 5% per variant:")
print(pd.DataFrame({k: v["flag_lifts"] for k, v in ablation.items()}).to_string())

print(f"\nTop {TOP_N_REVIEW} anomalies, final variant {FINAL_VARIANT} (one per tender):")
review_cols = [
    "year", "title", "buyer_name", "value_eur", "procedure_type",
    "bids_count", "n_winning_bids", "cri",
]
print(top10[review_cols].to_string(index=False, max_colwidth=40))