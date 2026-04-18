"""Single-pass yearly analysis: all industries at once, binned by calendar year.

Instead of scanning the DB once per industry, scans once per cycle and classifies
each row into all matching industries simultaneously. Extracts year from transaction_dt.
"""

import sqlite3
import pandas as pd
import numpy as np
import re
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from pathlib import Path
from config import OUTPUT_DIR, DB_PATH

REPORT_DIR = OUTPUT_DIR.parent / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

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

# Pre-compile regexes
INDUSTRY_RES = {}
for name, pats in INDUSTRIES.items():
    inc = re.compile("|".join(re.escape(p) for p in pats["include"]), re.IGNORECASE)
    exc = re.compile("|".join(re.escape(p) for p in pats["exclude"]), re.IGNORECASE) if pats["exclude"] else None
    INDUSTRY_RES[name] = (inc, exc)

CYCLES = list(range(2004, 2028, 2))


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


def extract_year(dt):
    if isinstance(dt, str) and len(dt) == 8:
        return dt[4:8]
    return None


def classify_industries(employer):
    """Return list of industry names this employer matches."""
    if not isinstance(employer, str):
        return []
    matches = []
    for name, (inc_re, exc_re) in INDUSTRY_RES.items():
        if inc_re.search(employer):
            if exc_re is None or not exc_re.search(employer):
                matches.append(name)
    return matches


