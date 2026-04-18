"""Additional industry analysis: AI companies, Trump-aligned companies, and more."""

import sqlite3
import pandas as pd
import numpy as np
import re
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from config import OUTPUT_DIR, DB_PATH

SCIENTIST_KEYWORDS = [
    "ENGINEER", "GEOLOGIST", "CHEMIST", "GEOPHYSICIST",
    "SCIENTIST", "RESEARCHER", "PHYSICIST", "GEOSCIENTIST",
    "TECHNOLOGIST", "BIOLOGIST", "MATHEMATICIAN",
    "DATA SCIENTIST", "SOFTWARE ENGINEER", "PROGRAMMER",
    "MACHINE LEARNING", "AI RESEARCH",
]
EXECUTIVE_KEYWORDS = [
    "CHAIRMAN", "CEO", "COO", "CFO", "CTO",
    "VICE PRESIDENT", "VP", "PRESIDENT",
    "EXECUTIVE", "DIRECTOR", "OFFICER",
]

INDUSTRIES = {
    "AI Companies": {
        "include": ["OPENAI", "ANTHROPIC", "DEEPMIND", "PALANTIR",
                     "SCALE AI", "DATABRICKS", "C3 AI", "C3.AI",
                     "HUGGING FACE", "COHERE", "STABILITY AI",
                     "MIDJOURNEY", "XAI", "INFLECTION AI"],
        "exclude": [],
    },
    "Trump-Aligned": {
        "include": ["TESLA", "SPACEX", "PALANTIR", "ORACLE",
                     "BLACKSTONE", "CANTOR FITZGERALD",
                     "ANDURIL", "KOCH INDUSTRIES", "KOCH IND",
                     "LAS VEGAS SANDS", "ADELSON", "FOXCONN",
                     "PETER THIEL", "FOUNDERS FUND",
                     "TRUTH SOCIAL", "TRUMP ORG", "TRUMP HOTEL",
                     "NEWSMAX", "BREITBART", "DAILY WIRE",
                     "RUMBLE"],
        "exclude": [],
    },
    "Musk Companies": {
        "include": ["TESLA", "SPACEX", "SPACE X", "BORING COMPANY",
                     "NEURALINK", "XAI", "X CORP", "STARLINK"],
        "exclude": [],
    },
    "Automotive": {
        "include": ["GENERAL MOTORS", "FORD MOTOR", "STELLANTIS",
                     "CHRYSLER", "TOYOTA", "HONDA", "BMW",
                     "MERCEDES", "VOLKSWAGEN", "RIVIAN", "LUCID MOTORS"],
        "exclude": ["FORD FOUNDATION", "FORD SCHOOL", "FORD HOSPITAL"],
    },
    "Mining/Materials": {
        "include": ["FREEPORT-MCMORAN", "FREEPORT MCMORAN", "NEWMONT",
                     "ALCOA", "NUCOR", "US STEEL", "UNITED STATES STEEL",
                     "RIO TINTO", "BHP", "BARRICK GOLD",
                     "SOUTHERN COPPER", "CLEVELAND-CLIFFS"],
        "exclude": [],
    },
    "Consulting": {
        "include": ["MCKINSEY", "BOSTON CONSULTING", "BCG",
                     "BAIN & COMPANY", "BAIN AND COMPANY",
                     "DELOITTE", "ACCENTURE", "KPMG",
                     "ERNST & YOUNG", "PRICEWATERHOUSECOOPERS", "PWC"],
        "exclude": [],
    },
    "Media/Social": {
        "include": ["DISNEY", "WARNER", "NBC", "CBS", "ABC",
                     "FOX NEWS", "FOX CORP", "21ST CENTURY FOX",
                     "COMCAST", "PARAMOUNT", "NETFLIX",
                     "SPOTIFY", "SNAP INC", "SNAPCHAT",
                     "TWITTER", "X CORP", "REDDIT", "PINTEREST",
                     "TIKTOK", "BYTEDANCE"],
        "exclude": ["FOX ROTHSCHILD"],  # law firm
    },
}

