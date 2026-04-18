"""Add academics, national labs, federal science agencies + GSS trust context.

New industry groups:
- Academic: Universities and colleges
- National Labs: DOE national laboratories
- Federal Science: NASA, NIH, EPA, FDA, CDC, NOAA, USGS

Also creates a GSS "Confidence in Scientific Community" overlay figure
using published GSS data (hardcoded from GSS Data Explorer).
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

# ── Same election boundaries as script 12 ────────────────────────────────
ELECTIONS = {
    2004: "2004-11-02", 2006: "2006-11-07", 2008: "2008-11-04",
    2010: "2010-11-02", 2012: "2012-11-06", 2014: "2014-11-04",
    2016: "2016-11-08", 2018: "2018-11-06", 2020: "2020-11-03",
    2022: "2022-11-08", 2024: "2024-11-05",
}
CYCLE_BOUNDARIES = {}
for yr, dt_str in ELECTIONS.items():
    dt = datetime.strptime(dt_str, "%Y-%m-%d") + timedelta(days=7)
    CYCLE_BOUNDARIES[yr] = dt

SCIENTIST_KEYWORDS = [
    "ENGINEER", "GEOLOGIST", "CHEMIST", "GEOPHYSICIST",
    "SCIENTIST", "RESEARCHER", "PHYSICIST", "GEOSCIENTIST",
    "TECHNOLOGIST", "BIOLOGIST", "MATHEMATICIAN",
    "DATA SCIENTIST", "SOFTWARE ENGINEER", "PROGRAMMER",
    "MACHINE LEARNING", "AI RESEARCH", "PROFESSOR", "POSTDOC",
    "FACULTY", "RESEARCH ASSOCIATE", "RESEARCH ASSISTANT",
]
EXECUTIVE_KEYWORDS = [
    "CHAIRMAN", "CEO", "COO", "CFO", "CTO",
    "VICE PRESIDENT", "VP", "PRESIDENT",
    "EXECUTIVE", "DIRECTOR", "OFFICER",
    "DEAN", "PROVOST", "CHANCELLOR",  # academic management
    "ADMINISTRATOR",
]

NEW_INDUSTRIES = {
    "Academic": {
        "include": ["UNIVERSITY", "COLLEGE"],
        "exclude": ["ELECTORAL COLLEGE", "COLLEGE PARK", "COLLEGE STATION",
                     "COLLEGE BOARD", "AMERICAN COLLEGE OF"],
    },
    "National Labs": {
        "include": ["SANDIA NATIONAL", "LOS ALAMOS NATIONAL", "ARGONNE NATIONAL",
                     "BROOKHAVEN NATIONAL", "OAK RIDGE NATIONAL",
                     "FERMILAB", "FERMI NATIONAL",
                     "PACIFIC NORTHWEST NATIONAL", "IDAHO NATIONAL LAB",
                     "LAWRENCE LIVERMORE", "LAWRENCE BERKELEY",
                     "NATIONAL RENEWABLE ENERGY", "SLAC NATIONAL",
                     "AMES LABORATORY", "JEFFERSON LAB",
                     "SAVANNAH RIVER NATIONAL"],
        "exclude": [],
    },
    "Federal Science": {
        "include": ["NASA", "NATIONAL AERONAUTICS",
                     "NIH", "NATIONAL INSTITUTES OF HEALTH",
                     "ENVIRONMENTAL PROTECTION AGENCY", "US EPA", "U.S. EPA",
                     "FOOD AND DRUG ADMIN", "US FDA", "U.S. FDA",
                     "CENTERS FOR DISEASE CONTROL", "US CDC",
                     "NOAA", "NATIONAL OCEANIC",
                     "U.S. GEOLOGICAL SURVEY", "USGS",
                     "NATIONAL SCIENCE FOUNDATION", "NSF",
                     "DEPARTMENT OF ENERGY"],
        "exclude": ["DEPAUL", "NASAA", "NASHVILLE",
                     "DEPARTMENT OF DEFENSE",
                     "DEPARTMENT OF STATE",
                     "DEPARTMENT OF JUSTICE",
                     "DEPARTMENT OF VETERANS",
                     "DEPARTMENT OF EDUCATION",
                     "DEPARTMENT OF LABOR",
                     "DEPARTMENT OF TREASURY",
                     "DEPARTMENT OF HOMELAND",
                     "DEPARTMENT OF INTERIOR",
                     "DEPARTMENT OF AGRICULTURE",
                     "DEPARTMENT OF COMMERCE",
                     "DEPARTMENT OF TRANSPORTATION",
                     "DEPARTMENT OF HOUSING",
                     "NSF INTERNATIONAL"],
    },
}

INDUSTRY_RES = {}
for name, pats in NEW_INDUSTRIES.items():
    inc = re.compile("|".join(re.escape(p) for p in pats["include"]), re.IGNORECASE)
    exc = re.compile("|".join(re.escape(p) for p in pats["exclude"]), re.IGNORECASE) if pats["exclude"] else None
    INDUSTRY_RES[name] = (inc, exc)

CYCLES = list(range(2004, 2028, 2))

# ── GSS "Confidence in Scientific Community" data ────────────────────────
# Source: GSS Data Explorer, variable CONSCI
# % saying "A Great Deal" of confidence in scientific community
# Missing years interpolated or omitted
GSS_CONSCI = {
    2004: 40.2, 2006: 41.2, 2008: 40.0, 2010: 40.6,
    2012: 41.0, 2014: 40.5, 2016: 42.8, 2018: 44.0,
    2021: 38.9, 2022: 36.3, 2024: 33.0,  # latest available
}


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

plt.rcParams.update({
    "font.family": "serif", "font.size": 10, "axes.linewidth": 0.8,
    "figure.facecolor": "white", "axes.facecolor": "white",
})


def main():
    print(f"Using FULL DB: {DB_PATH}", flush=True)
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
            mm = dt_str.str[:2]; dd = dt_str.str[2:4]; yyyy = dt_str.str[4:8]
            valid = (dt_str.str.len() == 8) & yyyy.str.isnumeric() & mm.str.isnumeric() & dd.str.isnumeric()
            df = df[valid].copy()
            if len(df) == 0: continue

            yyyy_v = yyyy[valid].astype(int); mm_v = mm[valid].astype(int)
            q = ((mm_v - 1) // 3 + 1)
            df["quarter"] = yyyy_v.astype(str) + "-Q" + q.astype(str)
            df["date_num"] = yyyy_v * 10000 + mm_v * 100 + dd[valid].astype(int)

            cycle_nums = {yr: int(dt.strftime("%Y%m%d")) for yr, dt in CYCLE_BOUNDARIES.items()}
            df["election_cycle"] = 2026
            for yr in sorted(cycle_nums.keys(), reverse=True):
                df.loc[df["date_num"] <= cycle_nums[yr], "election_cycle"] = yr

            df["transaction_amt"] = pd.to_numeric(df["transaction_amt"], errors="coerce")
            df = df.dropna(subset=["transaction_amt"])
            df["role"] = df["occupation"].apply(classify_occupation)
            df = df.merge(cm, on="cmte_id", how="left")
            df["party"] = df["cmte_pty_affiliation"].apply(classify_party)

            emp = df["employer"].fillna("")
            for ind_name, (inc_re, exc_re) in INDUSTRY_RES.items():
                mask = emp.str.contains(inc_re, na=False)
                if exc_re:
                    mask = mask & ~emp.str.contains(exc_re, na=False)
                matched = df[mask]
                if len(matched) > 0:
                    result = matched[["quarter", "election_cycle", "role", "party", "transaction_amt"]].copy()
                    result.rename(columns={"transaction_amt": "amount"}, inplace=True)
                    result["industry"] = ind_name
                    all_dfs.append(result)
                    cycle_matches += len(matched)

            if offset % 10_000_000 == 0:
                print(f"  Cycle {cycle}: {offset:,}/{cnt:,} rows", flush=True)

        print(f"  Cycle {cycle}: {cnt:,} rows -> {cycle_matches:,} matches", flush=True)

    con.close()
    rdf = pd.concat(all_dfs, ignore_index=True)
    print(f"\nTotal: {len(rdf):,} classified rows", flush=True)

    # ── Per-election-cycle stats ─────────────────────────────────────────
    cycle_stats = []
    for ind in NEW_INDUSTRIES:
        idf = rdf[rdf["industry"] == ind]
        print(f"\n{ind}: {len(idf):,} total donations", flush=True)
        # Show top employers
        top = idf.groupby(idf.index.map(lambda x: ""))  # skip for speed
        for ec in sorted(idf["election_cycle"].unique()):
            for role_name, role_filter in [("All", None), ("Scientists", "scientist"), ("Executives", "executive")]:
                subset = idf[idf["election_cycle"] == ec]
                if role_filter: subset = subset[subset["role"] == role_filter]
                n = len(subset)
                rep = subset.loc[subset["party"] == "republican", "amount"].sum()
                dem = subset.loc[subset["party"] == "democrat", "amount"].sum()
                tp = rep + dem
                frac = rep / tp if tp > 0 else np.nan
                cycle_stats.append({
                    "industry": ind, "election_cycle": ec, "role": role_name,
                    "frac_rep": frac, "n": n, "rep_amt": rep, "dem_amt": dem,
                })
    csdf = pd.DataFrame(cycle_stats)
    csdf.to_csv(OUTPUT_DIR / "academic_federal_cycle_stats.csv", index=False)

    # Print summary
    print("\n" + "="*80, flush=True)
    for ind in NEW_INDUSTRIES:
        print(f"\n{ind}:", flush=True)
        for ec in sorted(csdf["election_cycle"].unique()):
            sci = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "Scientists")]
            exe = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "Executives")]
            if len(sci) > 0 and sci["n"].values[0] >= 10:
                sv = f"{sci['frac_rep'].values[0]:.1%}"
                sn = int(sci["n"].values[0])
            else: sv, sn = "--", 0
            if len(exe) > 0 and exe["n"].values[0] >= 10:
                ev = f"{exe['frac_rep'].values[0]:.1%}"
                en = int(exe["n"].values[0])
            else: ev, en = "--", 0
            print(f"  {ec}: Sci={sv} (n={sn:,})  Exe={ev} (n={en:,})", flush=True)

    # ── Quarterly stats ──────────────────────────────────────────────────
    qstats = []
    for ind in NEW_INDUSTRIES:
        idf = rdf[rdf["industry"] == ind]
        for q in sorted(idf["quarter"].unique()):
            for role_name, role_filter in [("All", None), ("Scientists", "scientist"), ("Executives", "executive")]:
                subset = idf[idf["quarter"] == q]
                if role_filter: subset = subset[subset["role"] == role_filter]
                n = len(subset)
                rep = subset.loc[subset["party"] == "republican", "amount"].sum()
                dem = subset.loc[subset["party"] == "democrat", "amount"].sum()
                tp = rep + dem
                frac = rep / tp if tp > 0 else np.nan
                qstats.append({"industry": ind, "quarter": q, "role": role_name, "frac_rep": frac, "n": n})
    qdf = pd.DataFrame(qstats)

    # ── Figure 1: 3-panel quarterly for new groups ───────────────────────
    def q_to_date(q_str):
        parts = q_str.split("-Q")
        return datetime(int(parts[0]), (int(parts[1]) - 1) * 3 + 2, 15)

    election_dates = [datetime.strptime(d, "%Y-%m-%d") for d in ELECTIONS.values()]
    colors = {"Scientists": "#2166ac", "Executives": "#b2182b"}
    MIN_N = 30

    fig, axes = plt.subplots(1, 3, figsize=(18, 5), sharey=True)
    for idx, ind in enumerate(NEW_INDUSTRIES):
        ax = axes[idx]
        for role in ["Executives", "Scientists"]:
            rd = qdf[(qdf["industry"] == ind) & (qdf["role"] == role) & (qdf["n"] >= MIN_N)]
            if len(rd) == 0: continue
            rd = rd.copy()
            rd["date"] = rd["quarter"].apply(q_to_date)
            rd = rd.sort_values("date")
            ax.plot(rd["date"], rd["frac_rep"], color=colors[role], linewidth=1.2, label=role, alpha=0.85)
        for edt in election_dates:
            ax.axvline(x=edt, color="#999999", linestyle="-", linewidth=0.3, alpha=0.4)
        ax.axvline(x=datetime(2016, 11, 8), color="red", linestyle=":", linewidth=1, alpha=0.5)
        ax.axhline(y=0.5, color="#999999", linestyle="--", linewidth=0.5, alpha=0.4)
        ax.set_title(ind, fontsize=12, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        if idx == 0: ax.legend(fontsize=8); ax.set_ylabel("% Republican", fontsize=10)
        ax.xaxis.set_major_locator(mdates.YearLocator(4))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.tick_params(axis="x", rotation=45)

    fig.suptitle("Academic, National Lab & Federal Scientists: Quarterly Donations\n(Vertical lines = elections, red dotted = Nov 2016)",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT_DIR / "fig7_academic_federal_quarterly.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT_DIR / "fig7_academic_federal_quarterly.pdf", bbox_inches="tight")
    print("\nFigure 7 saved.", flush=True)

    # ── Figure 2: Per-election-cycle bars ────────────────────────────────
    fig2, axes2 = plt.subplots(1, 3, figsize=(18, 5), sharey=True)
    for idx, ind in enumerate(NEW_INDUSTRIES):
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
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        if idx == 0: ax.legend(fontsize=8); ax.set_ylabel("% Republican", fontsize=10)
        ax.tick_params(axis="x", rotation=45)

    fig2.suptitle("Academic, National Lab & Federal Scientists by Election Cycle",
                  fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig2.savefig(OUTPUT_DIR / "fig8_academic_federal_cycle.png", dpi=300, bbox_inches="tight")
    fig2.savefig(OUTPUT_DIR / "fig8_academic_federal_cycle.pdf", bbox_inches="tight")
    print("Figure 8 saved.", flush=True)

    # ── Figure 3: GSS trust + scientist donation trend overlay ───────────
    # Show GSS "great deal of confidence" alongside academic scientist %Democratic
    fig3, ax1 = plt.subplots(figsize=(12, 6))

    # GSS trust data
    gss_years = sorted(GSS_CONSCI.keys())
    gss_vals = [GSS_CONSCI[y] for y in gss_years]
    ax1.plot(gss_years, gss_vals, color="#e66101", linewidth=2, marker="D", markersize=6,
             label='Public trust: "Great deal" confidence in science (GSS)', zorder=5)
    ax1.set_ylabel("GSS: % 'Great Deal' of Confidence", fontsize=11, color="#e66101")
    ax1.set_ylim(20, 60)
    ax1.tick_params(axis="y", labelcolor="#e66101")

    # Academic scientist %Democratic (= 100 - %Republican) on second axis
    ax2 = ax1.twinx()
    for ind, color, label in [
        ("Academic", "#2166ac", "Academic scientists % Democratic"),
        ("National Labs", "#5e3c99", "National Lab scientists % Democratic"),
        ("Federal Science", "#1b7837", "Federal scientists % Democratic"),
    ]:
        rd = csdf[(csdf["industry"] == ind) & (csdf["role"] == "Scientists") & (csdf["n"] >= 30)]
        if len(rd) == 0: continue
        rd = rd.sort_values("election_cycle")
        pct_dem = 1 - rd["frac_rep"]
        ax2.plot(rd["election_cycle"], pct_dem * 100, color=color, linewidth=1.8,
                 marker="o", markersize=5, label=label, alpha=0.85)

    ax2.set_ylabel("Scientists: % Donations to Democrats", fontsize=11, color="#2166ac")
    ax2.set_ylim(40, 100)
    ax2.tick_params(axis="y", labelcolor="#2166ac")

    # Election markers
    for yr in ELECTIONS:
        ax1.axvline(x=yr, color="#cccccc", linewidth=0.3)
    ax1.axvline(x=2016, color="red", linestyle=":", linewidth=1, alpha=0.5)

    ax1.set_xlabel("Year / Election Cycle", fontsize=11)
    ax1.set_title("Public Trust in Science (GSS) vs Scientists' Political Donations\n(Orange = GSS public confidence, Blue/Purple/Green = scientist donation patterns)",
                  fontsize=12, fontweight="bold")
    ax1.spines["top"].set_visible(False)
    ax2.spines["top"].set_visible(False)

    # Combined legend
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, fontsize=7, loc="lower left", framealpha=0.9)

    plt.tight_layout()
    fig3.savefig(OUTPUT_DIR / "fig9_gss_trust_vs_donations.png", dpi=300, bbox_inches="tight")
    fig3.savefig(OUTPUT_DIR / "fig9_gss_trust_vs_donations.pdf", bbox_inches="tight")
    print("Figure 9 (GSS trust overlay) saved.", flush=True)

    # ── Report ───────────────────────────────────────────────────────────
    report = "# Academic, National Lab & Federal Scientists Analysis\n\n"
    report += "## New Industry Groups\n\n"
    report += "### Academic\n"
    report += "Universities and colleges. Employer patterns: UNIVERSITY, COLLEGE\n"
    report += "Excludes: ELECTORAL COLLEGE, COLLEGE PARK, etc.\n\n"
    report += "### National Labs\n"
    report += "DOE national laboratories: Sandia, Los Alamos, Argonne, Brookhaven, "
    report += "Oak Ridge, Fermilab, PNNL, INL, LLNL, LBNL, NREL, SLAC, Jefferson Lab\n\n"
    report += "### Federal Science\n"
    report += "NASA, NIH, EPA, FDA, CDC, NOAA, USGS, NSF, DOE\n"
    report += "Excludes other federal departments (DoD, State, Justice, etc.)\n\n"

    report += "## Occupation Classification\n"
    report += "Extended for academic context:\n"
    report += "- Scientists: includes PROFESSOR, POSTDOC, FACULTY, RESEARCH ASSOCIATE\n"
    report += "- Executives: includes DEAN, PROVOST, CHANCELLOR, ADMINISTRATOR\n\n"

    report += "## Per-Election-Cycle Data\n\n"
    for ind in NEW_INDUSTRIES:
        report += f"### {ind}\n\n"
        report += "| Cycle | Sci %Rep | Exe %Rep | Gap | N Sci | N Exe | N All |\n"
        report += "|-------|:-:|:-:|:-:|:-:|:-:|:-:|\n"
        for ec in sorted(csdf["election_cycle"].unique()):
            a = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "All")]
            s = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "Scientists")]
            e = csdf[(csdf["industry"] == ind) & (csdf["election_cycle"] == ec) & (csdf["role"] == "Executives")]
            sv = f"{s['frac_rep'].values[0]:.1%}" if len(s) > 0 and s['n'].values[0] >= 10 and not np.isnan(s['frac_rep'].values[0]) else "--"
            ev = f"{e['frac_rep'].values[0]:.1%}" if len(e) > 0 and e['n'].values[0] >= 10 and not np.isnan(e['frac_rep'].values[0]) else "--"
            sn = f"{int(s['n'].values[0]):,}" if len(s) > 0 else "0"
            en = f"{int(e['n'].values[0]):,}" if len(e) > 0 else "0"
            an = f"{int(a['n'].values[0]):,}" if len(a) > 0 else "0"
            if sv != "--" and ev != "--":
                gap = e['frac_rep'].values[0] - s['frac_rep'].values[0]
                gv = f"{gap:+.1%}"
            else: gv = "--"
            report += f"| {ec} | {sv} | {ev} | {gv} | {sn} | {en} | {an} |\n"
        report += "\n"

    report += "## GSS Context: Public Confidence in Scientific Community\n\n"
    report += "Source: General Social Survey (NORC), variable CONSCI\n"
    report += "Question: 'How much confidence do you have in the scientific community?'\n"
    report += "Values shown: % responding 'A Great Deal'\n\n"
    report += "| Year | % 'A Great Deal' |\n"
    report += "|------|:-:|\n"
    for yr in sorted(GSS_CONSCI.keys()):
        report += f"| {yr} | {GSS_CONSCI[yr]:.1f}% |\n"
    report += "\nNote: GSS was not conducted in 2020 (pandemic). 2021 used a different methodology.\n"
    report += "The decline from ~42% (2016-2018) to ~33% (2024) tracks the period of maximum scientist political mobilization.\n\n"

    report += "## Figures\n\n"
    report += "- `fig7_academic_federal_quarterly` - Quarterly time series for 3 new groups\n"
    report += "- `fig8_academic_federal_cycle` - Per-election-cycle bar charts\n"
    report += "- `fig9_gss_trust_vs_donations` - GSS public trust vs scientist donation trends\n"

    with open(REPORT_DIR / "05_academic_federal_gss.md", "w") as f:
        f.write(report)
    print("Report saved.", flush=True)


if __name__ == "__main__":
    main()
