"""Plain-language peer comparison: which features make an award unusual among similar awards."""
import pandas as pd

MIN_PEER_SIZE = 30   # smaller procedure x market groups fall back to procedure type only
EXTREME = 0.90       # a feature counts as unusual beyond the 10th / 90th peer percentile


def _eur(v) -> str:
    if v >= 1e6:
        return f"€{v / 1e6:,.1f} M"
    return f"€{v:,.0f}"


def _days(v) -> str:
    return f"{v:,.0f} days"


def _share(v) -> str:
    return f"{v:.0%}"


def _dec(v) -> str:
    return f"{v:.2f}"


def _int(v) -> str:
    return f"{v:,.0f}"


# column: (label, formatter, word if high, word if low)
FEATURES = {
    "value_eur": ("Contract value", _eur, "larger", "smaller"),
    "submission_days": ("Submission period", _days, "longer", "shorter"),
    "decision_days": ("Decision period", _days, "longer", "shorter"),
    "supplier_share": ("Supplier's share of the buyer's spending", _share, "higher", "lower"),
    "buyer_hhi": ("Buyer's spending concentration (HHI, 0 to 1)", _dec, "higher", "lower"),
    "n_winning_bids": ("Number of winners in the lot", _int, "more", "fewer"),
}


def reasons(row, top_k: int = 3, extreme: float = EXTREME) -> list[str]:
    """Up to top_k sentences on the award's most extreme features versus its peers.

    `row` needs, for each feature column c: the value c, its peer percentile pct_c
    and the peer median med_c (as written by pipeline/explain.py).
    """
    candidates = []
    for col, (label, fmt, high_word, low_word) in FEATURES.items():
        p, v, m = row.get(f"pct_{col}"), row.get(col), row.get(f"med_{col}")
        if p is None or v is None or pd.isna(p) or pd.isna(v):
            continue
        strength = max(p, 1 - p)
        if strength < extreme:
            continue
        word, share = (high_word, p) if p >= 0.5 else (low_word, 1 - p)
        share = min(share, 0.99)  # never claim "more than 100%" (the award itself is in the group)
        typical = fmt(m) if m is not None and pd.notna(m) else "n/a"
        candidates.append(
            (strength, f"{label}: {fmt(v)}, {word} than {share:.0%} of similar awards "
                       f"(typical: {typical})")
        )
    candidates.sort(key=lambda t: t[0], reverse=True)
    return [text for _, text in candidates[:top_k]]