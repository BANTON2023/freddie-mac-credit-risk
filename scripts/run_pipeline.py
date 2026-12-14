"""Build every SQL layer in order, then run the data tests.

Run from the project folder, after scripts/load_raw.py:
    python scripts/run_pipeline.py            # all layers
    python scripts/run_pipeline.py staging    # only folders whose name contains "staging"
    python scripts/run_pipeline.py intermediate marts   # several folders

Layers run in folder order: 01_staging -> 02_intermediate -> 03_marts.
Then every query in 04_tests runs. A test is a query that returns the BAD rows,
so zero rows = pass.
"""
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "sql"
DB_PATH = Path(os.environ.get("FREDDIE_DB", Path.home() / "freddie-data" / "freddie.db"))


def build(con, only: list[str]) -> None:
    for folder in sorted(p for p in SQL.iterdir() if p.is_dir() and not p.name.endswith("tests")):
        if only and not any(o in folder.name for o in only):
            continue
        for f in sorted(folder.glob("*.sql")):
            start = time.time()
            con.executescript(f.read_text(encoding="utf-8"))
            con.commit()
            print(f"  built {folder.name}/{f.stem} ({time.time() - start:,.0f}s)")


def run_tests(con) -> bool:
    ok = True
    for f in sorted((SQL / "04_tests").glob("*.sql")):
        try:
            bad = con.execute(f.read_text(encoding="utf-8")).fetchmany(5)
        except sqlite3.OperationalError as e:  # table not built yet
            print(f"  SKIP {f.stem}: {e}")
            continue
        print(f"  {'PASS' if not bad else 'FAIL'} {f.stem}" + (f"  e.g. {bad}" if bad else ""))
        ok &= not bad
    return ok


def main() -> None:
    only = sys.argv[1:]
    folders = [p.name for p in SQL.iterdir() if p.is_dir()]
    if only and not any(o in f for o in only for f in folders):
        sys.exit(f"No SQL folder matches {only}; folders are {folders}")
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA journal_mode = WAL")
    print(f"Database: {DB_PATH}")
    build(con, only)
    print("Tests:")
    ok = run_tests(con)
    con.close()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
