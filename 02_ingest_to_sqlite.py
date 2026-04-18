"""Ingest FEC bulk data into SQLite database.

Reads raw pipe-delimited FEC files in chunks and inserts into SQLite.
Only stores the columns needed for analysis to keep DB size manageable.
Idempotent: skips cycles already ingested.
"""

import sqlite3
import glob
import pandas as pd
from tqdm import tqdm
from config import RAW_DIR, DB_PATH, INDIV_COLS, INDIV_USECOLS, CM_COLS, parse_cycle_args

CHUNK_SIZE = 500_000


def create_tables(con):
    """Create tables (without indexes — those come after bulk load)."""
    con.executescript("""
        CREATE TABLE IF NOT EXISTS contributions (
            cmte_id TEXT,
            employer TEXT,
            occupation TEXT,
            transaction_dt TEXT,
            transaction_amt REAL,
            cycle INTEGER
        );

        CREATE TABLE IF NOT EXISTS committees (
            cmte_id TEXT,
            cmte_pty_affiliation TEXT,
            cycle INTEGER
        );
    """)


def cycle_already_ingested(con, table, cycle):
    cur = con.execute(f"SELECT 1 FROM {table} WHERE cycle = ? LIMIT 1", (cycle,))
    return cur.fetchone() is not None


def find_indiv_file(cycle):
    """Find the individual contributions text file for a cycle."""
    yy = f"{cycle % 100:02d}"
    indiv_dir = RAW_DIR / f"indiv{yy}"
    # The file is usually itcont.txt, but could vary
    candidates = glob.glob(str(indiv_dir / "itcont*.txt"))
    if not candidates:
        candidates = glob.glob(str(indiv_dir / "*.txt"))
    if not candidates:
        return None
    # Return the largest file (the actual data file)
    return max(candidates, key=lambda f: __import__("os").path.getsize(f))


def find_cm_file(cycle):
    """Find the committee master text file for a cycle."""
    yy = f"{cycle % 100:02d}"
    cm_dir = RAW_DIR / f"cm{yy}"
    candidates = glob.glob(str(cm_dir / "cm.txt"))
    if not candidates:
        candidates = glob.glob(str(cm_dir / "*.txt"))
    if not candidates:
        return None
    return candidates[0]


def ingest_committees(con, cycle):
    """Load committee master file into the committees table."""
    if cycle_already_ingested(con, "committees", cycle):
        print(f"  Committees for {cycle} already ingested, skipping.")
        return

    cm_file = find_cm_file(cycle)
    if cm_file is None:
        print(f"  WARNING: No committee file found for cycle {cycle}")
        return

    print(f"  Loading committees from {cm_file} ...")
    df = pd.read_csv(
        cm_file, sep="|", header=None, names=CM_COLS,
        usecols=["CMTE_ID", "CMTE_PTY_AFFILIATION"],
        encoding="latin-1", on_bad_lines="skip",
        dtype=str,
    )
    df.columns = ["cmte_id", "cmte_pty_affiliation"]
    df["cycle"] = cycle
    df.to_sql("committees", con, if_exists="append", index=False)
    print(f"  -> {len(df)} committees loaded.")


