"""Script 1: Confidence intervals on every gap estimate.

Computes Wilson CIs for each year-industry-role cell, derives gap CIs,
flags significant gaps, and regenerates time-series figures with CI bands.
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
ALL_INDUSTRIES = ["Oil/Energy", "Tech", "Finance", "Defense", "Pharma", "Trump-Aligned",
                  "Musk Cos", "AI Companies", "Automotive", "Mining", "Consulting", "Media"]

MIN_N_FORMAL = 50   # for formal statistical tests
MIN_N_DISPLAY = 30  # for descriptive figures


def wilson_ci(p, n, z=1.96):
    """Wilson score interval for binomial proportion."""
    if n == 0 or np.isnan(p):
        return np.nan, np.nan, np.nan
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2*n)) / denom
    margin = z * np.sqrt((p*(1-p) + z**2/(4*n)) / n) / denom
    return centre, max(0, centre - margin), min(1, centre + margin)


def main():
    df = pd.read_csv(STATS)
    print(f"Loaded {len(df)} rows from stats CSV", flush=True)

    # ── Compute CIs for every cell ───────────────────────────────────────
    records = []
    for _, row in df.iterrows():
        p, n = row["frac_rep"], int(row["n"])
        centre, lo, hi = wilson_ci(p, n)
        se = (hi - lo) / (2 * 1.96) if not np.isnan(lo) else np.nan
        records.append({**row.to_dict(), "ci_centre": centre, "ci_lo": lo, "ci_hi": hi, "se": se})
    cdf = pd.DataFrame(records)

    # ── Compute gap + gap CI for Scientists vs Executives ────────────────
    gap_records = []
    for ind in ALL_INDUSTRIES:
        idf = cdf[cdf["industry"] == ind]
        for year in sorted(idf["year"].unique()):
            sci = idf[(idf["year"] == year) & (idf["role"] == "Scientists")]
            exe = idf[(idf["year"] == year) & (idf["role"] == "Executives")]
            if len(sci) == 0 or len(exe) == 0:
                continue
            s, e = sci.iloc[0], exe.iloc[0]
            sn, en = int(s["n"]), int(e["n"])
            sf, ef = s["frac_rep"], e["frac_rep"]
            if np.isnan(sf) or np.isnan(ef):
                continue
            gap = ef - sf
            # SE of difference of two independent proportions
            se_s = s["se"] if not np.isnan(s["se"]) else 0
            se_e = e["se"] if not np.isnan(e["se"]) else 0
            se_gap = np.sqrt(se_s**2 + se_e**2)
            gap_lo = gap - 1.96 * se_gap
            gap_hi = gap + 1.96 * se_gap
            sig = (gap_lo > 0) or (gap_hi < 0)  # CI excludes zero
            formal = (sn >= MIN_N_FORMAL) and (en >= MIN_N_FORMAL)
            gap_records.append({
                "industry": ind, "year": year,
                "sci_frac": sf, "exe_frac": ef,
                "sci_n": sn, "exe_n": en,
                "gap": gap, "gap_se": se_gap,
                "gap_ci_lo": gap_lo, "gap_ci_hi": gap_hi,
                "significant": sig,
                "formal_eligible": formal,
            })
    gdf = pd.DataFrame(gap_records)

    # Save enriched CSVs
    cdf.to_csv(OUTPUT / "stats_with_ci.csv", index=False)
    gdf.to_csv(OUTPUT / "gap_with_ci.csv", index=False)
    print(f"Saved stats_with_ci.csv ({len(cdf)} rows) and gap_with_ci.csv ({len(gdf)} rows)", flush=True)

    # ── Print significance summary ───────────────────────────────────────
    print("\n" + "="*80, flush=True)
    print("GAP SIGNIFICANCE SUMMARY (formal-eligible cells: N >= 50 for both roles)", flush=True)
    print("="*80, flush=True)
    formal = gdf[gdf["formal_eligible"]]
    for ind in ALL_INDUSTRIES:
        idata = formal[formal["industry"] == ind]
        if len(idata) == 0:
            print(f"  {ind}: no formal-eligible cells", flush=True)
            continue
        n_sig = idata["significant"].sum()
        n_total = len(idata)
        years_sig = sorted(idata[idata["significant"]]["year"].tolist())
        print(f"  {ind}: {n_sig}/{n_total} years significant. Years: {years_sig}", flush=True)

    # ── Figure: Core industries with CI bands ────────────────────────────
    fig, axes = plt.subplots(2, 3, figsize=(18, 10), sharex=True, sharey=True)
    axes = axes.flatten()
    colors = {"Scientists": "#2166ac", "Executives": "#b2182b", "All": "#333333"}

    for idx, ind in enumerate(CORE_INDUSTRIES):
        ax = axes[idx]
        for role in ["Executives", "Scientists"]:
            rd = cdf[(cdf["industry"] == ind) & (cdf["role"] == role) & (cdf["n"] >= MIN_N_DISPLAY)]
            if len(rd) == 0: continue
            rd = rd.sort_values("year")
            ax.plot(rd["year"], rd["frac_rep"], color=colors[role], linewidth=1.8,
                    label=role, alpha=0.9, marker=".", markersize=4)
            ax.fill_between(rd["year"], rd["ci_lo"], rd["ci_hi"],
                            color=colors[role], alpha=0.15)

        # Mark significant gap years
        ig = gdf[(gdf["industry"] == ind) & gdf["formal_eligible"] & gdf["significant"]]
        for _, r in ig.iterrows():
            ax.axvspan(r["year"]-0.3, r["year"]+0.3, color="gold", alpha=0.1)

        ax.axvline(x=2016, color="red", linestyle=":", linewidth=1, alpha=0.5)
        ax.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.6, alpha=0.4)
        ax.set_title(ind, fontsize=13, fontweight="bold")
        ax.set_ylim(0, 1)
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.15)
        if idx == 0: ax.legend(fontsize=8)
        if idx >= 3: ax.set_xlabel("Year", fontsize=11); ax.tick_params(axis="x", rotation=45)
        if idx % 3 == 0: ax.set_ylabel("% Republican (two-party $)", fontsize=10)

    fig.suptitle("Scientist vs Executive Donations with 95% Confidence Intervals\n(Core Industries, Full DB, Wilson Intervals | Yellow = Significant Gap)",
                 fontsize=14, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT / "stat_ci_core_industries.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT / "stat_ci_core_industries.pdf", bbox_inches="tight")
    print("CI figure saved.", flush=True)

    # ── Figure: Gap with CI bands ────────────────────────────────────────
    fig2, axes2 = plt.subplots(2, 3, figsize=(18, 10), sharex=True, sharey=True)
    axes2 = axes2.flatten()

    for idx, ind in enumerate(CORE_INDUSTRIES):
        ax = axes2[idx]
        ig = gdf[(gdf["industry"] == ind) & (gdf["gap_se"] > 0)]
        ig = ig.sort_values("year")
        # Color by formal eligibility
        formal_mask = ig["formal_eligible"]
        ax.plot(ig["year"], ig["gap"], color="#333333", linewidth=1.5, marker=".", markersize=4)
        ax.fill_between(ig["year"], ig["gap_ci_lo"], ig["gap_ci_hi"], color="#333333", alpha=0.15)
        # Mark significant
        sig = ig[ig["significant"] & ig["formal_eligible"]]
        ax.scatter(sig["year"], sig["gap"], color="red", s=30, zorder=5, label="p < 0.05")

        ax.axhline(y=0, color="gray", linestyle="--", linewidth=0.8)
        ax.axvline(x=2016, color="red", linestyle=":", linewidth=1, alpha=0.5)
        ax.set_title(ind, fontsize=13, fontweight="bold")
        ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", alpha=0.15)
        if idx == 0: ax.legend(fontsize=8)
        if idx >= 3: ax.set_xlabel("Year", fontsize=11); ax.tick_params(axis="x", rotation=45)
        if idx % 3 == 0: ax.set_ylabel("Exec - Scientist Gap (pp)", fontsize=10)

    fig2.suptitle("Executive - Scientist Gap with 95% CI\n(Core Industries | Red dots = statistically significant at p < 0.05)",
                  fontsize=14, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig2.savefig(OUTPUT / "stat_gap_ci.png", dpi=300, bbox_inches="tight")
    fig2.savefig(OUTPUT / "stat_gap_ci.pdf", bbox_inches="tight")
    print("Gap CI figure saved.", flush=True)

    # ── Report ───────────────────────────────────────────────────────────
    report = "# Statistical Analysis 1: Confidence Intervals\n\n"
    report += "## Method\n"
    report += "- Wilson score intervals computed for each year-industry-role cell\n"
    report += "- Gap SE derived as sqrt(SE_sci^2 + SE_exe^2)\n"
    report += "- Significance: 95% CI for gap excludes zero\n"
    report += f"- Formal eligibility threshold: N >= {MIN_N_FORMAL} for both roles\n"
    report += f"- Display threshold: N >= {MIN_N_DISPLAY}\n\n"

    report += "## Significance Summary\n\n"
    report += "| Industry | Eligible Years | Significant | % Significant | Avg Gap (sig years) |\n"
    report += "|----------|:-:|:-:|:-:|:-:|\n"
    for ind in ALL_INDUSTRIES:
        idata = gdf[(gdf["industry"] == ind) & gdf["formal_eligible"]]
        if len(idata) == 0:
            report += f"| {ind} | 0 | -- | -- | -- |\n"
            continue
        n_sig = idata["significant"].sum()
        n_total = len(idata)
        pct = 100 * n_sig / n_total
        avg_gap = idata[idata["significant"]]["gap"].mean() if n_sig > 0 else np.nan
        avg_s = f"{avg_gap:+.1%}" if not np.isnan(avg_gap) else "--"
        report += f"| {ind} | {n_total} | {n_sig} | {pct:.0f}% | {avg_s} |\n"

    report += "\n## Detailed Gap Table (Formal-Eligible Cells)\n\n"
    report += "| Industry | Year | Sci %Rep | Exe %Rep | Gap | 95% CI | Sig? | N Sci | N Exe |\n"
    report += "|----------|------|:-:|:-:|:-:|:-:|:-:|:-:|:-:|\n"
    for _, r in gdf[gdf["formal_eligible"]].sort_values(["industry", "year"]).iterrows():
        sig_mark = "**YES**" if r["significant"] else "no"
        report += (f"| {r['industry']} | {int(r['year'])} | {r['sci_frac']:.1%} | {r['exe_frac']:.1%} | "
                   f"{r['gap']:+.1%} | [{r['gap_ci_lo']:+.1%}, {r['gap_ci_hi']:+.1%}] | "
                   f"{sig_mark} | {int(r['sci_n'])} | {int(r['exe_n'])} |\n")

    with open(REPORT / "06_stat_confidence_intervals.md", "w") as f:
        f.write(report)
    print("Report saved.", flush=True)


if __name__ == "__main__":
    main()
