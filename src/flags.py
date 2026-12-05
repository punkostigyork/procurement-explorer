"""Red-flag indicators. Each returns a float Series: 1 = flag, 0 = no flag, NaN = not computable."""
import numpy as np
import pandas as pd

NON_OPEN = {"NEGOTIATED_WITHOUT_PUBLICATION", "OUTRIGHT_AWARD", "APPROACHING_BIDDERS",
            "NEGOTIATED_WITH_PUBLICATION", "OTHER"}
COMPETITIVE = {"OPEN", "RESTRICTED", "DPS_PURCHASE", "DESIGN_CONTEST"}

# OpenTender's call-notice linkage breaks for awards from June 2025: open procedures
# (which legally require a published call) go from ~0-1% to 30-65% "no call" per month,
# while the share of open procedures stays stable. The flag is not computed after this date.
NO_CALL_RELIABLE_BEFORE = pd.Timestamp("2025-06-01")

FLAGS = ["flag_single_bid", "flag_non_open", "flag_no_call",
         "flag_short_submission", "flag_decision_period", "flag_concentration"]


def _flag(cond: pd.Series, valid: pd.Series) -> pd.Series:
    return cond.astype(float).where(valid)


def single_bid(df: pd.DataFrame) -> pd.Series:
    return _flag(df["bids_count"].eq(1), df["bids_count"].notna())


def non_open(df: pd.DataFrame) -> pd.Series:
    p = df["procedure_type"]
    return _flag(p.isin(NON_OPEN), p.isin(NON_OPEN | COMPETITIVE))


def no_call(df: pd.DataFrame) -> pd.Series:
    """OpenTender indicator: 0 = no call published, 100 = published. Not computable from the break date."""
    v = df["ot_call_published"]
    valid = v.isin([0, 100])
    if "award_date" in df:
        valid &= pd.to_datetime(df["award_date"]).lt(NO_CALL_RELIABLE_BEFORE)
    return _flag(v.eq(0), valid)


def periods(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Submission days (call -> deadline) and decision days (deadline -> award); implausible values -> NaN."""
    call = pd.to_datetime(df["call_date"])
    deadline = pd.to_datetime(df["bid_deadline"])
    award = pd.to_datetime(df["award_date"])
    sub = (deadline - call).dt.days
    dec = (award - deadline).dt.days
    return sub.where(sub.between(0, 365)), dec.where(dec.between(0, 730))


def short_submission(df: pd.DataFrame) -> pd.Series:
    """Shortest 10% of submission periods within the same procedure type and year."""
    sub = df["submission_days"]
    p10 = sub.groupby([df["procedure_type"], df["year"]]).transform(lambda s: s.quantile(0.10))
    return _flag(sub.le(p10), sub.notna() & p10.notna())


def decision_period(df: pd.DataFrame) -> pd.Series:
    """Shortest or longest 10% of decision periods within the same procedure type and year."""
    dec = df["decision_days"]
    g = dec.groupby([df["procedure_type"], df["year"]])
    lo = g.transform(lambda s: s.quantile(0.10))
    hi = g.transform(lambda s: s.quantile(0.90))
    return _flag(dec.le(lo) | dec.ge(hi), dec.notna() & lo.notna())


def concentration(df: pd.DataFrame, min_contracts: int = 3,
                  threshold: float = 0.5) -> tuple[pd.Series, pd.Series]:
    """Supplier's share of the buyer's total spending; flag if > threshold and buyer has enough tenders."""
    val = df["value_eur"].fillna(0)
    pair = val.groupby([df["buyer_id"], df["supplier_key"]]).transform("sum")
    buyer_total = val.groupby(df["buyer_id"]).transform("sum")
    n_tenders = df.groupby("buyer_id")["tender_id"].transform("nunique")
    share = (pair / buyer_total).where(buyer_total > 0)
    valid = n_tenders.ge(min_contracts) & share.notna()
    return share, _flag(share.gt(threshold), valid)


def buyer_hhi(df: pd.DataFrame) -> pd.Series:
    """Herfindahl index of each buyer's spending across suppliers (0..1), aligned to df rows."""
    pair = df.groupby(["buyer_id", "supplier_key"])["value_eur"].sum()
    shares = pair / pair.groupby(level=0).transform("sum")
    hhi = (shares ** 2).groupby(level=0).sum()
    return df["buyer_id"].map(hhi)