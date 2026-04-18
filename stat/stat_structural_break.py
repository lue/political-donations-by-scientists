"""Script 3: Structural break test around 2016.

- Event study plot (year-specific gap coefficients relative to 2015)
- Chow test comparing scientist vs executive break at 2016
- Unknown breakpoint search (sup-Wald)
"""

import pandas as pd
import numpy as np
import statsmodels.api as sm
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "output"
REPORT = Path(__file__).resolve().parent.parent / "reports"

CORE_INDUSTRIES = ["Oil/Energy", "Tech", "Finance", "Defense", "Pharma", "Automotive"]
MIN_N = 30


def chow_test(y, X, break_idx):
    """Chow test for structural break at break_idx."""
    n = len(y)
    k = X.shape[1]
    # Full model
    full = sm.OLS(y, X).fit()
    rss_full = full.ssr
    # Split
    y1, X1 = y[:break_idx], X[:break_idx]
    y2, X2 = y[break_idx:], X[break_idx:]
    if len(y1) < k + 1 or len(y2) < k + 1:
        return np.nan, np.nan
    r1 = sm.OLS(y1, X1).fit()
    r2 = sm.OLS(y2, X2).fit()
    rss_split = r1.ssr + r2.ssr
    # F statistic
    F = ((rss_full - rss_split) / k) / (rss_split / (n - 2*k))
    from scipy import stats as scipy_stats
    p = 1 - scipy_stats.f.cdf(F, k, n - 2*k)
    return F, p


