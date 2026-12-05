import numpy as np
import pandas as pd

from src import flags as F


def test_single_bid():
    r = F.single_bid(pd.DataFrame({"bids_count": [1, 3, np.nan]}))
    assert r[0] == 1 and r[1] == 0 and np.isnan(r[2])


def test_non_open():
    df = pd.DataFrame({"procedure_type": ["OPEN", "NEGOTIATED_WITHOUT_PUBLICATION", None]})
    r = F.non_open(df)
    assert r[0] == 0 and r[1] == 1 and np.isnan(r[2])


def test_no_call():
    r = F.no_call(pd.DataFrame({"ot_call_published": [0, 100, np.nan]}))
    assert r[0] == 1 and r[1] == 0 and np.isnan(r[2])


def test_no_call_not_computable_from_break_date():
    df = pd.DataFrame({"ot_call_published": [0, 0, 0],
                       "award_date": ["2025-05-31", "2025-06-01", None]})
    r = F.no_call(df)
    assert r[0] == 1                 # before the break: computed
    assert np.isnan(r[1])            # on/after the break: not computable
    assert np.isnan(r[2])            # no award date: not computable


def test_periods_drop_implausible():
    df = pd.DataFrame({"call_date": ["2024-01-01", "2024-03-01"],
                       "bid_deadline": ["2024-01-31", "2024-02-01"],
                       "award_date": ["2024-03-01", "2024-03-01"]})
    sub, dec = F.periods(df)
    assert sub[0] == 30 and np.isnan(sub[1])     # deadline before call -> NaN
    assert dec[0] == 30


def test_concentration():
    df = pd.DataFrame({"buyer_id": ["A", "A", "A", "B"],
                       "supplier_key": ["X", "Y", "Z", "X"],
                       "tender_id": ["t1", "t2", "t3", "t4"],
                       "value_eur": [80.0, 10.0, 10.0, 50.0]})
    share, flag = F.concentration(df)
    assert flag[0] == 1 and flag[1] == 0          # X holds 80% of A's spending
    assert np.isnan(flag[3])                      # buyer B has < 3 tenders
    assert abs(share[0] - 0.8) < 1e-9