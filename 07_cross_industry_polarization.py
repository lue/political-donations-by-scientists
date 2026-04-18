"""Cross-industry analysis: scientist vs management polarization.

Compares how scientists/engineers are politically polarized relative to
executives/management across multiple industries, using the 1% subsample
for speed then optionally the full DB.
"""

import sqlite3
import pandas as pd
import numpy as np
import re
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from config import OUTPUT_DIR, DB_PATH

REPORT_DIR = OUTPUT_DIR.parent / "reports"
SAMPLE_DB = DB_PATH.parent / "donations_sample_1pct.db"

# Use full DB if sample doesn't exist
USE_DB = SAMPLE_DB if SAMPLE_DB.exists() else DB_PATH

SCIENTIST_KEYWORDS = [
    "ENGINEER", "GEOLOGIST", "CHEMIST", "GEOPHYSICIST",
    "SCIENTIST", "RESEARCHER", "PHYSICIST", "GEOSCIENTIST",
    "PETROPHYSICIST", "TECHNOLOGIST", "BIOLOGIST", "MATHEMATICIAN",
    "DATA SCIENTIST", "SOFTWARE ENGINEER", "PROGRAMMER",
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
}

CYCLES_WITH_OCCUPATION = [c for c in range(2004, 2028, 2)]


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


def query_industry(con, industry_name, patterns):
    """Extract donations for one industry across all cycles."""
    include_re = re.compile("|".join(re.escape(p) for p in patterns["include"]), re.IGNORECASE)
    exclude_re = re.compile("|".join(re.escape(p) for p in patterns["exclude"]), re.IGNORECASE) if patterns["exclude"] else None

    all_results = []
    CHUNK = 500_000

    for cycle in CYCLES_WITH_OCCUPATION:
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
                "SELECT cmte_id, employer, occupation, transaction_amt "
                "FROM contributions WHERE cycle = ? LIMIT ? OFFSET ?",
                con, params=(cycle, CHUNK, offset)
            )
            offset += len(df)

            mask = df["employer"].fillna("").str.contains(include_re, na=False)
            df = df[mask]
            if len(df) > 0 and exclude_re:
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

        print(f"  {industry_name} cycle {cycle}: {cycle_matches:,} matches", flush=True)

    if not all_results:
        return pd.DataFrame()
    result = pd.concat(all_results, ignore_index=True)
    result = result.dropna(subset=["transaction_amt"])
    return result


def compute_rep_fraction(df):
    """Compute Republican fraction (two-party) by cycle and role."""
    results = []
    for role_name, role_filter in [
        ("All", None),
        ("Scientists", "scientist"),
        ("Executives", "executive"),
    ]:
        subset = df if role_filter is None else df[df["role"] == role_filter]
        for cycle in sorted(df["cycle"].unique()):
            cd = subset[subset["cycle"] == cycle]
            rep = cd.loc[cd["party"] == "republican", "transaction_amt"].sum()
            dem = cd.loc[cd["party"] == "democrat", "transaction_amt"].sum()
            two_party = rep + dem
            frac = rep / two_party if two_party > 0 else np.nan
            n = len(cd)
            results.append({
                "cycle": cycle,
                "role": role_name,
                "frac_republican": frac,
                "n_donations": n,
                "rep_amount": rep,
                "dem_amount": dem,
            })
    return pd.DataFrame(results)