def main():
    gdf = pd.read_csv(OUTPUT / "gap_with_ci.csv")
    sdf = pd.read_csv(OUTPUT / "yearly_all_industries_stats.csv")

    print("="*60, flush=True)
    print("STRUCTURAL BREAK ANALYSIS", flush=True)
    print("="*60, flush=True)

    # ── Analysis A: Event study ──────────────────────────────────────────
    # For each industry, compute gap relative to 2015 baseline
    # Model: gap_{i,t} = alpha_i + sum_k beta_k * 1(year=k) + eps
    # where k != 2015 (reference year)
    print("\n--- Event Study ---", flush=True)

    ref_year = 2015
    all_years = sorted(gdf["year"].unique())
    event_years = [y for y in all_years if y != ref_year]

    event_results = []
    for ind in CORE_INDUSTRIES:
        ig = gdf[(gdf["industry"] == ind) & (gdf["gap_se"] > 0)].sort_values("year")
        if len(ig) < 5:
            continue
        # Simple: just use the gap with its SE, relative to 2015 gap
        ref = ig[ig["year"] == ref_year]
        if len(ref) == 0:
            continue
        ref_gap = ref.iloc[0]["gap"]
        for _, r in ig.iterrows():
            event_results.append({
                "industry": ind,
                "year": int(r["year"]),
                "gap_rel": r["gap"] - ref_gap,
                "gap_se": r["gap_se"],
            })

    edf = pd.DataFrame(event_results)

    # Average across industries (pooled event study)
    pooled = edf.groupby("year").agg(
        gap_rel_mean=("gap_rel", "mean"),
        gap_rel_se=("gap_rel", lambda x: np.sqrt(np.mean(x**2) / len(x))),  # SE of mean
        n_ind=("industry", "count"),
    ).reset_index()

    # Plot
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 6))

    # Left: per-industry event study
    for ind in CORE_INDUSTRIES:
        rd = edf[edf["industry"] == ind].sort_values("year")
        ax1.plot(rd["year"], rd["gap_rel"], marker=".", markersize=4, linewidth=1.2, label=ind, alpha=0.7)
    ax1.axhline(y=0, color="gray", linestyle="--", linewidth=0.8)
    ax1.axvline(x=2015.5, color="red", linestyle=":", linewidth=1.5, alpha=0.6)
    ax1.set_xlabel("Year", fontsize=11)
    ax1.set_ylabel("Gap change relative to 2015 (pp)", fontsize=11)
    ax1.set_title("Per-Industry Event Study", fontsize=12, fontweight="bold")
    ax1.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax1.legend(fontsize=7)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(axis="y", alpha=0.2)

    # Right: pooled event study with CI
    ax2.plot(pooled["year"], pooled["gap_rel_mean"], color="#333333", linewidth=2, marker="o", markersize=5)
    ax2.fill_between(pooled["year"],
                     pooled["gap_rel_mean"] - 1.96 * pooled["gap_rel_se"],
                     pooled["gap_rel_mean"] + 1.96 * pooled["gap_rel_se"],
                     color="#333333", alpha=0.15)
    ax2.axhline(y=0, color="gray", linestyle="--", linewidth=0.8)
    ax2.axvline(x=2015.5, color="red", linestyle=":", linewidth=1.5, alpha=0.6)
    ax2.set_xlabel("Year", fontsize=11)
    ax2.set_ylabel("Avg gap change relative to 2015 (pp)", fontsize=11)
    ax2.set_title("Pooled Event Study (avg across 6 industries)", fontsize=12, fontweight="bold")
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.grid(axis="y", alpha=0.2)

    fig.suptitle("Event Study: Gap Change Relative to 2015 Baseline\n(Pre-2016 should be flat if 2016 is the true break)",
                 fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    fig.savefig(OUTPUT / "stat_event_study.png", dpi=300, bbox_inches="tight")
    fig.savefig(OUTPUT / "stat_event_study.pdf", bbox_inches="tight")
    print("Event study figure saved.", flush=True)

    # ── Analysis B: Chow break test ──────────────────────────────────────
    print("\n--- Chow Test (break at 2016) ---", flush=True)

    chow_results = []
    for ind in CORE_INDUSTRIES:
        for role in ["Scientists", "Executives"]:
            rd = sdf[(sdf["industry"] == ind) & (sdf["role"] == role) & (sdf["n"] >= MIN_N)]
            rd = rd.sort_values("year")
            if len(rd) < 8:
                continue
            y = rd["frac_rep"].values
            X = sm.add_constant(rd["year"].values.astype(float))
            # Find break point index
            break_idx = np.searchsorted(rd["year"].values, 2016)
            if break_idx < 3 or break_idx > len(rd) - 3:
                continue
            F, p = chow_test(y, X, break_idx)
            chow_results.append({
                "industry": ind, "role": role, "F": F, "p": p,
                "significant": p < 0.05 if not np.isnan(p) else False,
            })
            print(f"  {ind:15s} {role:12s}  F={F:.2f}  p={p:.4f}  {'*' if p < 0.05 else ''}", flush=True)

    cdf = pd.DataFrame(chow_results)

    # ── Analysis C: Unknown breakpoint search ────────────────────────────
    print("\n--- Unknown Breakpoint Search ---", flush=True)

    break_results = []
    for ind in CORE_INDUSTRIES:
        for role in ["Scientists", "Executives"]:
            rd = sdf[(sdf["industry"] == ind) & (sdf["role"] == role) & (sdf["n"] >= MIN_N)]
            rd = rd.sort_values("year")
            if len(rd) < 10:
                continue
            y = rd["frac_rep"].values
            X = sm.add_constant(rd["year"].values.astype(float))

            best_F, best_year = 0, None
            for test_idx in range(3, len(rd) - 3):
                F, p = chow_test(y, X, test_idx)
                if not np.isnan(F) and F > best_F:
                    best_F = F
                    best_year = rd["year"].values[test_idx]

            break_results.append({"industry": ind, "role": role, "best_break": best_year, "sup_F": best_F})
            print(f"  {ind:15s} {role:12s}  best break = {best_year}  (sup-F = {best_F:.2f})", flush=True)

    bdf = pd.DataFrame(break_results)

    # ── Report ───────────────────────────────────────────────────────────
    report = "# Statistical Analysis 3: Structural Break Tests\n\n"

    report += "## Event Study\n"
    report += "Gap change relative to 2015 baseline. Pre-2016 coefficients should be flat (parallel trends).\n"
    report += "Post-2016 coefficients should jump upward (gap widened).\n"
    report += "See `stat_event_study.png`.\n\n"

    report += "## Chow Test (break at 2016)\n\n"
    report += "Tests whether the slope and intercept of %Republican over time differ before vs after 2016.\n\n"
    report += "| Industry | Role | F-stat | p-value | Significant? |\n"
    report += "|----------|------|:-:|:-:|:-:|\n"
    for _, r in cdf.iterrows():
        sig = "**YES**" if r["significant"] else "no"
        report += f"| {r['industry']} | {r['role']} | {r['F']:.2f} | {r['p']:.4f} | {sig} |\n"

    report += "\n**Key finding**: If the break is significant for Scientists but not Executives, "
    report += "that's evidence of a role-specific structural change.\n\n"

    n_sci_sig = len(cdf[(cdf["role"] == "Scientists") & cdf["significant"]])
    n_exe_sig = len(cdf[(cdf["role"] == "Executives") & cdf["significant"]])
    report += f"- Scientists with significant break: {n_sci_sig}/{len(cdf[cdf['role']=='Scientists'])}\n"
    report += f"- Executives with significant break: {n_exe_sig}/{len(cdf[cdf['role']=='Executives'])}\n\n"

    report += "## Unknown Breakpoint Search\n\n"
    report += "Data-driven search for the year that maximizes the Chow F-statistic.\n\n"
    report += "| Industry | Scientists Break | Executives Break |\n"
    report += "|----------|:-:|:-:|\n"
    for ind in CORE_INDUSTRIES:
        sci = bdf[(bdf["industry"] == ind) & (bdf["role"] == "Scientists")]
        exe = bdf[(bdf["industry"] == ind) & (bdf["role"] == "Executives")]
        sb = int(sci["best_break"].values[0]) if len(sci) > 0 else "--"
        eb = int(exe["best_break"].values[0]) if len(exe) > 0 else "--"
        report += f"| {ind} | {sb} | {eb} |\n"

    report += "\n**Interpretation**: If the data-driven breakpoint for Scientists clusters around 2016-2017 "
    report += "across multiple industries, that confirms the a priori choice of 2016 is data-supported.\n"

    with open(REPORT / "08_stat_structural_break.md", "w") as f:
        f.write(report)
    print("\nReport saved.", flush=True)


if __name__ == "__main__":
    main()
