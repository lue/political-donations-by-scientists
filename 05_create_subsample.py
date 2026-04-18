"""Create a random 1% subsample of the main donations database for faster experimentation."""

import sqlite3
import os
from config import DB_PATH

SAMPLE_DB_PATH = DB_PATH.parent / "donations_sample_1pct.db"
SAMPLE_FRACTION = 0.01  # 1%


def main():
    if SAMPLE_DB_PATH.exists():
        os.remove(str(SAMPLE_DB_PATH))
        print(f"Removed existing {SAMPLE_DB_PATH}")

    print(f"Source DB: {DB_PATH}")
    print(f"Sample DB: {SAMPLE_DB_PATH}")
    print(f"Sample fraction: {SAMPLE_FRACTION*100:.0f}%")

    src = sqlite3.connect(str(DB_PATH))
    dst = sqlite3.connect(str(SAMPLE_DB_PATH))

    # Performance pragmas
    dst.execute("PRAGMA journal_mode=WAL;")
    dst.execute("PRAGMA synchronous=OFF;")
    dst.execute("PRAGMA cache_size=-1000000;")

    # Create tables in destination
    dst.executescript("""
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

    # Sample contributions using random()
    # SQLite's random() returns a 64-bit signed integer; we use ABS(random()) % 100 < 1
    print("\nSampling contributions (1%) ...")
    src_count = src.execute("SELECT COUNT(*) FROM contributions").fetchone()[0]
    print(f"  Source has {src_count:,} contributions")

    # Sample contributions using chunked reads
    CHUNK = 1_000_000
    sample_total = 0
    offset = 0
    while offset < src_count:
        rows = src.execute(
            "SELECT cmte_id, employer, occupation, transaction_dt, transaction_amt, cycle "
            "FROM contributions LIMIT ? OFFSET ?",
            (CHUNK, offset)
        ).fetchall()
        if not rows:
            break
        # Random 1% sample
        sampled = [r for r in rows if abs(hash(str(r))) % 100 < 1]
        if sampled:
            dst.executemany(
                "INSERT INTO contributions VALUES (?,?,?,?,?,?)", sampled
            )
        sample_total += len(sampled)
        offset += len(rows)
        if offset % 10_000_000 == 0:
            print(f"    ... processed {offset:,} / {src_count:,}", flush=True)
    dst.commit()

    print(f"  Sampled {sample_total:,} contributions ({sample_total/src_count*100:.2f}%)")

    # Copy ALL committees (small table, needed for joins)
    print("\nCopying all committees ...")
    cm_rows = src.execute("SELECT cmte_id, cmte_pty_affiliation, cycle FROM committees").fetchall()
    dst.executemany("INSERT INTO committees VALUES (?,?,?)", cm_rows)
    dst.commit()

    cm_count = dst.execute("SELECT COUNT(*) FROM committees").fetchone()[0]
    print(f"  Copied {cm_count:,} committee records")

    # Build indexes
    print("\nBuilding indexes ...")
    dst.execute("CREATE INDEX idx_contrib_employer ON contributions(employer);")
    dst.execute("CREATE INDEX idx_contrib_cmte_id ON contributions(cmte_id);")
    dst.execute("CREATE INDEX idx_contrib_cycle ON contributions(cycle);")
    dst.execute("CREATE INDEX idx_cm_cmte_id ON committees(cmte_id);")
    dst.execute("CREATE INDEX idx_cm_cycle ON committees(cycle);")
    dst.commit()

    # Summary by cycle
    print("\nSample DB summary:")
    cur = dst.execute("SELECT cycle, COUNT(*) FROM contributions GROUP BY cycle ORDER BY cycle")
    for row in cur:
        print(f"  Cycle {row[0]}: {row[1]:,}")

    dst.close()
    src.close()

    size_mb = SAMPLE_DB_PATH.stat().st_size / 1e6
    print(f"\nSample database saved: {SAMPLE_DB_PATH} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
