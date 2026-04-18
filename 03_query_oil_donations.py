"""Query SQLite for oil company employee donations and classify by role/party.

Produces output/oil_donations.parquet for analysis.
"""

import sqlite3
import pandas as pd
from config import (
    DB_PATH, OUTPUT_DIR,
    OIL_COMPANY_PATTERNS, EMPLOYER_EXCLUSIONS,
    SCIENTIST_KEYWORDS, EXECUTIVE_KEYWORDS,
)


def build_query():
    """Build SQL query to extract oil company employee donations with party info.

    Uses LIKE without UPPER() — SQLite LIKE is case-insensitive for ASCII by default.
    Splits into a subquery to filter contributions first (uses employer index),
    then joins with committees.
    """
    # LIKE clauses for oil company patterns (case-insensitive in SQLite)
    include_clauses = [
        f"employer LIKE '%{pat.strip()}%'" for pat in OIL_COMPANY_PATTERNS
    ]
    include_sql = " OR ".join(include_clauses)

    # Exclusion clauses
    exclude_clauses = [
        f"employer NOT LIKE '%{pat}%'" for pat in EMPLOYER_EXCLUSIONS
    ]
    exclude_sql = " AND ".join(exclude_clauses)

    query = f"""
    SELECT
        f.employer,
        f.occupation,
        f.transaction_dt,
        f.transaction_amt,
        f.cycle,
        cm.cmte_pty_affiliation
    FROM (
        SELECT cmte_id, employer, occupation, transaction_dt, transaction_amt, cycle
        FROM contributions
        WHERE ({include_sql})
          AND {exclude_sql}
    ) f
    JOIN committees cm
        ON f.cmte_id = cm.cmte_id AND f.cycle = cm.cycle
    """
    return query


def classify_occupation(occupation):
    """Classify occupation as scientist, executive, or other."""
    if not isinstance(occupation, str):
        return "other"
    occ = occupation.upper()
    # Check scientist first (per paper methodology)
    for kw in SCIENTIST_KEYWORDS:
        if kw in occ:
            return "scientist"
    for kw in EXECUTIVE_KEYWORDS:
        if kw in occ:
            return "executive"
    return "other"


def classify_party(pty_code):
    """Map committee party affiliation code to party label."""
    if not isinstance(pty_code, str):
        return "other"
    code = pty_code.strip().upper()
    if code == "REP":
        return "republican"
    elif code == "DEM":
        return "democrat"
    else:
        return "other"


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Connecting to database ...")
    con = sqlite3.connect(str(DB_PATH))

    query = build_query()
    print("Running query (this may take a few minutes) ...")
    print(f"Query preview:\n{query[:500]}...\n")

    df = pd.read_sql_query(query, con)
    con.close()

    print(f"Raw query returned {len(df):,} rows.")

    # Classify
    df["role"] = df["occupation"].apply(classify_occupation)
    df["party"] = df["cmte_pty_affiliation"].apply(classify_party)

    # Convert transaction_amt to numeric
    df["transaction_amt"] = pd.to_numeric(df["transaction_amt"], errors="coerce")

    # Drop rows with no amount
    before = len(df)
    df = df.dropna(subset=["transaction_amt"])
    print(f"Dropped {before - len(df)} rows with missing amounts.")

    # Summary
    print(f"\nFiltered dataset: {len(df):,} donations")
    print(f"\nBy cycle:")
    print(df.groupby("cycle").agg(
        n_donations=("transaction_amt", "count"),
        total_amount=("transaction_amt", "sum"),
    ).to_string())

    print(f"\nBy role:")
    print(df["role"].value_counts().to_string())

    print(f"\nBy party:")
    print(df["party"].value_counts().to_string())

    print(f"\nTop employers:")
    print(df.groupby("employer")["transaction_amt"].sum().sort_values(ascending=False).head(20).to_string())

    # Save
    out_path = OUTPUT_DIR / "oil_donations.parquet"
    df.to_parquet(out_path, index=False)
    print(f"\nSaved to {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
