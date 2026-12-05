import numpy as np
import pandas as pd

from src.relationships import classify


def test_classify_relationship_types():
    n_tenders = pd.Series([5, 1, 4, 1, 3])
    tender_share = pd.Series([0.50, 0.05, 0.02, 0.01, 0.10])
    value_share = pd.Series([0.40, 0.60, 0.30, 0.05, np.nan])
    r = classify(n_tenders, tender_share, value_share)
    assert r[0] == "Repeat winner"        # many tenders, big share of the buyer's tenders
    assert r[1] == "One large contract"   # one tender, 60% of spending
    assert r[2] == "Regular partner"      # recurring but small part of a busy buyer
    assert r[3] == "Occasional"
    assert r[4] == "Repeat winner"        # exactly at both thresholds; missing value share is fine


def test_repeat_needs_both_conditions():
    # many tenders but a tiny share of a large buyer's tenders -> not a repeat winner
    r = classify(pd.Series([10]), pd.Series([0.02]), pd.Series([0.05]))
    assert r[0] == "Regular partner"