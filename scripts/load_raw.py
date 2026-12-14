"""Step 2a: copy Freddie Mac's sample files into SQLite, exactly as they are.

Run from the project folder:
    python scripts/load_raw.py

What it does, in plain English:
  * Opens each data/raw/sample_YYYY.zip without unzipping it to disk.
  * Reads the pipe-delimited (|) text files line by line.
  * Writes every value as TEXT into two "raw" tables:
        raw_origination  one row per loan (credit score, LTV, DTI, ...)
        raw_performance  one row per loan per month (balance, days late, ...)
  * Column names come from Freddie Mac's own header file in data/reference/.

Why keep everything as TEXT? The raw layer is a faithful copy. Converting
types, and deciding what "9999" or "RA" mean, happens later in SQL
(sql/01_staging), where every rule is written down and testable.

Where is the database? Outside OneDrive, because a database of more than
1 GB that changes during a load syncs badly and can get locked. Set
FREDDIE_DB to use a different path.
"""
import os
import re
import sqlite3
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
HEADERS_ZIP = ROOT / "data" / "reference" / "file_headers_july_2026.zip"
DB_PATH = Path(os.environ.get("FREDDIE_DB", Path.home() / "freddie-data" / "freddie.db"))
BATCH = 50_000  # rows written per round trip; bigger is faster, uses more memory


# A few of Freddie Mac's names are long; these get shorter, clearer ones.
RENAME = {
    "METROPOLITAN STATISTICAL AREA (MSA) OR METROPOLITAN DIVISION": "msa",
    "MORTGAGE INSURANCE PERCENTAGE (MI %)": "mi_pct",
    "ORIGINAL COMBINED LOAN-TO-VALUE (CLTV)": "original_cltv",
    "ORIGINAL DEBT-TO-INCOME (DTI) RATIO": "original_dti",
    "ORIGINAL LOAN-TO-VALUE (LTV)": "original_ltv",
    "INTEREST ONLY (I/O) INDICATOR": "interest_only_indicator",
    "UNDERWRITING DEFECT AND MAJOR SERVICING DEFECT SETTLEMENT DATE": "defect_settlement_date",
    "DUE DATE OF LAST PAID INSTALLMENT (DDLPI)": "ddlpi",
    "ESTIMATED LOAN-TO-VALUE (ELTV)": "estimated_ltv",
}


def snake(name: str) -> str:
    """'CURRENT LOAN DELINQUENCY STATUS' -> 'current_loan_delinquency_status'."""
    return RENAME.get(name) or re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def read_headers() -> dict[str, list[str]]:
    """Column names for each file type, from Freddie Mac's header file."""
    with zipfile.ZipFile(HEADERS_ZIP) as z:
        orig = z.read("origination_data_file_header.txt").decode().strip().split("|")
        perf = z.read("performance_data_file_header.txt").decode().strip().split("|")
    return {"origination": [snake(c) for c in orig], "performance": [snake(c) for c in perf]}


def load_file(con, table: str, columns: list[str], zf: zipfile.ZipFile, member: str, vintage: int) -> int:
    """Stream one text file from inside a zip into a raw table."""
    placeholders = ", ".join("?" * (len(columns) + 1))
    sql = f"INSERT INTO {table} VALUES ({placeholders})"
    n, batch = 0, []
    with zf.open(member) as f:
        for line in f:
            values = line.decode("utf-8").rstrip("\r\n").split("|")
            if len(values) != len(columns):
                raise ValueError(f"{member} line {n + 1}: {len(values)} fields, expected {len(columns)}")
            batch.append((vintage, *values))
            if len(batch) == BATCH:
                con.executemany(sql, batch)
                n += len(batch)
                batch.clear()
                print(f"\r    {member}: {n:,} rows", end="", flush=True)
    con.executemany(sql, batch)
    n += len(batch)
    print(f"\r    {member}: {n:,} rows")
    return n


def main() -> None:
    zips = sorted(RAW.glob("sample_*.zip"))
    if not zips:
        sys.exit(f"No sample_YYYY.zip files in {RAW}")
    headers = read_headers()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    print(f"Database: {DB_PATH}")

    con = sqlite3.connect(DB_PATH)
    # Speed settings for a one-off bulk load. Safe here: if the load fails,
    # we simply run it again from the zips.
    con.execute("PRAGMA journal_mode = OFF")
    con.execute("PRAGMA synchronous = OFF")

    for kind, cols in headers.items():
        con.execute(f"DROP TABLE IF EXISTS raw_{kind}")
        con.execute(f"CREATE TABLE raw_{kind} (vintage INTEGER, {', '.join(c + ' TEXT' for c in cols)})")

    start = time.time()
    for path in zips:
        vintage = int(path.stem.split("_")[1])
        print(f"  {path.name}")
        with zipfile.ZipFile(path) as zf:
            load_file(con, "raw_origination", headers["origination"], zf, f"sample_orig_{vintage}.txt", vintage)
            load_file(con, "raw_performance", headers["performance"], zf, f"sample_perf_{vintage}.txt", vintage)
        con.commit()

    print("  Indexing loan_identifier ...")
    con.execute("CREATE INDEX idx_raw_perf_loan ON raw_performance (loan_identifier, period)")
    con.execute("CREATE INDEX idx_raw_orig_loan ON raw_origination (loan_identifier)")
    con.commit()
    con.close()
    size_gb = DB_PATH.stat().st_size / 1e9
    print(f"Raw load done in {time.time() - start:,.0f}s. Database size: {size_gb:.2f} GB")


if __name__ == "__main__":
    main()
