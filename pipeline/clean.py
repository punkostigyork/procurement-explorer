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
        TRY_CAST(bid_row_nr AS BIGINT)                                     AS bid_row_nr,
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
-- distinct winning bids per lot (a consortium = 1 bid, several rows)
lot_bids AS (
    SELECT tender_id, lot_row_nr, count(DISTINCT bid_row_nr) AS n_winning_bids
    FROM src GROUP BY 1, 2
),
-- rows sharing one bid: consortium members x joint buyers
bid_rows AS (
    SELECT tender_id, lot_row_nr, bid_row_nr, count(*) AS rows_per_bid
    FROM src GROUP BY 1, 2, 3
),
valued AS (
    SELECT
        s.*,
        b.n_winning_bids,
        COALESCE(r.rows_per_bid, 1)                                        AS rows_per_bid,
        COALESCE(s.bid_price_eur / COALESCE(r.rows_per_bid, 1),
                 s.tender_final_eur / NULLIF(s.lots_count, 0)
                     / NULLIF(b.n_winning_bids, 0) / COALESCE(r.rows_per_bid, 1))
                                                                           AS value_eur,
        CASE WHEN s.bid_price_eur IS NOT NULL THEN 'bid'
             WHEN s.tender_final_eur IS NOT NULL THEN 'tender_split'
        END                                                                AS value_source
    FROM src s
    JOIN lot_bids b USING (tender_id, lot_row_nr)
    LEFT JOIN bid_rows r USING (tender_id, lot_row_nr, bid_row_nr)
)
SELECT
    *,
    value_eur > 100 * median(value_eur) OVER (PARTITION BY cpv_division)  AS value_suspect,
    {norm('buyer_name')}                                                   AS buyer_norm,
    {norm('supplier_name')}                                                AS supplier_norm,
    COALESCE(supplier_id, 'name:' || {norm('supplier_name')})              AS supplier_key
FROM valued
"""

con = duckdb.connect()
con.sql(f"COPY ({query}) TO '{OUT_FILE}' (FORMAT parquet)")

print(f"Wrote {OUT_FILE}\n")
print(con.sql(f"""
    SELECT year,
           count(*)                                      AS awards,
           count(DISTINCT tender_id)                     AS tenders,
           round(avg((bids_count = 1)::INT), 3)          AS single_bid_rate,
           round(sum(value_eur) / 1e9, 2)                AS value_bn_eur,
           round(sum(value_eur) FILTER (NOT value_suspect) / 1e9, 2) AS value_bn_eur_clean,
           round(avg(value_suspect::INT), 4)             AS suspect_share,
           round(avg((value_eur IS NULL)::INT), 3)       AS value_missing
    FROM '{OUT_FILE}'
    GROUP BY 1 ORDER BY 1
""").fetchdf().to_string(index=False))