def main():
    print(f"Using FULL DB: {DB_PATH} ({DB_PATH.stat().st_size/1e9:.1f} GB)", flush=True)
    print(f"Industries: {len(INDUSTRIES)}", flush=True)
    print(f"SINGLE-PASS approach: scan once, classify all industries simultaneously", flush=True)

    con = sqlite3.connect(str(DB_PATH))
    con.execute("PRAGMA cache_size=-500000;")

    # Collect all results via vectorized operations
    all_dfs = []
    CHUNK = 2_000_000

    for cycle in CYCLES:
        cnt = con.execute("SELECT COUNT(*) FROM contributions WHERE cycle = ?", (cycle,)).fetchone()[0]
        if cnt == 0:
            continue
        cm = pd.read_sql_query("SELECT cmte_id, cmte_pty_affiliation FROM committees WHERE cycle = ?", con, params=(cycle,))

        offset = 0
        cycle_matches = 0
        while offset < cnt:
            df = pd.read_sql_query(
                "SELECT cmte_id, employer, occupation, transaction_dt, transaction_amt "
                "FROM contributions WHERE cycle = ? LIMIT ? OFFSET ?",
                con, params=(cycle, CHUNK, offset))
            offset += len(df)

            # Extract year vectorized
            dt = df["transaction_dt"].fillna("")
            df["year"] = dt.str[4:8]
            df = df[df["year"].str.len() == 4]
            df["year"] = pd.to_numeric(df["year"], errors="coerce")
            df = df[(df["year"] >= 2003) & (df["year"] <= 2026)]
            df["year"] = df["year"].astype(int)

            # Amount
            df["transaction_amt"] = pd.to_numeric(df["transaction_amt"], errors="coerce")
            df = df.dropna(subset=["transaction_amt"])

            # Classify role and party vectorized
            df["role"] = df["occupation"].apply(classify_occupation)
            df = df.merge(cm, on="cmte_id", how="left")
            df["party"] = df["cmte_pty_affiliation"].apply(classify_party)

            # Match each industry vectorized
            emp = df["employer"].fillna("")
            for ind_name, (inc_re, exc_re) in INDUSTRY_RES.items():
                mask = emp.str.contains(inc_re, na=False)
                if exc_re:
                    mask = mask & ~emp.str.contains(exc_re, na=False)
                matched = df[mask]
                if len(matched) > 0:
                    result = matched[["year", "role", "party", "transaction_amt"]].copy()
                    result.rename(columns={"transaction_amt": "amount"}, inplace=True)
                    result["industry"] = ind_name
                    all_dfs.append(result)
                    cycle_matches += len(matched)

            if offset % 10_000_000 == 0:
                print(f"  Cycle {cycle}: {offset:,}/{cnt:,} rows processed", flush=True)

        print(f"  Cycle {cycle}: {cnt:,} rows -> {cycle_matches:,} industry matches", flush=True)

    con.close()

    rdf = pd.concat(all_dfs, ignore_index=True)
    print(f"\nTotal classified rows: {len(rdf):,}", flush=True)
    rdf.to_parquet(OUTPUT_DIR / "yearly_all_industries.parquet", index=False)
    print(f"Saved raw data to yearly_all_industries.parquet ({(OUTPUT_DIR / 'yearly_all_industries.parquet').stat().st_size/1e6:.1f} MB)", flush=True)

    # ── Compute yearly stats ─────────────────────────────────────────────
    stats = []
    for ind in INDUSTRIES:
        idf = rdf[rdf["industry"] == ind]
        for year in sorted(idf["year"].unique()):
            for role_name, role_filter in [("All", None), ("Scientists", "scientist"), ("Executives", "executive")]:
                subset = idf[idf["year"] == year]
                if role_filter:
                    subset = subset[subset["role"] == role_filter]
                n = len(subset)
                rep = subset.loc[subset["party"] == "republican", "amount"].sum()
                dem = subset.loc[subset["party"] == "democrat", "amount"].sum()
                tp = rep + dem
                frac = rep / tp if tp > 0 else np.nan
                stats.append({"industry": ind, "year": year, "role": role_name,
                              "frac_rep": frac, "n": n, "rep_amt": rep, "dem_amt": dem})

    sdf = pd.DataFrame(stats)
    sdf.to_csv(OUTPUT_DIR / "yearly_all_industries_stats.csv", index=False)
    print(f"Stats saved.", flush=True)

    # ── FIGURES ──────────────────────────────────────────────────────────

    # Figure 1: Main panel - all industries, yearly, scientists vs executives
    n_ind = len(INDUSTRIES)
    cols = 3
    rows = (n_ind + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(18, 3.8 * rows), sharex=True, sharey=True)
    axes = axes.flatten()
    colors = {"All": "#333333", "Scientists": "#2166ac", "Executives": "#b2182b"}

    for idx, ind in enumerate(INDUSTRIES):
        ax = axes[idx]
        for role in ["Executives", "Scientists", "All"]:
            rd = sdf[(sdf["industry"] == ind) & (sdf["role"] == role) & (sdf["n"] >= 10)]
            if len(rd) == 0: continue
            rd = rd.sort_values("year")
            ax.plot(rd["year"], rd["frac_rep"], color=colors[role], linewidth=1.5, label=role, alpha=0.85, marker=".", markersize=3)
        ax.axvline(x=2016, color="red", linestyle=":", linewidth=1, alpha=0.5)
        ax.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.6, alpha=0.4)
        ax.set_title(ind, fontsize=11, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.15)
        if idx == 0: ax.legend(fontsize=7)
        if idx >= (rows-1)*cols: ax.tick_params(axis="x", rotation=45)
        if idx % cols == 0: ax.set_ylabel("% Republican", fontsize=9)
    for idx in range(n_ind, len(axes)): axes[idx].set_visible(False)
    fig.suptitle("Scientist vs Executive Donations by Year (All Industries, Full DB 2004-2025)\nRed dotted = 2016",
                 fontsize=14, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT_DIR / "yearly_all_industries.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / "yearly_all_industries.pdf", bbox_inches="tight")
    print("Figure 1 (panel) saved.", flush=True)

    # Figure 2: Gap heatmap by year
    gap_data = []
    for ind in INDUSTRIES:
        for year in sorted(sdf["year"].unique()):
            sci = sdf[(sdf["industry"] == ind) & (sdf["year"] == year) & (sdf["role"] == "Scientists")]
            exe = sdf[(sdf["industry"] == ind) & (sdf["year"] == year) & (sdf["role"] == "Executives")]
            if len(sci) > 0 and len(exe) > 0 and sci["n"].values[0] >= 10 and exe["n"].values[0] >= 10:
                sf, ef = sci["frac_rep"].values[0], exe["frac_rep"].values[0]
                if not np.isnan(sf) and not np.isnan(ef):
                    gap_data.append({"industry": ind, "year": year, "gap": ef - sf})
    gdf = pd.DataFrame(gap_data)
    if len(gdf) > 0:
        pivot = gdf.pivot(index="industry", columns="year", values="gap")
        fig2, ax2 = plt.subplots(figsize=(20, 6))
        im = ax2.imshow(pivot.values, cmap="RdBu_r", aspect="auto", vmin=-0.5, vmax=0.5)
        ax2.set_xticks(range(len(pivot.columns)))
        ax2.set_xticklabels(pivot.columns, rotation=45, fontsize=8)
        ax2.set_yticks(range(len(pivot.index)))
        ax2.set_yticklabels(pivot.index, fontsize=9)
        ax2.set_title("Executive - Scientist Gap by Year and Industry\n(Red = Executives more Republican)", fontsize=13, fontweight="bold")
        for i in range(len(pivot.index)):
            for j in range(len(pivot.columns)):
                val = pivot.values[i, j]
                if not np.isnan(val):
                    ax2.text(j, i, f"{val:+.0%}", ha="center", va="center", fontsize=6,
                             color="white" if abs(val) > 0.25 else "black")
        plt.colorbar(im, ax=ax2, label="Gap", shrink=0.8)
        plt.tight_layout()
        fig2.savefig(OUTPUT_DIR / "yearly_gap_heatmap.png", dpi=300, bbox_inches="tight")
        fig2.savefig(OUTPUT_DIR / "yearly_gap_heatmap.pdf", bbox_inches="tight")
        print("Figure 2 (heatmap) saved.", flush=True)

    # Figure 3: Scientist % Rep by year, all industries overlaid
    fig3, ax3 = plt.subplots(figsize=(14, 7))
    for ind in INDUSTRIES:
        rd = sdf[(sdf["industry"] == ind) & (sdf["role"] == "Scientists") & (sdf["n"] >= 10)].sort_values("year")
        if len(rd) >= 3:
            ax3.plot(rd["year"], rd["frac_rep"], marker=".", markersize=4, linewidth=1.5, label=ind, alpha=0.8)
    ax3.axvline(x=2016, color="red", linestyle=":", linewidth=1.5, alpha=0.5, label="2016")
    ax3.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.6)
    ax3.set_ylabel("Scientists: % Donations to Republicans", fontsize=12)
    ax3.set_xlabel("Year", fontsize=12)
    ax3.set_title("Scientists' Republican Donation Share Across Industries (by Year)", fontsize=13, fontweight="bold")
    ax3.set_ylim(0, 1)
    ax3.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax3.legend(fontsize=8, ncol=3, loc="upper right")
    ax3.spines["top"].set_visible(False)
    ax3.spines["right"].set_visible(False)
    ax3.grid(axis="y", alpha=0.2)
    plt.tight_layout()
    fig3.savefig(OUTPUT_DIR / "yearly_scientists_overlay.png", dpi=300, bbox_inches="tight")
    fig3.savefig(OUTPUT_DIR / "yearly_scientists_overlay.pdf", bbox_inches="tight")
    print("Figure 3 (scientist overlay) saved.", flush=True)

    # Figure 4: Executive % Rep by year, all industries overlaid
    fig4, ax4 = plt.subplots(figsize=(14, 7))
    for ind in INDUSTRIES:
        rd = sdf[(sdf["industry"] == ind) & (sdf["role"] == "Executives") & (sdf["n"] >= 10)].sort_values("year")
        if len(rd) >= 3:
            ax4.plot(rd["year"], rd["frac_rep"], marker=".", markersize=4, linewidth=1.5, label=ind, alpha=0.8)
    ax4.axvline(x=2016, color="red", linestyle=":", linewidth=1.5, alpha=0.5, label="2016")
    ax4.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.6)
    ax4.set_ylabel("Executives: % Donations to Republicans", fontsize=12)
    ax4.set_xlabel("Year", fontsize=12)
    ax4.set_title("Executives' Republican Donation Share Across Industries (by Year)", fontsize=13, fontweight="bold")
    ax4.set_ylim(0, 1)
    ax4.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax4.legend(fontsize=8, ncol=3, loc="upper right")
    ax4.spines["top"].set_visible(False)
    ax4.spines["right"].set_visible(False)
    ax4.grid(axis="y", alpha=0.2)
    plt.tight_layout()
    fig4.savefig(OUTPUT_DIR / "yearly_executives_overlay.png", dpi=300, bbox_inches="tight")
    fig4.savefig(OUTPUT_DIR / "yearly_executives_overlay.pdf", bbox_inches="tight")
    print("Figure 4 (executive overlay) saved.", flush=True)

    # Figure 5: Gap evolution overlay
    fig5, ax5 = plt.subplots(figsize=(14, 7))
    for ind in INDUSTRIES:
        rd = gdf[gdf["industry"] == ind].sort_values("year")
        if len(rd) >= 3:
            ax5.plot(rd["year"], rd["gap"], marker=".", markersize=4, linewidth=1.5, label=ind, alpha=0.8)
    ax5.axvline(x=2016, color="red", linestyle=":", linewidth=1.5, alpha=0.5)
    ax5.axhline(y=0, color="gray", linestyle="--", linewidth=0.6)
    ax5.set_ylabel("Executive - Scientist Gap (pp)", fontsize=12)
    ax5.set_xlabel("Year", fontsize=12)
    ax5.set_title("Polarization Gap Evolution by Year (All Industries)", fontsize=13, fontweight="bold")
    ax5.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax5.legend(fontsize=8, ncol=3, loc="upper left")
    ax5.spines["top"].set_visible(False)
    ax5.spines["right"].set_visible(False)
    ax5.grid(axis="y", alpha=0.2)
    plt.tight_layout()
    fig5.savefig(OUTPUT_DIR / "yearly_gap_overlay.png", dpi=300, bbox_inches="tight")
    fig5.savefig(OUTPUT_DIR / "yearly_gap_overlay.pdf", bbox_inches="tight")
    print("Figure 5 (gap overlay) saved.", flush=True)

    # ── DETAILED REPORT ──────────────────────────────────────────────────
    report = "# Yearly Cross-Industry Scientist vs Executive Polarization\n\n"
    report += "## Methodology\n\n"
    report += "- **Source**: FEC individual contributions database, full DB (~210M contributions, 2004-2024)\n"
    report += "- **Bin**: Calendar year (extracted from MMDDYYYY transaction date)\n"
    report += "- **Processing**: Single-pass per election cycle; all 12 industries classified simultaneously via regex matching\n"
    report += "- **Role classification**: Scientists/Engineers vs Executives/Management based on occupation field keywords\n"
    report += "- **Party**: Two-party share (Republican / (Republican + Democrat)) by donation dollar amount\n"
    report += "- **Minimum N**: 10 donations per industry-year-role cell for inclusion\n\n"

    report += "## Industries Analyzed\n\n"
    for ind in INDUSTRIES:
        total = len(rdf[rdf["industry"] == ind])
        report += f"- **{ind}**: {total:,} donations\n"

    report += "\n## Summary: Pre-Trump vs Trump Era\n\n"
    report += "| Industry | Pre-Trump Avg Gap | Trump Era Avg Gap | Change |\n"
    report += "|----------|:-:|:-:|:-:|\n"
    for ind in INDUSTRIES:
        pre = gdf[(gdf["industry"] == ind) & (gdf["year"] <= 2015)]
        post = gdf[(gdf["industry"] == ind) & (gdf["year"] >= 2016)]
        pre_avg = pre["gap"].mean() if len(pre) > 0 else np.nan
        post_avg = post["gap"].mean() if len(post) > 0 else np.nan
        change = post_avg - pre_avg if not (np.isnan(pre_avg) or np.isnan(post_avg)) else np.nan
        ps = f"{pre_avg:+.1%}" if not np.isnan(pre_avg) else "N/A"
        pos = f"{post_avg:+.1%}" if not np.isnan(post_avg) else "N/A"
        cs = f"{change:+.1%}" if not np.isnan(change) else "N/A"
        report += f"| {ind} | {ps} | {pos} | {cs} |\n"

    report += "\n## Yearly Data Tables\n\n"
    for ind in INDUSTRIES:
        idata = sdf[sdf["industry"] == ind].copy()
        if len(idata) == 0:
            continue
        report += f"### {ind}\n\n"
        report += "| Year | All % Rep | Scientists % Rep | Executives % Rep | N All | N Sci | N Exe | Gap |\n"
        report += "|------|:-:|:-:|:-:|:-:|:-:|:-:|:-:|\n"
        for year in sorted(idata["year"].unique()):
            a = idata[(idata["year"] == year) & (idata["role"] == "All")]
            s = idata[(idata["year"] == year) & (idata["role"] == "Scientists")]
            e = idata[(idata["year"] == year) & (idata["role"] == "Executives")]
            av = f"{a['frac_rep'].values[0]:.1%}" if len(a) > 0 and not np.isnan(a['frac_rep'].values[0]) else "--"
            sv = f"{s['frac_rep'].values[0]:.1%}" if len(s) > 0 and s['n'].values[0] >= 10 and not np.isnan(s['frac_rep'].values[0]) else "--"
            ev = f"{e['frac_rep'].values[0]:.1%}" if len(e) > 0 and e['n'].values[0] >= 10 and not np.isnan(e['frac_rep'].values[0]) else "--"
            na = f"{int(a['n'].values[0]):,}" if len(a) > 0 else "--"
            ns = f"{int(s['n'].values[0]):,}" if len(s) > 0 else "--"
            ne = f"{int(e['n'].values[0]):,}" if len(e) > 0 else "--"
            if sv != "--" and ev != "--":
                gap = e['frac_rep'].values[0] - s['frac_rep'].values[0]
                gv = f"{gap:+.1%}"
            else:
                gv = "--"
            report += f"| {year} | {av} | {sv} | {ev} | {na} | {ns} | {ne} | {gv} |\n"
        report += "\n"

    report += "## Figures\n\n"
    report += "1. `yearly_all_industries.png` - 12-panel figure showing scientist vs executive % Republican by year for each industry\n"
    report += "2. `yearly_gap_heatmap.png` - Heatmap of executive-scientist gap by year and industry\n"
    report += "3. `yearly_scientists_overlay.png` - All industries' scientist % Republican overlaid on single plot\n"
    report += "4. `yearly_executives_overlay.png` - All industries' executive % Republican overlaid\n"
    report += "5. `yearly_gap_overlay.png` - Gap evolution for all industries overlaid\n"
    report += "6. `yearly_all_industries_stats.csv` - Full statistical table\n"
    report += "7. `yearly_all_industries.parquet` - Raw classified data for further analysis\n"

    with open(REPORT_DIR / "05_yearly_all_industries.md", "w") as f:
        f.write(report)
    print(f"Report saved to reports/05_yearly_all_industries.md", flush=True)


if __name__ == "__main__":
    main()