CYCLES = [2008, 2010, 2012, 2014, 2016, 2018, 2020, 2022, 2024]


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


def query_industry(con, name, patterns):
    include_re = re.compile("|".join(re.escape(p) for p in patterns["include"]), re.IGNORECASE)
    exclude_re = re.compile("|".join(re.escape(p) for p in patterns["exclude"]), re.IGNORECASE) if patterns["exclude"] else None
    all_results = []
    CHUNK = 2_000_000
    for cycle in CYCLES:
        cnt = con.execute("SELECT COUNT(*) FROM contributions WHERE cycle = ?", (cycle,)).fetchone()[0]
        if cnt == 0:
            continue
        cm = pd.read_sql_query(
            "SELECT cmte_id, cmte_pty_affiliation FROM committees WHERE cycle = ?", con, params=(cycle,))
        cycle_matches = 0
        offset = 0
        while offset < cnt:
            df = pd.read_sql_query(
                "SELECT cmte_id, employer, occupation, transaction_amt "
                "FROM contributions WHERE cycle = ? LIMIT ? OFFSET ?",
                con, params=(cycle, CHUNK, offset))
            offset += len(df)
            mask = df["employer"].fillna("").str.contains(include_re, na=False)
            df = df[mask]
            if len(df) > 0 and exclude_re:
                df = df[~df["employer"].fillna("").str.contains(exclude_re, na=False)]
            if len(df) > 0:
                df = df.merge(cm, on="cmte_id", how="left")
                df["cycle"] = cycle
                df["role"] = df["occupation"].apply(classify_occupation)
                df["party"] = df["cmte_pty_affiliation"].apply(classify_party)
                df["transaction_amt"] = pd.to_numeric(df["transaction_amt"], errors="coerce")
                all_results.append(df)
                cycle_matches += len(df)
        print(f"  {name} {cycle}: {cycle_matches:,}", flush=True)
    if not all_results:
        return pd.DataFrame()
    return pd.concat(all_results, ignore_index=True).dropna(subset=["transaction_amt"])


def compute_rep_fraction(df):
    results = []
    for role_name, role_filter in [("All", None), ("Scientists", "scientist"), ("Executives", "executive")]:
        subset = df if role_filter is None else df[df["role"] == role_filter]
        for cycle in sorted(df["cycle"].unique()):
            cd = subset[subset["cycle"] == cycle]
            rep = cd.loc[cd["party"] == "republican", "transaction_amt"].sum()
            dem = cd.loc[cd["party"] == "democrat", "transaction_amt"].sum()
            two_party = rep + dem
            frac = rep / two_party if two_party > 0 else np.nan
            results.append({"cycle": cycle, "role": role_name, "frac_republican": frac, "n_donations": len(cd)})
    return pd.DataFrame(results)


