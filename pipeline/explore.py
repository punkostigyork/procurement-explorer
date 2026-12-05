"""Quick look at one raw OpenTender CSV: columns, types, size, missing rates."""
import sys
from pathlib import Path

import duckdb

path = Path("data/raw/data-hu-2024.csv")
if not path.exists():
    sys.exit(f"Not found: {path}")
print("File:", path.name)

con = duckdb.connect()
src = f"read_csv_auto('{path}', sample_size=-1, ignore_errors=true)"

cols = con.sql(f"DESCRIBE SELECT * FROM {src}").fetchall()
print(f"\n{len(cols)} columns:")
for name, dtype, *_ in cols:
    print(f"  {name:60s} {dtype}")

n = con.sql(f"SELECT count(*) FROM {src}").fetchall()[0][0]
print(f"\nRows: {n:,}")

# Missing rate per column, lowest first: tells us which flags are computable
nulls = ", ".join(f'avg(("{c[0]}" IS NULL)::INT) AS "{c[0]}"' for c in cols)
rates = con.sql(f"SELECT {nulls} FROM {src}").df().T[0].sort_values()
print("\nShare missing per column:")
print(rates.to_string())

for col in ["tender_procedureType", "lot_status", "bid_isWinning", "buyer_buyerType",
            "tender_indicator_INTEGRITY_SINGLE_BID",
            "tender_indicator_INTEGRITY_CALL_FOR_TENDER_PUBLICATION"]:
    print(f"\n== {col}")
    print(con.sql(f'SELECT "{col}" AS v, count(*) AS n FROM {src} GROUP BY 1 ORDER BY n DESC LIMIT 15').fetchdf().to_string(index=False))

print("\n== winners per lot")
print(con.sql(f"""
    SELECT n_winners, count(*) AS lots FROM (
        SELECT tender_id, lot_row_nr, sum(bid_isWinning::INT) AS n_winners
        FROM {src} GROUP BY 1, 2) GROUP BY 1 ORDER BY 1
""").fetchdf().to_string(index=False))