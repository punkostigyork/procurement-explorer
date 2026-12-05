"""Rule-based relationship types for buyer-supplier pairs, judged from the buyer's side."""
import numpy as np
import pandas as pd

REPEAT_MIN_TENDERS = 3          # separate tenders won from the same buyer
REPEAT_MIN_TENDER_SHARE = 0.10  # ...and at least this share of the buyer's tenders
LARGE_MAX_TENDERS = 2           # one or two tenders
LARGE_MIN_VALUE_SHARE = 0.20    # ...worth at least this share of the buyer's spending

TYPES = ["Repeat winner", "One large contract", "Regular partner", "Occasional"]

DESCRIPTIONS = {
    "Repeat winner": (
        f"Won at least {REPEAT_MIN_TENDERS} separate tenders and at least "
        f"{REPEAT_MIN_TENDER_SHARE:.0%} of all the buyer's tenders: the same supplier keeps winning."
    ),
    "One large contract": (
        f"At most {LARGE_MAX_TENDERS} tenders, but at least {LARGE_MIN_VALUE_SHARE:.0%} of the "
        "buyer's spending: a high value share caused by one or two big contracts."
    ),
    "Regular partner": (
        f"At least {REPEAT_MIN_TENDERS} tenders, but a small part of a busy buyer's activity."
    ),
    "Occasional": "A few contracts with a small share of the buyer's spending.",
}


def classify(n_tenders: pd.Series, tender_share_of_buyer: pd.Series,
             value_share_of_buyer: pd.Series) -> pd.Series:
    """Return one relationship type per pair. Rules are checked in the order of TYPES."""
    repeat = n_tenders.ge(REPEAT_MIN_TENDERS) & tender_share_of_buyer.ge(REPEAT_MIN_TENDER_SHARE)
    large = n_tenders.le(LARGE_MAX_TENDERS) & value_share_of_buyer.fillna(0).ge(LARGE_MIN_VALUE_SHARE)
    regular = n_tenders.ge(REPEAT_MIN_TENDERS)
    types = np.select([repeat, large, regular], TYPES[:3], default=TYPES[3])
    return pd.Series(types, index=n_tenders.index)