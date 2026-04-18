"""Fast oil company query - processes cycle by cycle with Python regex filtering."""

import sqlite3
import pandas as pd
import re
from config import (
    DB_PATH, OUTPUT_DIR, ALL_CYCLES,
    OIL_COMPANY_PATTERNS, EMPLOYER_EXCLUSIONS,
    SCIENTIST_KEYWORDS, EXECUTIVE_KEYWORDS,
)

include_re = re.compile("|".join(re.escape(p.strip()) for p in OIL_COMPANY_PATTERNS), re.IGNORECASE)
exclude_re = re.compile("|".join(re.escape(p) for p in EMPLOYER_EXCLUSIONS), re.IGNORECASE)


def classify_occupation(occ):
    if not isinstance(occ, str):
        return "other"
    occ = occ.upper()
    for kw in SCIENTIST_KEYWORDS:
        if kw in occ:
            return "scientist"
    for kw in EXECUTIVE_KEYWORDS:
        if kw in occ:
            return "executive"
    return "other"


def classify_party(code):
    if not isinstance(code, str):
        return "other"
    c = code.strip().upper()
    if c == "REP":
        return "republican"
    if c == "DEM":
        return "democrat"
    return "other"


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(DB_PATH))
    con.execute("PRAGMA cache_size=-500000;")

    all_results = []
    CHUNK = 2_000_000

    for cycle in ALL_CYCLES:
        cnt = con.execute("SELECT COUNT(*) FROM contributions WHERE cycle = ?", (cycle,)).fetchone()[0]
        if cnt == 0:
            continue

        cm = pd.read_sql_query(
            "SELECT cmte_id, cmte_pty_affiliation FROM committees WHERE cycle = ?",
            con, params=(cycle,)
        )

        cycle_matches = 0
        offset = 0
        while offset < cnt:
            df = pd.read_sql_query(
                "SELECT cmte_id, employer, occupation, transaction_dt, transaction_amt "
                "FROM contributions WHERE cycle = ? LIMIT ? OFFSET ?",
                con, params=(cycle, CHUNK, offset)
            )
            offset += len(df)

            mask = df["employer"].fillna("").str.contains(include_re, na=False)
            df = df[mask]
            if len(df) > 0:
                mask_excl = df["employer"].fillna("").str.contains(exclude_re, na=False)
                df = df[~mask_excl]

            if len(df) > 0:
                df = df.merge(cm, on="cmte_id", how="left")
                df["cycle"] = cycle
                df["role"] = df["occupation"].apply(classify_occupation)
                df["party"] = df["cmte_pty_affiliation"].apply(classify_party)
                df["transaction_amt"] = pd.to_numeric(df["transaction_amt"], errors="coerce")
                all_results.append(df)
                cycle_matches += len(df)

        print(f"Cycle {cycle}: {cnt:,} rows -> {cycle_matches:,} oil matches", flush=True)

    con.close()

    df_all = pd.concat(all_results, ignore_index=True)
    df_all = df_all.dropna(subset=["transaction_amt"])
    print(f"\nTotal: {len(df_all):,} oil company donations", flush=True)

    out_path = OUTPUT_DIR / "oil_donations.parquet"
    df_all.to_parquet(out_path, index=False)
    print(f"Saved to {out_path} ({out_path.stat().st_size / 1e6:.1f} MB)", flush=True)

    print(f"\nBy role:", flush=True)
    print(df_all["role"].value_counts().to_string(), flush=True)
    print(f"\nBy party:", flush=True)
    print(df_all["party"].value_counts().to_string(), flush=True)


if __name__ == "__main__":
    main()