def ingest_contributions(con, cycle):
    """Load individual contributions in chunks into SQLite."""
    if cycle_already_ingested(con, "contributions", cycle):
        print(f"  Contributions for {cycle} already ingested, skipping.")
        return

    indiv_file = find_indiv_file(cycle)
    if indiv_file is None:
        print(f"  WARNING: No individual contributions file found for cycle {cycle}")
        return

    import os
    file_size = os.path.getsize(indiv_file)
    print(f"  Loading contributions from {indiv_file} ({file_size / 1e9:.2f} GB) ...")

    # Determine column indices for usecols
    usecol_indices = [INDIV_COLS.index(c) for c in INDIV_USECOLS]

    reader = pd.read_csv(
        indiv_file, sep="|", header=None, names=INDIV_COLS,
        usecols=usecol_indices,
        encoding="latin-1", on_bad_lines="skip",
        dtype={
            "CMTE_ID": str,
            "EMPLOYER": str,
            "OCCUPATION": str,
            "TRANSACTION_DT": str,
            "TRANSACTION_AMT": str,  # read as str first, convert later
        },
        chunksize=CHUNK_SIZE,
        low_memory=False,
    )

    total_rows = 0
    for i, chunk in enumerate(reader):
        # Convert amount to float, coercing errors to NaN
        chunk["TRANSACTION_AMT"] = pd.to_numeric(chunk["TRANSACTION_AMT"], errors="coerce")

        # Rename columns to lowercase for DB
        chunk.columns = [c.lower() for c in chunk.columns]
        chunk["cycle"] = cycle

        chunk.to_sql("contributions", con, if_exists="append", index=False)
        total_rows += len(chunk)

        if (i + 1) % 10 == 0:
            print(f"    ... {total_rows:,} rows ingested")

    print(f"  -> {total_rows:,} total contributions loaded for cycle {cycle}.")


def build_indexes(con):
    """Create indexes after all data is loaded (much faster than indexing during insert)."""
    print("\nBuilding indexes ...")
    indexes = [
        "CREATE INDEX IF NOT EXISTS idx_contrib_employer ON contributions(employer);",
        "CREATE INDEX IF NOT EXISTS idx_contrib_cmte_id ON contributions(cmte_id);",
        "CREATE INDEX IF NOT EXISTS idx_contrib_cycle ON contributions(cycle);",
        "CREATE INDEX IF NOT EXISTS idx_cm_cmte_id ON committees(cmte_id);",
        "CREATE INDEX IF NOT EXISTS idx_cm_cycle ON committees(cycle);",
    ]
    for sql in indexes:
        print(f"  {sql[:60]}...")
        con.execute(sql)
    con.commit()
    print("Indexes built.")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Ingest FEC bulk data into SQLite")
    parser.add_argument(
        "--cycles", type=int, nargs="+",
        help="Specific cycles to process. Default: all available.",
    )
    parser.add_argument(
        "--no-index", action="store_true",
        help="Skip index building (useful for incremental batches).",
    )
    args = parser.parse_args()

    if args.cycles:
        cycles = args.cycles
    else:
        from config import get_available_cycles
        cycles = get_available_cycles()

    print(f"Processing cycles: {cycles}", flush=True)

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(str(DB_PATH))

    # Performance pragmas for bulk ingest
    con.execute("PRAGMA journal_mode=WAL;")
    con.execute("PRAGMA synchronous=OFF;")
    con.execute("PRAGMA cache_size=-2000000;")  # ~2GB cache
    con.execute("PRAGMA temp_store=MEMORY;")

    create_tables(con)

    for cycle in cycles:
        print(f"\n{'='*60}", flush=True)
        print(f"Cycle {cycle}", flush=True)
        print(f"{'='*60}", flush=True)
        ingest_committees(con, cycle)
        ingest_contributions(con, cycle)
        con.commit()

    if not args.no_index:
        build_indexes(con)

    # Summary
    print(f"\n{'='*60}", flush=True)
    print("Ingestion summary:", flush=True)
    print(f"{'='*60}", flush=True)
    cur = con.execute("SELECT cycle, COUNT(*) FROM contributions GROUP BY cycle ORDER BY cycle")
    for row in cur:
        print(f"  Cycle {row[0]}: {row[1]:,} contributions", flush=True)
    cur = con.execute("SELECT COUNT(*) FROM contributions")
    print(f"  Total: {cur.fetchone()[0]:,} contributions", flush=True)
    cur = con.execute("SELECT COUNT(*) FROM committees")
    print(f"  Total: {cur.fetchone()[0]:,} committee records", flush=True)

    con.close()
    print(f"\nDatabase saved to: {DB_PATH}", flush=True)
    print(f"Database size: {DB_PATH.stat().st_size / 1e9:.2f} GB", flush=True)


if __name__ == "__main__":
    main()