def main():
    print(f"Using: {DB_PATH} ({DB_PATH.stat().st_size / 1e9:.1f} GB)", flush=True)
    con = sqlite3.connect(str(DB_PATH))
    con.execute("PRAGMA cache_size=-500000;")

    industry_stats = {}
    for name, patterns in INDUSTRIES.items():
        print(f"\n{'='*50}\n{name}\n{'='*50}", flush=True)
        df = query_industry(con, name, patterns)
        if len(df) == 0:
            print(f"  No data for {name}", flush=True)
            continue
        stats = compute_rep_fraction(df)
        industry_stats[name] = stats
        print(f"  Total: {len(df):,}", flush=True)

        # Also print top employers found
        top = df.groupby(df["employer"].str.upper())["transaction_amt"].agg(["count", "sum"]).sort_values("count", ascending=False).head(10)
        print(f"  Top employers:", flush=True)
        for emp, row in top.iterrows():
            print(f"    {emp[:40]:40s} n={int(row['count']):>7,}  ${row['sum']:>12,.0f}", flush=True)

        for role in ["All", "Scientists", "Executives"]:
            rs = stats[(stats["role"] == role) & (stats["cycle"] >= 2016)]
            if len(rs) > 0 and rs["n_donations"].sum() >= 20:
                print(f"    {role}: {rs['frac_republican'].mean():.1%} Rep avg (2016-24)", flush=True)
    con.close()

    # ── Figures ──────────────────────────────────────────────────────────
    n = len(industry_stats)
    if n == 0:
        return
    cols = min(n, 4)
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(5 * cols, 4.5 * rows), sharex=True, sharey=True)
    if n == 1:
        axes = [axes]
    else:
        axes = axes.flatten()
    colors = {"All": "#333333", "Scientists": "#2166ac", "Executives": "#b2182b"}
    markers = {"All": "o", "Scientists": "s", "Executives": "^"}

    for idx, (name, stats) in enumerate(industry_stats.items()):
        ax = axes[idx]
        for role in ["All", "Scientists", "Executives"]:
            rd = stats[(stats["role"] == role) & (stats["n_donations"] >= 10)]
            if len(rd) == 0:
                continue
            ax.plot(rd["cycle"], rd["frac_republican"],
                    color=colors[role], marker=markers[role],
                    markersize=5, linewidth=1.5, label=role, alpha=0.9)
        ax.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.8, alpha=0.5)
        ax.set_title(name, fontsize=11, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.3)
        if idx == 0:
            ax.legend(loc="best", fontsize=7)
        if idx >= (rows - 1) * cols:
            ax.tick_params(axis='x', rotation=45)
        if idx % cols == 0:
            ax.set_ylabel("% Rep (two-party)", fontsize=9)
    for idx in range(n, len(axes)):
        axes[idx].set_visible(False)

    fig.suptitle("Additional Industries: Scientist vs Executive Polarization\n(FEC 2008-2024, Full DB)",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT_DIR / "additional_industries.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / "additional_industries.pdf", bbox_inches="tight")
    print(f"\nFigure saved.", flush=True)

    # ── Summary ──────────────────────────────────────────────────────────
    print(f"\n\n{'='*80}", flush=True)
    print("ADDITIONAL INDUSTRIES SUMMARY (2016-2024 avg, min 20 donations)", flush=True)
    print("="*80, flush=True)
    print(f"{'Industry':<20} {'All':>8} {'Scientists':>12} {'Executives':>12} {'Gap':>8} {'N total':>10}", flush=True)
    print("-"*75, flush=True)
    for name, stats in industry_stats.items():
        recent = stats[stats["cycle"] >= 2016]
        n_total = recent[recent["role"] == "All"]["n_donations"].sum()
        if n_total < 20:
            continue
        all_avg = recent[recent["role"] == "All"]["frac_republican"].mean()
        sci_r = recent[(recent["role"] == "Scientists") & (recent["n_donations"] >= 10)]
        exe_r = recent[(recent["role"] == "Executives") & (recent["n_donations"] >= 10)]
        sci_avg = sci_r["frac_republican"].mean() if len(sci_r) > 0 else float("nan")
        exe_avg = exe_r["frac_republican"].mean() if len(exe_r) > 0 else float("nan")
        gap = exe_avg - sci_avg if not (np.isnan(sci_avg) or np.isnan(exe_avg)) else float("nan")
        sci_s = f"{sci_avg:.1%}" if not np.isnan(sci_avg) else "N/A"
        exe_s = f"{exe_avg:.1%}" if not np.isnan(exe_avg) else "N/A"
        gap_s = f"{gap:+.1%}" if not np.isnan(gap) else "N/A"
        print(f"{name:<20} {all_avg:>7.1%} {sci_s:>11} {exe_s:>11} {gap_s:>7} {n_total:>9,}", flush=True)


if __name__ == "__main__":
    main()
