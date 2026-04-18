"""Cycle-by-cycle evolution of scientist vs executive gap across all industries.

Shows how the polarization gap evolved across recent election cycles,
distinguishing presidential (2008,2012,2016,2020,2024) from midterm (2010,2014,2018,2022).
Uses the 1% subsample for speed.
"""

import sqlite3
import pandas as pd
import numpy as np
import re
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from config import OUTPUT_DIR, DB_PATH

SAMPLE_DB = DB_PATH.parent / "donations_sample_1pct.db"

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

ALL_INDUSTRIES = {
    "Oil/Energy": {
        "include": ["EXXON", "MOBIL", "CHEVRON", "CONOCOPHILLIPS", "CONOCO",
                     "PHILLIPS 66", "MARATHON PETROLEUM", "MARATHON OIL", "VALERO",
                     "HESS CORP", "DEVON ENERGY", "OCCIDENTAL", "SHELL",
                     "BP AMERICA", "BP EXPLORATION", "HALLIBURTON", "SCHLUMBERGER",
                     "BAKER HUGHES", "EOG RESOURCES", "APACHE", "PIONEER NATURAL"],
        "exclude": ["T-MOBILE", "AUTOMOBILE", "MOBILE HOME", "OLDSMOBILE",
                     "BOMBSHELL", "NUTSHELL", "SEASHELL", "SHELL FEDERAL CREDIT",
                     "CREDO MOBILE", "BOOST MOBILE", "MOBILITY", "DIAMONDBACKS",
                     "APACHE INDIAN", "APACHE COUNTY", "APACHE JUNCTION",
                     "IMMOBIL", "SNOWMOBIL", "BOOKMOBILE"],
    },
    "Tech": {
        "include": ["GOOGLE", "ALPHABET", "APPLE INC", "MICROSOFT", "AMAZON",
                     "META PLATFORMS", "FACEBOOK", "NVIDIA", "INTEL CORP",
                     "IBM", "ORACLE", "SALESFORCE", "CISCO", "ADOBE",
                     "QUALCOMM", "BROADCOM"],
        "exclude": ["APPLE FARM", "APPLE VALLEY", "APPLEBEE", "GOLDEN APPLE"],
    },
    "Finance": {
        "include": ["GOLDMAN SACHS", "JP MORGAN", "JPMORGAN", "MORGAN STANLEY",
                     "BANK OF AMERICA", "CITIGROUP", "CITIBANK", "WELLS FARGO",
                     "BLACKROCK", "FIDELITY INVESTMENTS", "CHARLES SCHWAB",
                     "MERRILL LYNCH", "BARCLAYS", "CREDIT SUISSE", "UBS"],
        "exclude": [],
    },
    "Defense": {
        "include": ["LOCKHEED", "RAYTHEON", "NORTHROP GRUMMAN", "BOEING",
                     "GENERAL DYNAMICS", "BAE SYSTEMS", "L3HARRIS", "L3 HARRIS",
                     "HUNTINGTON INGALLS", "LEIDOS", "SAIC"],
        "exclude": [],
    },
    "Pharma": {
        "include": ["PFIZER", "JOHNSON & JOHNSON", "MERCK", "ABBVIE",
                     "ELI LILLY", "BRISTOL-MYERS", "AMGEN", "GILEAD",
                     "REGENERON", "MODERNA", "NOVARTIS", "ROCHE",
                     "ASTRAZENECA", "GLAXOSMITHKLINE", "GSK", "SANOFI"],
        "exclude": [],
    },
    "Trump-Aligned": {
        "include": ["TESLA", "SPACEX", "PALANTIR", "ORACLE",
                     "BLACKSTONE", "CANTOR FITZGERALD",
                     "ANDURIL", "KOCH INDUSTRIES", "KOCH IND",
                     "LAS VEGAS SANDS", "FOUNDERS FUND",
                     "NEWSMAX", "BREITBART", "DAILY WIRE", "RUMBLE"],
        "exclude": [],
    },
    "Musk Cos": {
        "include": ["TESLA", "SPACEX", "SPACE X", "BORING COMPANY",
                     "NEURALINK", "XAI", "X CORP", "STARLINK"],
        "exclude": [],
    },
    "Consulting": {
        "include": ["MCKINSEY", "BOSTON CONSULTING", "BCG",
                     "BAIN & COMPANY", "BAIN AND COMPANY",
                     "DELOITTE", "ACCENTURE", "KPMG",
                     "ERNST & YOUNG", "PRICEWATERHOUSECOOPERS", "PWC"],
        "exclude": [],
    },
    "Media": {
        "include": ["DISNEY", "WARNER", "NBC", "CBS",
                     "FOX NEWS", "FOX CORP", "21ST CENTURY FOX",
                     "COMCAST", "PARAMOUNT", "NETFLIX",
                     "SPOTIFY", "SNAP INC", "TWITTER", "REDDIT"],
        "exclude": ["FOX ROTHSCHILD"],
    },
}

