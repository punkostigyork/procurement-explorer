import numpy as np
import pandas as pd

from src.explain import reasons


def test_reasons_pick_extreme_features_in_order():
    row = pd.Series({
        "value_eur": 5_000_000, "pct_value_eur": 0.98, "med_value_eur": 100_000,
        "decision_days": 10, "pct_decision_days": 0.03, "med_decision_days": 40,
        "submission_days": 30, "pct_submission_days": 0.50, "med_submission_days": 30,
    })
    r = reasons(row)
    assert len(r) == 2                                  # submission period is ordinary
    assert r[0].startswith("Contract value") and "larger than 98%" in r[0]
    assert r[1].startswith("Decision period") and "shorter than 97%" in r[1]


def test_reasons_skip_missing_and_cap_share():
    row = pd.Series({
        "value_eur": np.nan, "pct_value_eur": np.nan, "med_value_eur": 100.0,
        "n_winning_bids": 40, "pct_n_winning_bids": 1.0, "med_n_winning_bids": 1,
    })
    r = reasons(row)
    assert len(r) == 1
    assert "more than 99%" in r[0]                      # capped, never 100%