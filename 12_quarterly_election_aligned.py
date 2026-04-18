"""Unified quarterly analysis aligned to election cycles.

Bins donations by calendar quarter. Election cycle cutoffs are election day + 7 days.
All 12 industries processed in single pass. Generates all figures and stats.
Print-friendly figure style (no color backgrounds, clean lines, serif-ready).
"""

import sqlite3
import pandas as pd
import numpy as np
import re
from datetime import datetime, timedelta
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import matplotlib.dates as mdates
from pathlib import Path
from config import OUTPUT_DIR, DB_PATH

REPORT_DIR = OUTPUT_DIR.parent / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# ── Election dates and cycle boundaries ──────────────────────────────────
# Election day + 7 days = cycle boundary
ELECTIONS = {
    2004: "2004-11-02", 2006: "2006-11-07", 2008: "2008-11-04",
    2010: "2010-11-02", 2012: "2012-11-06", 2014: "2014-11-04",
    2016: "2016-11-08", 2018: "2018-11-06", 2020: "2020-11-03",
    2022: "2022-11-08", 2024: "2024-11-05",
}
# Cycle boundaries: election day + 7 days
CYCLE_BOUNDARIES = {}
for yr, dt_str in ELECTIONS.items():
    dt = datetime.strptime(dt_str, "%Y-%m-%d") + timedelta(days=7)
    CYCLE_BOUNDARIES[yr] = dt  # donations up to this date belong to this cycle

def get_election_cycle(dt):
    """Assign a donation date to its election cycle."""
    for yr in sorted(CYCLE_BOUNDARIES.keys()):
        if dt <= CYCLE_BOUNDARIES[yr]:
            return yr
    return 2026  # current cycle

def get_quarter_label(dt):
    """Return quarter as 'YYYY-Q#'."""
    q = (dt.month - 1) // 3 + 1
    return f"{dt.year}-Q{q}"

def parse_fec_date(dt_str):
    """Parse MMDDYYYY to datetime."""
    if not isinstance(dt_str, str) or len(dt_str) != 8:
        return None
    try:
        return datetime(int(dt_str[4:8]), int(dt_str[0:2]), int(dt_str[2:4]))
    except:
        return None

# ── Industry definitions ─────────────────────────────────────────────────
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
    "AI Companies": {
        "include": ["OPENAI", "ANTHROPIC", "DEEPMIND", "PALANTIR",
                     "SCALE AI", "DATABRICKS", "C3 AI", "C3.AI",
                     "HUGGING FACE", "STABILITY AI", "INFLECTION AI"],
        "exclude": [],
    },
    "Automotive": {
        "include": ["GENERAL MOTORS", "FORD MOTOR", "STELLANTIS",
                     "CHRYSLER", "TOYOTA", "HONDA", "BMW",
                     "MERCEDES", "VOLKSWAGEN", "RIVIAN", "LUCID MOTORS"],
        "exclude": ["FORD FOUNDATION", "FORD SCHOOL", "FORD HOSPITAL"],
    },
    "Mining": {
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
    "Media": {
        "include": ["DISNEY", "WARNER", "NBC", "CBS",
                     "FOX NEWS", "FOX CORP", "21ST CENTURY FOX",
                     "COMCAST", "PARAMOUNT", "NETFLIX",
                     "SPOTIFY", "SNAP INC", "TWITTER", "REDDIT"],
        "exclude": ["FOX ROTHSCHILD"],
    },
}

INDUSTRY_RES = {}
for name, pats in INDUSTRIES.items():
    inc = re.compile("|".join(re.escape(p) for p in pats["include"]), re.IGNORECASE)
    exc = re.compile("|".join(re.escape(p) for p in pats["exclude"]), re.IGNORECASE) if pats["exclude"] else None
    INDUSTRY_RES[name] = (inc, exc)

CYCLES = list(range(2004, 2028, 2))
CORE_INDUSTRIES = ["Oil/Energy", "Tech", "Finance", "Defense", "Pharma", "Automotive"]

# 2016 election + 7 days
TRUMP_CUTOFF = CYCLE_BOUNDARIES[2016]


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


