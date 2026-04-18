"""Pre vs post 2016 polarization analysis on full DB.

Focus: Did the scientist-executive gap exist before 2016, or did Trump create it?
Uses full DB for reliable pre-2016 numbers (2004-2014 had small but real N).
"""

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
]
EXECUTIVE_KEYWORDS = [
    "CHAIRMAN", "CEO", "COO", "CFO", "CTO",
    "VICE PRESIDENT", "VP", "PRESIDENT",
    "EXECUTIVE", "DIRECTOR", "OFFICER",
]

# Only industries with enough pre-2016 data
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
    "Automotive": {
        "include": ["GENERAL MOTORS", "FORD MOTOR", "STELLANTIS",
                     "CHRYSLER", "TOYOTA", "HONDA", "BMW",
                     "MERCEDES", "VOLKSWAGEN"],
        "exclude": ["FORD FOUNDATION", "FORD SCHOOL", "FORD HOSPITAL"],
    },
}

CYCLES = [2004, 2006, 2008, 2010, 2012, 2014, 2016, 2018, 2020, 2022, 2024]
PRESIDENTIAL = {2004, 2008, 2012, 2016, 2020, 2024}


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
    CHUNK = 2_000_000
    for cycle in CYCLES:
        cnt = con.execute("SELECT COUNT(*) FROM contributions WHERE cycle = ?", (cycle,)).fetchone()[0]
        if cnt == 0: continue
        cm = pd.read_sql_query("SELECT cmte_id, cmte_pty_affiliation FROM committees WHERE cycle = ?", con, params=(cycle,))
        offset = 0
        cycle_n = 0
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
                cycle_n += len(df)
        print(f"  {name} {cycle}: {cycle_n:,}", flush=True)
    if not all_results: return pd.DataFrame()
    return pd.concat(all_results, ignore_index=True).dropna(subset=["transaction_amt"])


def compute_stats(df):
    results = []
    for role in ["All", "Scientists", "Executives"]:
        if role == "All": subset = df
        elif role == "Scientists": subset = df[df["role"] == "scientist"]
        else: subset = df[df["role"] == "executive"]
        for cycle in sorted(df["cycle"].unique()):
            cd = subset[subset["cycle"] == cycle]
            rep = cd.loc[cd["party"] == "republican", "transaction_amt"].sum()
            dem = cd.loc[cd["party"] == "democrat", "transaction_amt"].sum()
            tp = rep + dem
            results.append({"cycle": cycle, "role": role, "frac_rep": rep/tp if tp > 0 else np.nan, "n": len(cd)})
    return pd.DataFrame(results)