CYCLES = [2008, 2010, 2012, 2014, 2016, 2018, 2020, 2022, 2024]
PRESIDENTIAL = {2008, 2012, 2016, 2020, 2024}


def classify_occupation(occ):
    if not isinstance(occ, str): return "other"
    occ = occ.upper()
    for kw in SCIENTIST_KEYWORDS:
        if kw in occ: return "scientist"
    for kw in EXECUTIVE_KEYWORDS:
        if kw in occ: return "executive"
    return "other"


def classify_party(code):
    if not isinstance(code, str): return "other"
    c = code.strip().upper()
    if c == "REP": return "republican"
    if c == "DEM": return "democrat"
    return "other"


def query_industry(con, name, patterns):
    include_re = re.compile("|".join(re.escape(p) for p in patterns["include"]), re.IGNORECASE)
    exclude_re = re.compile("|".join(re.escape(p) for p in patterns["exclude"]), re.IGNORECASE) if patterns["exclude"] else None
    all_results = []
    CHUNK = 500_000
    for cycle in CYCLES:
        cnt = con.execute("SELECT COUNT(*) FROM contributions WHERE cycle = ?", (cycle,)).fetchone()[0]
        if cnt == 0: continue
        cm = pd.read_sql_query("SELECT cmte_id, cmte_pty_affiliation FROM committees WHERE cycle = ?", con, params=(cycle,))
        offset = 0
        while offset < cnt:
            df = pd.read_sql_query(
                "SELECT cmte_id, employer, occupation, transaction_amt FROM contributions WHERE cycle = ? LIMIT ? OFFSET ?",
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
    if not all_results: return pd.DataFrame()
    return pd.concat(all_results, ignore_index=True).dropna(subset=["transaction_amt"])


def compute_stats(df):
    results = []
    for role in ["All", "Scientists", "Executives"]:
        if role == "All":
            subset = df
        elif role == "Scientists":
            subset = df[df["role"] == "scientist"]
        else:
            subset = df[df["role"] == "executive"]
        for cycle in sorted(df["cycle"].unique()):
            cd = subset[subset["cycle"] == cycle]
            rep = cd.loc[cd["party"] == "republican", "transaction_amt"].sum()
            dem = cd.loc[cd["party"] == "democrat", "transaction_amt"].sum()
            tp = rep + dem
            results.append({"cycle": cycle, "role": role, "frac_rep": rep / tp if tp > 0 else np.nan, "n": len(cd)})
    return pd.DataFrame(results)


def main():
    db = SAMPLE_DB if SAMPLE_DB.exists() else DB_PATH
    print(f"Using: {db} ({db.stat().st_size / 1e6:.0f} MB)", flush=True)
    con = sqlite3.connect(str(db))

    all_gap_data = []
    industry_stats = {}

    for name, patterns in ALL_INDUSTRIES.items():
        print(f"Processing {name} ...", flush=True)
        df = query_industry(con, name, patterns)
        if len(df) == 0: continue
        stats = compute_stats(df)
        industry_stats[name] = stats

        for cycle in CYCLES:
            sci = stats[(stats["role"] == "Scientists") & (stats["cycle"] == cycle)]
            exe = stats[(stats["role"] == "Executives") & (stats["cycle"] == cycle)]
            if len(sci) > 0 and len(exe) > 0 and sci["n"].values[0] >= 3 and exe["n"].values[0] >= 3:
                sf, ef = sci["frac_rep"].values[0], exe["frac_rep"].values[0]
                if not np.isnan(sf) and not np.isnan(ef):
                    all_gap_data.append({
                        "industry": name, "cycle": cycle,
                        "gap": ef - sf, "sci": sf, "exe": ef,
                        "is_presidential": cycle in PRESIDENTIAL,
                    })
    con.close()

    gap_df = pd.DataFrame(all_gap_data)

    # ── Figure 1: Gap evolution per industry ─────────────────────────────
    n = len(industry_stats)
    cols = 3
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(16, 3.5 * rows), sharex=True)
    axes = axes.flatten()

    for idx, (name, stats) in enumerate(industry_stats.items()):
        ax = axes[idx]
        for role, color, marker in [("Executives", "#b2182b", "^"), ("Scientists", "#2166ac", "s"), ("All", "#333333", "o")]:
            rd = stats[(stats["role"] == role) & (stats["n"] >= 3)]
            if len(rd) == 0: continue
            ax.plot(rd["cycle"], rd["frac_rep"], color=color, marker=marker, markersize=5, linewidth=1.5, label=role, alpha=0.85)

        # Mark presidential vs midterm
        for cycle in CYCLES:
            if cycle in PRESIDENTIAL:
                ax.axvline(x=cycle, color="gold", alpha=0.15, linewidth=8)

        ax.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.7, alpha=0.5)
        ax.set_title(name, fontsize=11, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.2)
        if idx == 0: ax.legend(fontsize=7, loc="best")
        if idx >= (rows - 1) * cols: ax.tick_params(axis='x', rotation=45)
        if idx % cols == 0: ax.set_ylabel("% Republican", fontsize=9)

    for idx in range(n, len(axes)): axes[idx].set_visible(False)
    fig.suptitle("Scientist vs Executive Donations: Cycle-by-Cycle Evolution\n(Yellow = Presidential years, White = Midterms | 1% Subsample)",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT_DIR / "cycle_evolution.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / "cycle_evolution.pdf", bbox_inches="tight")
    print("Panel figure saved.", flush=True)

    # ── Figure 2: Gap trend across all industries ────────────────────────
    fig2, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 6))

    # Left: Presidential cycles
    pres = gap_df[gap_df["is_presidential"]]
    mid = gap_df[~gap_df["is_presidential"]]

    for name in industry_stats:
        d = pres[pres["industry"] == name].sort_values("cycle")
        if len(d) >= 2:
            ax1.plot(d["cycle"], d["gap"], marker="o", markersize=5, linewidth=1.5, label=name, alpha=0.8)
    ax1.axhline(y=0, color="gray", linestyle="--", linewidth=0.7)
    ax1.set_title("Presidential Election Cycles", fontsize=12, fontweight="bold")
    ax1.set_ylabel("Executive - Scientist Gap (pp)", fontsize=11)
    ax1.set_xlabel("Election Cycle", fontsize=11)
    ax1.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax1.legend(fontsize=7, loc="upper left", ncol=2)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(axis="y", alpha=0.3)
    ax1.tick_params(axis='x', rotation=45)

    for name in industry_stats:
        d = mid[mid["industry"] == name].sort_values("cycle")
        if len(d) >= 2:
            ax2.plot(d["cycle"], d["gap"], marker="s", markersize=5, linewidth=1.5, label=name, alpha=0.8)
    ax2.axhline(y=0, color="gray", linestyle="--", linewidth=0.7)
    ax2.set_title("Midterm Election Cycles", fontsize=12, fontweight="bold")
    ax2.set_ylabel("Executive - Scientist Gap (pp)", fontsize=11)
    ax2.set_xlabel("Election Cycle", fontsize=11)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax2.legend(fontsize=7, loc="upper left", ncol=2)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.grid(axis="y", alpha=0.3)
    ax2.tick_params(axis='x', rotation=45)

    fig2.suptitle("Polarization Gap Evolution: Presidential vs Midterm Cycles",
                  fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig2.savefig(OUTPUT_DIR / "gap_pres_vs_midterm.png", dpi=300, bbox_inches="tight")
    fig2.savefig(OUTPUT_DIR / "gap_pres_vs_midterm.pdf", bbox_inches="tight")
    print("Presidential vs midterm figure saved.", flush=True)

    # ── Print summary table ──────────────────────────────────────────────
    print("\n" + "="*90, flush=True)
    print("CYCLE-BY-CYCLE GAP (Executive % Rep - Scientist % Rep)", flush=True)
    print("P = Presidential, M = Midterm", flush=True)
    print("="*90, flush=True)

    header = f"{'Industry':<16}"
    for c in CYCLES:
        tag = "P" if c in PRESIDENTIAL else "M"
        header += f" {c}{tag:>1}  "
    print(header, flush=True)
    print("-" * 90, flush=True)

    for name in industry_stats:
        row = f"{name:<16}"
        for c in CYCLES:
            match = gap_df[(gap_df["industry"] == name) & (gap_df["cycle"] == c)]
            if len(match) > 0:
                row += f" {match['gap'].values[0]:>+5.0%}  "
            else:
                row += "    --  "
        print(row, flush=True)


if __name__ == "__main__":
    main()