# ── Print-friendly matplotlib style ──────────────────────────────────────
plt.rcParams.update({
    "font.family": "serif",
    "font.size": 10,
    "axes.linewidth": 0.8,
    "axes.edgecolor": "#333333",
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "lines.linewidth": 1.4,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "grid.linewidth": 0.4,
    "grid.alpha": 0.3,
})


def main():
    print(f"Using FULL DB: {DB_PATH} ({DB_PATH.stat().st_size/1e9:.1f} GB)", flush=True)
    print(f"Election cycle cutoffs (election day + 7):", flush=True)
    for yr, dt in sorted(CYCLE_BOUNDARIES.items()):
        print(f"  {yr}: {dt.strftime('%Y-%m-%d')}", flush=True)

    con = sqlite3.connect(str(DB_PATH))
    con.execute("PRAGMA cache_size=-500000;")

    all_dfs = []
    CHUNK = 2_000_000

    for cycle in CYCLES:
        cnt = con.execute("SELECT COUNT(*) FROM contributions WHERE cycle = ?", (cycle,)).fetchone()[0]
        if cnt == 0: continue
        cm = pd.read_sql_query("SELECT cmte_id, cmte_pty_affiliation FROM committees WHERE cycle = ?", con, params=(cycle,))

        offset = 0
        cycle_matches = 0
        while offset < cnt:
            df = pd.read_sql_query(
                "SELECT cmte_id, employer, occupation, transaction_dt, transaction_amt "
                "FROM contributions WHERE cycle = ? LIMIT ? OFFSET ?",
                con, params=(cycle, CHUNK, offset))
            offset += len(df)

            # Parse dates
            dt_str = df["transaction_dt"].fillna("")
            # Vectorized date parsing: extract components
            mm = dt_str.str[:2]
            dd = dt_str.str[2:4]
            yyyy = dt_str.str[4:8]
            valid = (dt_str.str.len() == 8) & (yyyy.str.isnumeric()) & (mm.str.isnumeric()) & (dd.str.isnumeric())
            df = df[valid].copy()
            if len(df) == 0: continue

            yyyy_v = yyyy[valid].astype(int)
            mm_v = mm[valid].astype(int)
            dd_v = dd[valid].astype(int)

            # Quarter label
            q = ((mm_v - 1) // 3 + 1)
            df["quarter"] = yyyy_v.astype(str) + "-Q" + q.astype(str)
            # For election cycle assignment, build datetime-like comparison
            # Use numeric YYYYMMDD for fast comparison
            df["date_num"] = yyyy_v * 10000 + mm_v * 100 + dd_v

            # Election cycle assignment using numeric dates
            cycle_nums = {yr: int(dt.strftime("%Y%m%d")) for yr, dt in CYCLE_BOUNDARIES.items()}
            df["election_cycle"] = 2026  # default
            for yr in sorted(cycle_nums.keys(), reverse=True):
                df.loc[df["date_num"] <= cycle_nums[yr], "election_cycle"] = yr

            # Amount
            df["transaction_amt"] = pd.to_numeric(df["transaction_amt"], errors="coerce")
            df = df.dropna(subset=["transaction_amt"])

            # Role + party
            df["role"] = df["occupation"].apply(classify_occupation)
            df = df.merge(cm, on="cmte_id", how="left")
            df["party"] = df["cmte_pty_affiliation"].apply(classify_party)

            # Post-2016 flag using election cycle boundary
            df["post_trump"] = (df["date_num"] > cycle_nums[2016]).astype(int)

            # Match industries
            emp = df["employer"].fillna("")
            for ind_name, (inc_re, exc_re) in INDUSTRY_RES.items():
                mask = emp.str.contains(inc_re, na=False)
                if exc_re:
                    mask = mask & ~emp.str.contains(exc_re, na=False)
                matched = df[mask]
                if len(matched) > 0:
                    result = matched[["quarter", "election_cycle", "role", "party",
                                     "transaction_amt", "post_trump"]].copy()
                    result.rename(columns={"transaction_amt": "amount"}, inplace=True)
                    result["industry"] = ind_name
                    all_dfs.append(result)
                    cycle_matches += len(matched)

            if offset % 10_000_000 == 0:
                print(f"  FEC cycle {cycle}: {offset:,}/{cnt:,} rows", flush=True)

        print(f"  FEC cycle {cycle}: {cnt:,} rows -> {cycle_matches:,} industry matches", flush=True)

    con.close()

    rdf = pd.concat(all_dfs, ignore_index=True)
    print(f"\nTotal classified rows: {len(rdf):,}", flush=True)
    rdf.to_parquet(OUTPUT_DIR / "quarterly_election_aligned.parquet", index=False)
    print(f"Saved parquet ({(OUTPUT_DIR / 'quarterly_election_aligned.parquet').stat().st_size/1e6:.1f} MB)", flush=True)

    # ── Compute quarterly stats ──────────────────────────────────────────
    stats = []
    for ind in INDUSTRIES:
        idf = rdf[rdf["industry"] == ind]
        for q in sorted(idf["quarter"].unique()):
            for role_name, role_filter in [("All", None), ("Scientists", "scientist"), ("Executives", "executive")]:
                subset = idf[idf["quarter"] == q]
                if role_filter:
                    subset = subset[subset["role"] == role_filter]
                n = len(subset)
                rep = subset.loc[subset["party"] == "republican", "amount"].sum()
                dem = subset.loc[subset["party"] == "democrat", "amount"].sum()
                tp = rep + dem
                frac = rep / tp if tp > 0 else np.nan
                # Election cycle for this quarter
                ec = subset["election_cycle"].mode()
                ec_val = int(ec.iloc[0]) if len(ec) > 0 else 0
                post = int(subset["post_trump"].mode().iloc[0]) if len(subset) > 0 else 0
                stats.append({
                    "industry": ind, "quarter": q, "role": role_name,
                    "election_cycle": ec_val, "post_trump": post,
                    "frac_rep": frac, "n": n, "rep_amt": rep, "dem_amt": dem,
                })

    sdf = pd.DataFrame(stats)
    sdf.to_csv(OUTPUT_DIR / "quarterly_stats.csv", index=False)
    print(f"Quarterly stats: {len(sdf)} rows", flush=True)

    # ── Also compute per-election-cycle stats ────────────────────────────
    cycle_stats = []
    for ind in INDUSTRIES:
        idf = rdf[rdf["industry"] == ind]
        for ec in sorted(idf["election_cycle"].unique()):
            for role_name, role_filter in [("All", None), ("Scientists", "scientist"), ("Executives", "executive")]:
                subset = idf[idf["election_cycle"] == ec]
                if role_filter:
                    subset = subset[subset["role"] == role_filter]
                n = len(subset)
                rep = subset.loc[subset["party"] == "republican", "amount"].sum()
                dem = subset.loc[subset["party"] == "democrat", "amount"].sum()
                tp = rep + dem
                frac = rep / tp if tp > 0 else np.nan
                post = 1 if ec > 2016 else 0
                cycle_stats.append({
                    "industry": ind, "election_cycle": ec, "role": role_name,
                    "post_trump": post, "frac_rep": frac, "n": n,
                    "rep_amt": rep, "dem_amt": dem,
                })
    csdf = pd.DataFrame(cycle_stats)
    csdf.to_csv(OUTPUT_DIR / "election_cycle_stats.csv", index=False)
    print(f"Election cycle stats: {len(csdf)} rows", flush=True)

    # ── FIGURES ──────────────────────────────────────────────────────────
    # Parse quarter strings to dates for plotting
    def q_to_date(q_str):
        parts = q_str.split("-Q")
        yr = int(parts[0])
        q = int(parts[1])
        month = (q - 1) * 3 + 2  # middle of quarter
        return datetime(yr, month, 15)

    # Election day markers
    election_dates = [datetime.strptime(d, "%Y-%m-%d") for d in ELECTIONS.values()]

    colors_role = {"Scientists": "#2166ac", "Executives": "#b2182b", "All": "#555555"}
    MIN_N = 30

    # ── Figure 1: 12-panel quarterly, all industries ─────────────────────
    n_ind = len(INDUSTRIES)
    cols = 3
    rows = (n_ind + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(17, 3.5 * rows), sharex=True, sharey=True)
    axes = axes.flatten()

    for idx, ind in enumerate(INDUSTRIES):
        ax = axes[idx]
        for role in ["Executives", "Scientists"]:
            rd = sdf[(sdf["industry"] == ind) & (sdf["role"] == role) & (sdf["n"] >= MIN_N)]
            if len(rd) == 0: continue
            rd = rd.copy()
            rd["date"] = rd["quarter"].apply(q_to_date)
            rd = rd.sort_values("date")
            ax.plot(rd["date"], rd["frac_rep"], color=colors_role[role], linewidth=1.2,
                    label=role, alpha=0.85)

        # Election day markers
        for edt in election_dates:
            ax.axvline(x=edt, color="#999999", linestyle="-", linewidth=0.4, alpha=0.5)
        # 2016 election bold
        ax.axvline(x=datetime(2016, 11, 8), color="red", linestyle=":", linewidth=1, alpha=0.6)
        ax.axhline(y=0.5, color="#999999", linestyle="--", linewidth=0.5, alpha=0.4)
        ax.set_title(ind, fontsize=11, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        if idx == 0: ax.legend(fontsize=7, framealpha=0.8)
        if idx >= (rows-1)*cols:
            ax.xaxis.set_major_locator(mdates.YearLocator(4))
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
            ax.tick_params(axis="x", rotation=45)
        if idx % cols == 0: ax.set_ylabel("% Republican", fontsize=9)

    for idx in range(n_ind, len(axes)): axes[idx].set_visible(False)
    fig.suptitle("Scientist vs Executive Donations by Quarter\n(Vertical lines = elections, red dotted = Nov 2016)",
                 fontsize=13, fontweight="bold", y=1.01)
    plt.tight_layout()
    fig.savefig(OUTPUT_DIR / "fig1_quarterly_all_industries.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / "fig1_quarterly_all_industries.pdf", bbox_inches="tight")
    print("Figure 1 saved.", flush=True)

    # ── Figure 2: Per-election-cycle bar chart (core industries) ─────────
    fig2, axes2 = plt.subplots(2, 3, figsize=(17, 9), sharey=True)
    axes2 = axes2.flatten()

    for idx, ind in enumerate(CORE_INDUSTRIES):
        ax = axes2[idx]
        for role, color, offset in [("Executives", "#b2182b", -0.15), ("Scientists", "#2166ac", 0.15)]:
            rd = csdf[(csdf["industry"] == ind) & (csdf["role"] == role) & (csdf["n"] >= MIN_N)]
            rd = rd.sort_values("election_cycle")
            if len(rd) == 0: continue
            ax.bar(rd["election_cycle"] + offset, rd["frac_rep"], width=0.28,
                   color=color, alpha=0.8, label=role, edgecolor="white", linewidth=0.3)

        ax.axhline(y=0.5, color="#999999", linestyle="--", linewidth=0.5)
        ax.axvline(x=2016.5, color="red", linestyle=":", linewidth=1, alpha=0.5)
        ax.set_title(ind, fontsize=12, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        if idx == 0: ax.legend(fontsize=8)
        ax.set_xlabel("Election Cycle", fontsize=9)
        ax.tick_params(axis="x", rotation=45)
        if idx % 3 == 0: ax.set_ylabel("% Republican", fontsize=10)

    fig2.suptitle("Per-Election-Cycle: Scientists vs Executives\n(Cutoff = election day + 7 days)",
                  fontsize=13, fontweight="bold", y=1.01)
    plt.tight_layout()
    fig2.savefig(OUTPUT_DIR / "fig2_election_cycle_bars.png", dpi=300, bbox_inches="tight")
    fig2.savefig(OUTPUT_DIR / "fig2_election_cycle_bars.pdf", bbox_inches="tight")
    print("Figure 2 saved.", flush=True)

    # ── Figure 3: Scientist overlay (all industries, quarterly) ──────────
    fig3, ax3 = plt.subplots(figsize=(14, 6))
    for ind in INDUSTRIES:
        rd = sdf[(sdf["industry"] == ind) & (sdf["role"] == "Scientists") & (sdf["n"] >= MIN_N)]
        if len(rd) < 4: continue
        rd = rd.copy()
        rd["date"] = rd["quarter"].apply(q_to_date)
        rd = rd.sort_values("date")
        ax3.plot(rd["date"], rd["frac_rep"], linewidth=1.1, label=ind, alpha=0.75)
    for edt in election_dates:
        ax3.axvline(x=edt, color="#cccccc", linewidth=0.3)
    ax3.axvline(x=datetime(2016, 11, 8), color="red", linestyle=":", linewidth=1, alpha=0.5)
    ax3.axhline(y=0.5, color="#999999", linestyle="--", linewidth=0.5)
    ax3.set_ylabel("Scientists: % Republican", fontsize=11)
    ax3.set_title("Scientists' Republican Share Across Industries (Quarterly)", fontsize=12, fontweight="bold")
    ax3.set_ylim(0, 1)
    ax3.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax3.legend(fontsize=7, ncol=3, framealpha=0.8)
    ax3.spines["top"].set_visible(False)
    ax3.spines["right"].set_visible(False)
    plt.tight_layout()
    fig3.savefig(OUTPUT_DIR / "fig3_scientists_quarterly_overlay.png", dpi=300, bbox_inches="tight")
    fig3.savefig(OUTPUT_DIR / "fig3_scientists_quarterly_overlay.pdf", bbox_inches="tight")
    print("Figure 3 saved.", flush=True)

    # ── Figure 4: Gap heatmap by election cycle ──────────────────────────
    gap_data = []
    for ind in INDUSTRIES:
        for ec in sorted(csdf["election_cycle"].unique()):
            sci = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "Scientists")]
            exe = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "Executives")]
            if len(sci) > 0 and len(exe) > 0 and sci["n"].values[0] >= MIN_N and exe["n"].values[0] >= MIN_N:
                sf, ef = sci["frac_rep"].values[0], exe["frac_rep"].values[0]
                if not np.isnan(sf) and not np.isnan(ef):
                    gap_data.append({"industry": ind, "election_cycle": ec, "gap": ef - sf})
    gapdf = pd.DataFrame(gap_data)

    if len(gapdf) > 0:
        pivot = gapdf.pivot(index="industry", columns="election_cycle", values="gap")
        fig4, ax4 = plt.subplots(figsize=(16, 5.5))
        im = ax4.imshow(pivot.values, cmap="RdBu_r", aspect="auto", vmin=-0.5, vmax=0.5)
        ax4.set_xticks(range(len(pivot.columns)))
        ax4.set_xticklabels([str(c) for c in pivot.columns], fontsize=9)
        ax4.set_yticks(range(len(pivot.index)))
        ax4.set_yticklabels(pivot.index, fontsize=9)
        ax4.set_title("Executive - Scientist Gap by Election Cycle\n(Red = Executives more Republican)", fontsize=12, fontweight="bold")
        for i in range(len(pivot.index)):
            for j in range(len(pivot.columns)):
                val = pivot.values[i, j]
                if not np.isnan(val):
                    ax4.text(j, i, f"{val:+.0%}", ha="center", va="center", fontsize=7,
                             color="white" if abs(val) > 0.25 else "black")
        # Mark post-2016
        post_start = list(pivot.columns).index(2018) if 2018 in pivot.columns else None
        if post_start:
            ax4.axvline(x=post_start - 0.5, color="red", linewidth=1.5, linestyle=":")
        plt.colorbar(im, ax=ax4, label="Gap (pp)", shrink=0.8)
        plt.tight_layout()
        fig4.savefig(OUTPUT_DIR / "fig4_gap_heatmap_election_cycle.png", dpi=300, bbox_inches="tight")
        fig4.savefig(OUTPUT_DIR / "fig4_gap_heatmap_election_cycle.pdf", bbox_inches="tight")
        print("Figure 4 saved.", flush=True)

    # ── Figure 5: Gap overlay by election cycle ──────────────────────────
    fig5, ax5 = plt.subplots(figsize=(12, 6))
    for ind in INDUSTRIES:
        rd = gapdf[gapdf["industry"] == ind].sort_values("election_cycle")
        if len(rd) >= 3:
            ax5.plot(rd["election_cycle"], rd["gap"], marker="o", markersize=4,
                     linewidth=1.3, label=ind, alpha=0.75)
    ax5.axhline(y=0, color="#999999", linestyle="--", linewidth=0.5)
    ax5.axvline(x=2016.5, color="red", linestyle=":", linewidth=1, alpha=0.5)
    ax5.set_ylabel("Executive - Scientist Gap (pp)", fontsize=11)
    ax5.set_xlabel("Election Cycle", fontsize=11)
    ax5.set_title("Polarization Gap by Election Cycle (All Industries)", fontsize=12, fontweight="bold")
    ax5.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax5.legend(fontsize=7, ncol=3, framealpha=0.8)
    ax5.spines["top"].set_visible(False)
    ax5.spines["right"].set_visible(False)
    plt.tight_layout()
    fig5.savefig(OUTPUT_DIR / "fig5_gap_overlay_election_cycle.png", dpi=300, bbox_inches="tight")
    fig5.savefig(OUTPUT_DIR / "fig5_gap_overlay_election_cycle.pdf", bbox_inches="tight")
    print("Figure 5 saved.", flush=True)

    # ── Figure 6: Pre vs Post Trump comparison ───────────────────────────
    fig6, ax6 = plt.subplots(figsize=(14, 7))
    pre_gaps = gapdf[gapdf["election_cycle"] <= 2016].groupby("industry")["gap"].mean()
    post_gaps = gapdf[gapdf["election_cycle"] >= 2018].groupby("industry")["gap"].mean()
    common = pre_gaps.index.intersection(post_gaps.index)
    x = np.arange(len(common))
    w = 0.35
    ax6.bar(x - w/2, [pre_gaps[i] for i in common], w, label="Pre-Trump (2004-2016)", color="#4393c3", alpha=0.85, edgecolor="white")
    ax6.bar(x + w/2, [post_gaps[i] for i in common], w, label="Trump Era (2018-2024)", color="#d6604d", alpha=0.85, edgecolor="white")
    ax6.set_xticks(x)
    ax6.set_xticklabels(common, rotation=45, ha="right", fontsize=9)
    ax6.set_ylabel("Avg Executive - Scientist Gap (pp)", fontsize=11)
    ax6.set_title("Pre-Trump vs Trump Era: Polarization Gap by Industry", fontsize=12, fontweight="bold")
    ax6.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax6.axhline(y=0, color="#999999", linestyle="--", linewidth=0.5)
    ax6.legend(fontsize=9)
    ax6.spines["top"].set_visible(False)
    ax6.spines["right"].set_visible(False)
    plt.tight_layout()
    fig6.savefig(OUTPUT_DIR / "fig6_pre_post_trump_bars.png", dpi=300, bbox_inches="tight")
    fig6.savefig(OUTPUT_DIR / "fig6_pre_post_trump_bars.pdf", bbox_inches="tight")
    print("Figure 6 saved.", flush=True)

    # ── Summary print ────────────────────────────────────────────────────
    print("\n" + "="*80, flush=True)
    print("ELECTION-CYCLE-ALIGNED SUMMARY", flush=True)
    print(f"Cutoff: election day + 7 days", flush=True)
    print("="*80, flush=True)
    print(f"{'Industry':<16} {'Pre-Trump Gap':>14} {'Trump Era Gap':>14} {'Change':>10}", flush=True)
    print("-"*58, flush=True)
    for ind in common:
        pre = pre_gaps[ind]
        post = post_gaps[ind]
        change = post - pre
        print(f"{ind:<16} {pre:>+13.1%} {post:>+13.1%} {change:>+9.1%}", flush=True)

    # ── Save detailed report ─────────────────────────────────────────────
    report = "# Quarterly Election-Aligned Analysis\n\n"
    report += "## Methodology\n\n"
    report += "- **Source**: FEC individual contributions, full DB (~210M rows)\n"
    report += "- **Time bins**: Calendar quarters (Q1-Q4)\n"
    report += "- **Election cycle boundaries**: Election day + 7 days\n\n"
    report += "| Election | Date | Cycle Cutoff |\n"
    report += "|----------|------|--------------|\n"
    for yr in sorted(ELECTIONS.keys()):
        report += f"| {yr} | {ELECTIONS[yr]} | {CYCLE_BOUNDARIES[yr].strftime('%Y-%m-%d')} |\n"
    report += f"\n- **Post-Trump cutoff**: {TRUMP_CUTOFF.strftime('%Y-%m-%d')} (2016 election + 7 days)\n"
    report += f"- **Industries**: {len(INDUSTRIES)}\n"
    report += f"- **Total classified donation records**: {len(rdf):,}\n\n"

    report += "## Per-Election-Cycle Data\n\n"
    for ind in INDUSTRIES:
        report += f"### {ind}\n\n"
        report += "| Cycle | Sci %Rep | Exe %Rep | Gap | N Sci | N Exe |\n"
        report += "|-------|:-:|:-:|:-:|:-:|:-:|\n"
        for ec in sorted(csdf["election_cycle"].unique()):
            sci = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "Scientists")]
            exe = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "Executives")]
            sv = f"{sci['frac_rep'].values[0]:.1%}" if len(sci) > 0 and sci['n'].values[0] >= 10 and not np.isnan(sci['frac_rep'].values[0]) else "--"
            ev = f"{exe['frac_rep'].values[0]:.1%}" if len(exe) > 0 and exe['n'].values[0] >= 10 and not np.isnan(exe['frac_rep'].values[0]) else "--"
            sn = f"{int(sci['n'].values[0]):,}" if len(sci) > 0 else "--"
            en = f"{int(exe['n'].values[0]):,}" if len(exe) > 0 else "--"
            if sv != "--" and ev != "--":
                gap = exe['frac_rep'].values[0] - sci['frac_rep'].values[0]
                gv = f"{gap:+.1%}"
            else:
                gv = "--"
            report += f"| {ec} | {sv} | {ev} | {gv} | {sn} | {en} |\n"
        report += "\n"

    report += "## Pre-Trump vs Trump Era\n\n"
    report += "| Industry | Pre-Trump Gap | Trump Era Gap | Change |\n"
    report += "|----------|:-:|:-:|:-:|\n"
    for ind in common:
        report += f"| {ind} | {pre_gaps[ind]:+.1%} | {post_gaps[ind]:+.1%} | {post_gaps[ind]-pre_gaps[ind]:+.1%} |\n"

    report += "\n## Figures\n\n"
    report += "1. `fig1_quarterly_all_industries` - 12-panel quarterly time series\n"
    report += "2. `fig2_election_cycle_bars` - Per-cycle grouped bar chart (core 6)\n"
    report += "3. `fig3_scientists_quarterly_overlay` - All industries' scientists overlaid\n"
    report += "4. `fig4_gap_heatmap_election_cycle` - Gap heatmap by cycle and industry\n"
    report += "5. `fig5_gap_overlay_election_cycle` - Gap trend lines overlaid\n"
    report += "6. `fig6_pre_post_trump_bars` - Pre vs post comparison bar chart\n"

    report += "\n## Data Files\n\n"
    report += "- `quarterly_election_aligned.parquet` - Raw classified data\n"
    report += "- `quarterly_stats.csv` - Quarterly aggregated statistics\n"
    report += "- `election_cycle_stats.csv` - Per-election-cycle statistics\n"

    with open(REPORT_DIR / "04_quarterly_election_aligned.md", "w") as f:
        f.write(report)
    print("\nReport saved.", flush=True)


if __name__ == "__main__":
    main()