def main():
    print(f"Using FULL DB: {DB_PATH} ({DB_PATH.stat().st_size/1e9:.1f} GB)", flush=True)
    con = sqlite3.connect(str(DB_PATH))
    con.execute("PRAGMA cache_size=-500000;")

    industry_stats = {}
    for name, patterns in INDUSTRIES.items():
        print(f"\n{name}:", flush=True)
        df = query_industry(con, name, patterns)
        if len(df) == 0: continue
        stats = compute_stats(df)
        industry_stats[name] = stats
    con.close()

    # ── Main figure: 2x3 grid with pre/post 2016 vertical line ──────────
    fig, axes = plt.subplots(2, 3, figsize=(18, 10), sharex=True, sharey=True)
    axes = axes.flatten()
    colors = {"All": "#333333", "Scientists": "#2166ac", "Executives": "#b2182b"}
    markers = {"All": "o", "Scientists": "s", "Executives": "^"}

    for idx, (name, stats) in enumerate(industry_stats.items()):
        ax = axes[idx]
        for role in ["Executives", "Scientists", "All"]:
            rd = stats[(stats["role"] == role) & (stats["n"] >= 10)]
            if len(rd) == 0: continue
            ax.plot(rd["cycle"], rd["frac_rep"], color=colors[role], marker=markers[role],
                    markersize=6, linewidth=2, label=role, alpha=0.9)

        # Mark 2016 as the dividing line
        ax.axvline(x=2016, color="red", linestyle=":", linewidth=1.5, alpha=0.6)
        ax.text(2015.5, 0.95, "pre-Trump", ha="right", fontsize=7, color="gray", alpha=0.7)
        ax.text(2016.5, 0.95, "post-Trump", ha="left", fontsize=7, color="gray", alpha=0.7)

        # Presidential year shading
        for c in PRESIDENTIAL:
            if c in [cy for cy in stats["cycle"].unique()]:
                ax.axvline(x=c, color="gold", alpha=0.12, linewidth=8)

        ax.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.7, alpha=0.5)
        ax.set_title(name, fontsize=13, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.2)
        if idx == 0: ax.legend(fontsize=8, loc="best")
        if idx >= 3:
            ax.set_xlabel("Election Cycle", fontsize=11)
            ax.tick_params(axis='x', rotation=45)
        if idx % 3 == 0: ax.set_ylabel("% Donations to Republicans\n(two-party share)", fontsize=10)

    fig.suptitle("Was the Scientist-Executive Gap There Before Trump?\n(FEC Full DB, 2004-2024 | Yellow = Presidential | Red dotted = 2016)",
                 fontsize=14, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT_DIR / "pre_post_2016.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / "pre_post_2016.pdf", bbox_inches="tight")
    print("\nMain figure saved.", flush=True)

    # ── Summary table ────────────────────────────────────────────────────
    print("\n" + "="*100, flush=True)
    print("PRE vs POST 2016: Scientist-Executive Gap", flush=True)
    print("="*100, flush=True)

    header = f"{'Industry':<14}"
    for c in CYCLES:
        tag = "P" if c in PRESIDENTIAL else "M"
        header += f" {c}{tag}  "
    print(header, flush=True)
    print("-"*100, flush=True)

    for name, stats in industry_stats.items():
        # Scientists row
        row_sci = f"  Sci {'':>7}"
        row_exe = f"  Exe {'':>7}"
        row_gap = f"  Gap {'':>7}"
        for c in CYCLES:
            sci = stats[(stats["role"] == "Scientists") & (stats["cycle"] == c)]
            exe = stats[(stats["role"] == "Executives") & (stats["cycle"] == c)]
            if len(sci) > 0 and sci["n"].values[0] >= 10 and not np.isnan(sci["frac_rep"].values[0]):
                row_sci += f" {sci['frac_rep'].values[0]:>5.0%}  "
            else:
                row_sci += "    --  "
            if len(exe) > 0 and exe["n"].values[0] >= 10 and not np.isnan(exe["frac_rep"].values[0]):
                row_exe += f" {exe['frac_rep'].values[0]:>5.0%}  "
            else:
                row_exe += "    --  "
            if (len(sci) > 0 and len(exe) > 0 and
                sci["n"].values[0] >= 10 and exe["n"].values[0] >= 10 and
                not np.isnan(sci["frac_rep"].values[0]) and not np.isnan(exe["frac_rep"].values[0])):
                gap = exe["frac_rep"].values[0] - sci["frac_rep"].values[0]
                row_gap += f" {gap:>+5.0%}  "
            else:
                row_gap += "    --  "

        print(f"{name:<14}", flush=True)
        print(row_sci, flush=True)
        print(row_exe, flush=True)
        print(row_gap, flush=True)
        print(flush=True)

    # ── Pre vs Post comparison ───────────────────────────────────────────
    print("\n" + "="*80, flush=True)
    print("AVERAGE GAP: Pre-Trump (2004-2014) vs Trump Era (2016-2024)", flush=True)
    print("="*80, flush=True)
    print(f"{'Industry':<14} {'Pre-Trump Gap':>14} {'Trump Era Gap':>14} {'Change':>10}", flush=True)
    print("-"*55, flush=True)

    for name, stats in industry_stats.items():
        pre_gaps = []
        post_gaps = []
        for c in CYCLES:
            sci = stats[(stats["role"] == "Scientists") & (stats["cycle"] == c)]
            exe = stats[(stats["role"] == "Executives") & (stats["cycle"] == c)]
            if (len(sci) > 0 and len(exe) > 0 and
                sci["n"].values[0] >= 10 and exe["n"].values[0] >= 10):
                sf, ef = sci["frac_rep"].values[0], exe["frac_rep"].values[0]
                if not np.isnan(sf) and not np.isnan(ef):
                    gap = ef - sf
                    if c <= 2014:
                        pre_gaps.append(gap)
                    else:
                        post_gaps.append(gap)

        pre_avg = np.mean(pre_gaps) if pre_gaps else float("nan")
        post_avg = np.mean(post_gaps) if post_gaps else float("nan")
        change = post_avg - pre_avg if not (np.isnan(pre_avg) or np.isnan(post_avg)) else float("nan")

        pre_s = f"{pre_avg:>+.1%}" if not np.isnan(pre_avg) else "N/A"
        post_s = f"{post_avg:>+.1%}" if not np.isnan(post_avg) else "N/A"
        chg_s = f"{change:>+.1%}" if not np.isnan(change) else "N/A"
        print(f"{name:<14} {pre_s:>14} {post_s:>14} {chg_s:>10}", flush=True)


if __name__ == "__main__":
    main()
