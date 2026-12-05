"""Clean the OpenTender HU export into one row per award (lot x winning bidder), 2021-2026."""
from pathlib import Path

import duckdb

RAW = Path("data/raw")
OUT = Path("data/interim")
OUT.mkdir(parents=True, exist_ok=True)
OUT_FILE = OUT / "awards.parquet"
YEARS = range(2021, 2027)

paths = [RAW / f"data-hu-{y}.csv" for y in YEARS]
missing = [p for p in paths if not p.exists()]
if missing:
    raise SystemExit(f"Missing raw files: {missing}")
files = ", ".join(f"'{p}'" for p in paths)

LEGAL_FORMS = (r"\b(kft|zrt|nyrt|bt|kkt|kht|nonprofit|"
               r"korlátolt felelősségű társaság|zártkörűen működő részvénytársaság)\b")


def norm(col: str) -> str:
    """SQL expression: lowercase, drop legal forms and punctuation, collapse spaces."""
    return (f"trim(regexp_replace(regexp_replace(regexp_replace(lower({col}), "
            f"'{LEGAL_FORMS}', ' ', 'g'), '[^[:alnum:] ]', ' ', 'g'), ' +', ' ', 'g'))")


query = f"""
WITH src AS (
    SELECT DISTINCT
        tender_id,
        TRY_CAST(lot_row_nr AS BIGINT)                                     AS lot_row_nr,
        CAST(regexp_extract(filename, 'data-hu-([0-9]+)', 1) AS INT)       AS year,
        tender_title                                                       AS title,
        tender_procedureType                                               AS procedure_type,
        tender_supplyType                                                  AS supply_type,
        tender_mainCpv                                                     AS cpv,
        left(tender_mainCpv, 2)                                            AS cpv_division,
        buyer_id,
        buyer_name,
        buyer_buyerType                                                    AS buyer_type,
        buyer_nuts,
        bidder_id                                                          AS supplier_id,
        bidder_name                                                        AS supplier_name,
        TRY_CAST(lot_bidsCount AS INT)                                     AS bids_count,
        TRY_CAST(tender_publications_firstCallForTenderDate AS TIMESTAMP)  AS call_date,
        TRY_CAST(tender_bidDeadline AS DATE)                               AS bid_deadline,
        TRY_CAST(tender_publications_firstdContractAwardDate AS TIMESTAMP) AS award_date,
        TRY_CAST(bid_price_EUR AS DOUBLE)                                  AS bid_price_eur,
        TRY_CAST(tender_finalPrice_EUR AS DOUBLE)                          AS tender_final_eur,
        TRY_CAST(tender_lots_count AS INT)                                 AS lots_count,
        TRY_CAST(tender_indicator_INTEGRITY_SINGLE_BID AS DOUBLE)          AS ot_single_bid,
        TRY_CAST(tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION AS DOUBLE)
                                                                           AS ot_call_published,
        tender_publications_lastContractAwardUrl                           AS notice_url
    FROM read_csv([{files}], all_varchar=true, header=true, union_by_name=true,
                  filename=true, ignore_errors=true)
    WHERE lot_status = 'AWARDED'
      AND lower(bid_isWinning) IN ('yes', 'true')
),
win AS (
    SELECT *, count(*) OVER (PARTITION BY tender_id, lot_row_nr) AS n_winners
    FROM src
)
SELECT
    *,
    COALESCE(bid_price_eur,
             tender_final_eur / NULLIF(lots_count, 0) / n_winners)         AS value_eur,
    CASE WHEN bid_price_eur IS NOT NULL THEN 'bid'
         WHEN tender_final_eur IS NOT NULL THEN 'tender_split'
    END                                                                    AS value_source,
    {norm('buyer_name')}                                                   AS buyer_norm,
    {norm('supplier_name')}                                                AS supplier_norm,
    COALESCE(supplier_id, 'name:' || {norm('supplier_name')})              AS supplier_key
FROM win
"""

con = duckdb.connect()
con.sql(f"COPY ({query}) TO '{OUT_FILE}' (FORMAT parquet)")

print(f"Wrote {OUT_FILE}\n")
print(con.sql(f"""
    SELECT year,
           count(*)                                   AS awards,
           count(DISTINCT tender_id)                  AS tenders,
           round(avg((bids_count = 1)::INT), 3)       AS single_bid_rate,
           round(sum(value_eur) / 1e9, 2)             AS value_bn_eur,
           round(avg((value_eur IS NULL)::INT), 3)    AS value_missing
    FROM '{OUT_FILE}'
    GROUP BY 1 ORDER BY 1
""").fetchdf().to_string(index=False))