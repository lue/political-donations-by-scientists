"""Script 4: Robustness checks.

- Dollar-weighted vs count-weighted comparison (using aggregated stats)
- Average donation size by role-industry-year
- Intensive vs extensive margin decomposition
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "output"
REPORT = Path(__file__).resolve().parent.parent / "reports"
STATS = OUTPUT / "yearly_all_industries_stats.csv"

CORE_INDUSTRIES = ["Oil/Energy", "Tech", "Finance", "Defense", "Pharma", "Automotive"]
MIN_N = 30


def main():
    df = pd.read_csv(STATS)

    # ── Average donation size by role ────────────────────────────────────
    df["total_amt"] = df["rep_amt"] + df["dem_amt"]
    df["avg_donation"] = df["total_amt"] / df["n"].replace(0, np.nan)

    print("="*60, flush=True)
    print("AVERAGE DONATION SIZE BY ROLE (Core Industries, 2016-2024)", flush=True)
    print("="*60, flush=True)

    for ind in CORE_INDUSTRIES:
        idf = df[(df["industry"] == ind) & (df["year"] >= 2016)]
        for role in ["Scientists", "Executives", "All"]:
            rd = idf[idf["role"] == role]
            if len(rd) == 0: continue
            avg = rd["avg_donation"].mean()
            med = rd["avg_donation"].median()
            total = rd["total_amt"].sum()
            n = rd["n"].sum()
            print(f"  {ind:15s} {role:12s}  avg=${avg:,.0f}  total=${total:,.0f}  N={n:,}", flush=True)

    # ── Figure: Average donation size over time ──────────────────────────
    fig, axes = plt.subplots(2, 3, figsize=(18, 10), sharex=True)
    axes = axes.flatten()
    colors = {"Scientists": "#2166ac", "Executives": "#b2182b"}

    for idx, ind in enumerate(CORE_INDUSTRIES):
        ax = axes[idx]
        for role in ["Executives", "Scientists"]:
            rd = df[(df["industry"] == ind) & (df["role"] == role) & (df["n"] >= MIN_N)]
            rd = rd.sort_values("year")
            if len(rd) == 0: continue
            ax.plot(rd["year"], rd["avg_donation"], color=colors[role], linewidth=1.5,
                    label=role, alpha=0.85, marker=".", markersize=4)
        ax.axvline(x=2016, color="red", linestyle=":", linewidth=1, alpha=0.5)
        ax.set_title(ind, fontsize=12, fontweight="bold")
        ax.set_ylabel("Avg $/donation", fontsize=9)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.15)
        if idx == 0: ax.legend(fontsize=8)
        if idx >= 3: ax.tick_params(axis="x", rotation=45)

    fig.suptitle("Average Donation Size: Scientists vs Executives\n(Two-party dollars / number of donations)",
                 fontsize=14, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT / "stat_avg_donation_size.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT / "stat_avg_donation_size.pdf", bbox_inches="tight")
    print("\nAvg donation figure saved.", flush=True)

    # ── Donation volume over time (extensive margin) ─────────────────────
    fig2, axes2 = plt.subplots(2, 3, figsize=(18, 10), sharex=True)
    axes2 = axes2.flatten()

    for idx, ind in enumerate(CORE_INDUSTRIES):
        ax = axes2[idx]
        for role in ["Executives", "Scientists"]:
            rd = df[(df["industry"] == ind) & (df["role"] == role) & (df["n"] >= 5)]
            rd = rd.sort_values("year")
            if len(rd) == 0: continue
            ax.plot(rd["year"], rd["n"], color=colors[role], linewidth=1.5,
                    label=role, alpha=0.85, marker=".", markersize=4)
        ax.axvline(x=2016, color="red", linestyle=":", linewidth=1, alpha=0.5)
        ax.set_title(ind, fontsize=12, fontweight="bold")
        ax.set_ylabel("Number of donations", fontsize=9)
        ax.set_yscale("log")
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.15)
        if idx == 0: ax.legend(fontsize=8)
        if idx >= 3: ax.tick_params(axis="x", rotation=45)

    fig2.suptitle("Donation Count (Extensive Margin): Scientists vs Executives\n(Log scale)",
                  fontsize=14, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig2.savefig(OUTPUT / "stat_donation_count.png", dpi=300, bbox_inches="tight")
    fig2.savefig(OUTPUT / "stat_donation_count.pdf", bbox_inches="tight")
    print("Donation count figure saved.", flush=True)

    # ── Report ───────────────────────────────────────────────────────────
    report = "# Statistical Analysis 4: Robustness Checks\n\n"

    report += "## Average Donation Size\n\n"
    report += "If executives donate much larger amounts, the dollar-weighted %Republican "
    report += "could be driven by a few large donations rather than broad support.\n\n"
    report += "| Industry | Scientists Avg $ | Executives Avg $ | Ratio (Exe/Sci) |\n"
    report += "|----------|:-:|:-:|:-:|\n"

    for ind in CORE_INDUSTRIES:
        idf = df[(df["industry"] == ind) & (df["year"] >= 2016)]
        sci = idf[idf["role"] == "Scientists"]["avg_donation"].mean()
        exe = idf[idf["role"] == "Executives"]["avg_donation"].mean()
        ratio = exe / sci if sci > 0 else np.nan
        report += f"| {ind} | ${sci:,.0f} | ${exe:,.0f} | {ratio:.1f}x |\n"

    report += "\n**Interpretation**: If the ratio is large (>3x), the dollar-weighted metric "
    report += "overweights executive preferences. A count-based replication would help.\n\n"

    report += "## Extensive Margin (Donation Counts)\n\n"
    report += "The post-2016 explosion in donation counts is a major data feature. "
    report += "Online platforms (ActBlue, WinRed) dramatically lowered the barrier to donating, "
    report += "especially for small-dollar Democratic donors.\n\n"

    report += "| Industry | Year | Sci N | Exe N | Sci/Exe Ratio |\n"
    report += "|----------|------|:-:|:-:|:-:|\n"
    for ind in CORE_INDUSTRIES:
        for year in [2012, 2016, 2020, 2024]:
            sci = df[(df["industry"] == ind) & (df["year"] == year) & (df["role"] == "Scientists")]
            exe = df[(df["industry"] == ind) & (df["year"] == year) & (df["role"] == "Executives")]
            sn = int(sci["n"].values[0]) if len(sci) > 0 else 0
            en = int(exe["n"].values[0]) if len(exe) > 0 else 0
            ratio = sn / en if en > 0 else np.nan
            rs = f"{ratio:.1f}x" if not np.isnan(ratio) else "--"
            report += f"| {ind} | {year} | {sn:,} | {en:,} | {rs} |\n"

    report += "\n## Figures\n"
    report += "- `stat_avg_donation_size.png` - Average donation size over time\n"
    report += "- `stat_donation_count.png` - Number of donations over time (log scale)\n"

    with open(REPORT / "09_stat_robustness.md", "w") as f:
        f.write(report)
    print("Report saved.", flush=True)


if __name__ == "__main__":
    main()
