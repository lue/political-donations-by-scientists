"""Cross-industry polarization analysis on full DB, cycles 2008-2024 only."""

import sqlite3
import pandas as pd
import numpy as np
import re
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from config import OUTPUT_DIR, DB_PATH

REPORT_DIR = OUTPUT_DIR.parent / "reports"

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


def query_industry(con, industry_name, patterns):
    include_re = re.compile("|".join(re.escape(p) for p in patterns["include"]), re.IGNORECASE)
    exclude_re = re.compile("|".join(re.escape(p) for p in patterns["exclude"]), re.IGNORECASE) if patterns["exclude"] else None

    all_results = []
    CHUNK = 2_000_000

    for cycle in CYCLES:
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
        print(f"  {industry_name} {cycle}: {cycle_matches:,}", flush=True)

    if not all_results:
        return pd.DataFrame()
    result = pd.concat(all_results, ignore_index=True)
    return result.dropna(subset=["transaction_amt"])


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
    print(f"Using FULL database: {DB_PATH} ({DB_PATH.stat().st_size / 1e9:.1f} GB)", flush=True)
    con = sqlite3.connect(str(DB_PATH))
    con.execute("PRAGMA cache_size=-500000;")

    industry_stats = {}

    for name, patterns in INDUSTRIES.items():
        print(f"\n{'='*50}\n{name}\n{'='*50}", flush=True)
        df = query_industry(con, name, patterns)
        if len(df) == 0:
            continue
        stats = compute_rep_fraction(df)
        industry_stats[name] = stats
        print(f"  Total: {len(df):,}", flush=True)
        for role in ["All", "Scientists", "Executives"]:
            rs = stats[(stats["role"] == role) & (stats["cycle"] >= 2016)]
            if len(rs) > 0:
                print(f"    {role}: {rs['frac_republican'].mean():.1%} Rep avg (2016-24)", flush=True)
    con.close()

    # ── Multi-panel figure ───────────────────────────────────────────────
    fig, axes = plt.subplots(2, 3, figsize=(18, 10), sharex=True, sharey=True)
    axes = axes.flatten()
    colors = {"All": "#333333", "Scientists": "#2166ac", "Executives": "#b2182b"}
    markers = {"All": "o", "Scientists": "s", "Executives": "^"}

    for idx, (name, stats) in enumerate(industry_stats.items()):
        if idx >= 6:
            break
        ax = axes[idx]
        for role in ["All", "Scientists", "Executives"]:
            rd = stats[(stats["role"] == role) & (stats["n_donations"] >= 10)]
            if len(rd) == 0:
                continue
            ax.plot(rd["cycle"], rd["frac_republican"],
                    color=colors[role], marker=markers[role],
                    markersize=6, linewidth=2, label=role, alpha=0.9)
        ax.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.8, alpha=0.5)
        ax.set_title(name, fontsize=13, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.3)
        if idx == 0:
            ax.legend(loc="upper left", fontsize=9)
        if idx >= 3:
            ax.set_xlabel("Election Cycle", fontsize=11)
            ax.tick_params(axis='x', rotation=45)
        if idx % 3 == 0:
            ax.set_ylabel("% Donations to Republicans\n(two-party share)", fontsize=11)
    for idx in range(len(industry_stats), 6):
        axes[idx].set_visible(False)

    fig.suptitle("Scientist vs Executive Political Polarization Across Industries\n(FEC Individual Contributions, 2008-2024)",
                 fontsize=15, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT_DIR / "cross_industry_polarization_full.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / "cross_industry_polarization_full.pdf", bbox_inches="tight")
    print(f"\nFigure saved.", flush=True)

    # ── Heatmap ──────────────────────────────────────────────────────────
    gap_data = []
    for name, stats in industry_stats.items():
        for cycle in sorted(stats["cycle"].unique()):
            sci = stats[(stats["role"] == "Scientists") & (stats["cycle"] == cycle)]
            exe = stats[(stats["role"] == "Executives") & (stats["cycle"] == cycle)]
            if len(sci) > 0 and len(exe) > 0:
                sf, ef = sci["frac_republican"].values[0], exe["frac_republican"].values[0]
                sn, en = sci["n_donations"].values[0], exe["n_donations"].values[0]
                if sn >= 10 and en >= 10 and not np.isnan(sf) and not np.isnan(ef):
                    gap_data.append({"industry": name, "cycle": cycle, "gap": ef - sf})
    if gap_data:
        gdf = pd.DataFrame(gap_data)
        pivot = gdf.pivot(index="industry", columns="cycle", values="gap")
        fig2, ax2 = plt.subplots(figsize=(14, 5))
        im = ax2.imshow(pivot.values, cmap="RdBu_r", aspect="auto", vmin=-0.5, vmax=0.5)
        ax2.set_xticks(range(len(pivot.columns)))
        ax2.set_xticklabels(pivot.columns, rotation=45)
        ax2.set_yticks(range(len(pivot.index)))
        ax2.set_yticklabels(pivot.index)
        ax2.set_title("Executive - Scientist Republican Fraction Gap\n(Red = Executives more Republican than Scientists)", fontsize=13, fontweight="bold")
        for i in range(len(pivot.index)):
            for j in range(len(pivot.columns)):
                val = pivot.values[i, j]
                if not np.isnan(val):
                    ax2.text(j, i, f"{val:+.0%}", ha="center", va="center",
                             fontsize=9, color="white" if abs(val) > 0.25 else "black")
        plt.colorbar(im, ax=ax2, label="Gap (Exec - Scientist)", shrink=0.8)
        plt.tight_layout()
        fig2.savefig(OUTPUT_DIR / "polarization_gap_heatmap_full.png", dpi=300, bbox_inches="tight")
        fig2.savefig(OUTPUT_DIR / "polarization_gap_heatmap_full.pdf", bbox_inches="tight")
        print("Heatmap saved.", flush=True)

    # ── Summary table ────────────────────────────────────────────────────
    print("\n\n" + "="*80, flush=True)
    print("CROSS-INDUSTRY SUMMARY (2016-2024 average)", flush=True)
    print("="*80, flush=True)
    print(f"{'Industry':<15} {'All':>8} {'Scientists':>12} {'Executives':>12} {'Gap':>8}", flush=True)
    print("-"*60, flush=True)
    for name, stats in industry_stats.items():
        recent = stats[stats["cycle"] >= 2016]
        all_avg = recent[recent["role"] == "All"]["frac_republican"].mean()
        sci_avg = recent[recent["role"] == "Scientists"]["frac_republican"].mean()
        exe_avg = recent[recent["role"] == "Executives"]["frac_republican"].mean()
        gap = exe_avg - sci_avg
        print(f"{name:<15} {all_avg:>7.1%} {sci_avg:>11.1%} {exe_avg:>11.1%} {gap:>+7.1%}", flush=True)


if __name__ == "__main__":
    main()