def main():
    print(f"Using database: {USE_DB}", flush=True)
    print(f"Database size: {USE_DB.stat().st_size / 1e6:.0f} MB", flush=True)
    con = sqlite3.connect(str(USE_DB))
    con.execute("PRAGMA cache_size=-200000;")

    industry_stats = {}
    industry_dfs = {}

    for industry_name, patterns in INDUSTRIES.items():
        print(f"\n{'='*60}", flush=True)
        print(f"Processing: {industry_name}", flush=True)
        print(f"{'='*60}", flush=True)

        df = query_industry(con, industry_name, patterns)
        if len(df) == 0:
            print(f"  No data found for {industry_name}", flush=True)
            continue

        stats = compute_rep_fraction(df)
        industry_stats[industry_name] = stats
        industry_dfs[industry_name] = df

        # Print summary
        print(f"\n  {industry_name}: {len(df):,} total donations", flush=True)
        for role in ["All", "Scientists", "Executives"]:
            role_stats = stats[stats["role"] == role]
            if len(role_stats) > 0:
                recent = role_stats[role_stats["cycle"] >= 2016]
                if len(recent) > 0:
                    avg_rep = recent["frac_republican"].mean()
                    print(f"    {role}: avg {avg_rep:.1%} Republican (2016-2024)", flush=True)

    con.close()

    if not industry_stats:
        print("No data found for any industry.", flush=True)
        return

    # ── Generate multi-panel figure ──────────────────────────────────────
    n_industries = len(industry_stats)
    fig, axes = plt.subplots(2, 3, figsize=(18, 10), sharex=True, sharey=True)
    axes = axes.flatten()

    colors = {"All": "#333333", "Scientists": "#2166ac", "Executives": "#b2182b"}
    markers = {"All": "o", "Scientists": "s", "Executives": "^"}

    for idx, (industry_name, stats) in enumerate(industry_stats.items()):
        if idx >= 6:
            break
        ax = axes[idx]

        for role in ["All", "Scientists", "Executives"]:
            rd = stats[(stats["role"] == role) & (stats["n_donations"] >= 5)]
            if len(rd) == 0:
                continue
            ax.plot(rd["cycle"], rd["frac_republican"],
                    color=colors[role], marker=markers[role],
                    markersize=5, linewidth=1.5, label=role, alpha=0.9)

        ax.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.8, alpha=0.5)
        ax.set_title(industry_name, fontsize=12, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.3)

        if idx == 0:
            ax.legend(loc="best", fontsize=8)
        if idx >= 3:
            ax.set_xlabel("Election Cycle", fontsize=10)
            ax.tick_params(axis='x', rotation=45)
        if idx % 3 == 0:
            ax.set_ylabel("% Donations to Republicans\n(two-party share)", fontsize=10)

    # Hide unused axes
    for idx in range(n_industries, 6):
        axes[idx].set_visible(False)

    fig.suptitle("Scientist vs Executive Polarization Across Industries",
                 fontsize=14, fontweight="bold", y=1.02)
    plt.tight_layout()

    out_png = OUTPUT_DIR / "cross_industry_polarization.png"
    out_pdf = OUTPUT_DIR / "cross_industry_polarization.pdf"
    fig.savefig(out_png, dpi=300, bbox_inches="tight")
    fig.savefig(out_pdf, bbox_inches="tight")
    print(f"\nFigure saved to:\n  {out_png}\n  {out_pdf}", flush=True)

    # ── Generate polarization gap heatmap ────────────────────────────────
    gap_data = []
    for industry_name, stats in industry_stats.items():
        for cycle in sorted(stats["cycle"].unique()):
            sci = stats[(stats["role"] == "Scientists") & (stats["cycle"] == cycle)]
            exe = stats[(stats["role"] == "Executives") & (stats["cycle"] == cycle)]
            if len(sci) > 0 and len(exe) > 0:
                sci_frac = sci["frac_republican"].values[0]
                exe_frac = exe["frac_republican"].values[0]
                sci_n = sci["n_donations"].values[0]
                exe_n = exe["n_donations"].values[0]
                if sci_n >= 5 and exe_n >= 5 and not np.isnan(sci_frac) and not np.isnan(exe_frac):
                    gap_data.append({
                        "industry": industry_name,
                        "cycle": cycle,
                        "gap": exe_frac - sci_frac,
                        "sci_frac": sci_frac,
                        "exe_frac": exe_frac,
                    })

    if gap_data:
        gap_df = pd.DataFrame(gap_data)
        pivot = gap_df.pivot(index="industry", columns="cycle", values="gap")

        fig2, ax2 = plt.subplots(figsize=(14, 5))
        im = ax2.imshow(pivot.values, cmap="RdBu_r", aspect="auto",
                        vmin=-0.5, vmax=0.5)
        ax2.set_xticks(range(len(pivot.columns)))
        ax2.set_xticklabels(pivot.columns, rotation=45)
        ax2.set_yticks(range(len(pivot.index)))
        ax2.set_yticklabels(pivot.index)
        ax2.set_title("Executive - Scientist Republican Fraction Gap\n(Red = Executives more Republican than Scientists)",
                       fontsize=12, fontweight="bold")

        # Add text annotations
        for i in range(len(pivot.index)):
            for j in range(len(pivot.columns)):
                val = pivot.values[i, j]
                if not np.isnan(val):
                    ax2.text(j, i, f"{val:+.0%}", ha="center", va="center",
                             fontsize=8, color="white" if abs(val) > 0.25 else "black")

        plt.colorbar(im, ax=ax2, label="Gap (Executive - Scientist)", shrink=0.8)
        plt.tight_layout()

        heatmap_png = OUTPUT_DIR / "polarization_gap_heatmap.png"
        heatmap_pdf = OUTPUT_DIR / "polarization_gap_heatmap.pdf"
        fig2.savefig(heatmap_png, dpi=300, bbox_inches="tight")
        fig2.savefig(heatmap_pdf, bbox_inches="tight")
        print(f"\nHeatmap saved to:\n  {heatmap_png}\n  {heatmap_pdf}", flush=True)

        # Save gap table
        gap_csv = OUTPUT_DIR / "polarization_gap_stats.csv"
        gap_df.to_csv(gap_csv, index=False)
        print(f"Gap stats saved to: {gap_csv}", flush=True)

    # ── Save detailed report ─────────────────────────────────────────────
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / "04_cross_industry_results.md"
    with open(report_path, "w") as f:
        f.write("# Cross-Industry Scientist vs Executive Polarization Results\n\n")
        f.write(f"## Database: {'1% Subsample' if 'sample' in str(USE_DB) else 'Full DB'}\n\n")

        for industry_name, stats in industry_stats.items():
            f.write(f"### {industry_name}\n\n")
            df = industry_dfs[industry_name]
            f.write(f"- Total donations: {len(df):,}\n")
            f.write(f"- Scientists: {len(df[df['role']=='scientist']):,}\n")
            f.write(f"- Executives: {len(df[df['role']=='executive']):,}\n\n")

            f.write("| Cycle | All | Scientists | Executives | Gap |\n")
            f.write("|-------|-----|-----------|-----------|-----|\n")
            for cycle in sorted(stats["cycle"].unique()):
                all_r = stats[(stats["role"] == "All") & (stats["cycle"] == cycle)]
                sci_r = stats[(stats["role"] == "Scientists") & (stats["cycle"] == cycle)]
                exe_r = stats[(stats["role"] == "Executives") & (stats["cycle"] == cycle)]
                all_v = f"{all_r['frac_republican'].values[0]:.1%}" if len(all_r) > 0 and not np.isnan(all_r['frac_republican'].values[0]) else "N/A"
                sci_v = f"{sci_r['frac_republican'].values[0]:.1%}" if len(sci_r) > 0 and sci_r['n_donations'].values[0] >= 5 and not np.isnan(sci_r['frac_republican'].values[0]) else "N/A"
                exe_v = f"{exe_r['frac_republican'].values[0]:.1%}" if len(exe_r) > 0 and exe_r['n_donations'].values[0] >= 5 and not np.isnan(exe_r['frac_republican'].values[0]) else "N/A"
                if sci_v != "N/A" and exe_v != "N/A":
                    gap = exe_r['frac_republican'].values[0] - sci_r['frac_republican'].values[0]
                    gap_v = f"{gap:+.1%}"
                else:
                    gap_v = "N/A"
                f.write(f"| {cycle} | {all_v} | {sci_v} | {exe_v} | {gap_v} |\n")
            f.write("\n")

    print(f"\nDetailed report saved to: {report_path}", flush=True)


if __name__ == "__main__":
    main()
