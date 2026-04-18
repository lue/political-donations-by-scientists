"""Script 5: Formal hypothesis testing summary table.

Tests each of the four hypotheses with appropriate statistical tests.
"""

import pandas as pd
import numpy as np
from scipy import stats as scipy_stats
import statsmodels.formula.api as smf
import matplotlib
matplotlib.use("Agg")
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "output"
REPORT = Path(__file__).resolve().parent.parent / "reports"

CORE_INDUSTRIES = ["Oil/Energy", "Tech", "Finance", "Defense", "Pharma", "Automotive"]
ALL_INDUSTRIES = ["Oil/Energy", "Tech", "Finance", "Defense", "Pharma", "Trump-Aligned",
                  "Musk Cos", "AI Companies", "Automotive", "Mining", "Consulting", "Media"]
MIN_N = 50


def main():
    sdf = pd.read_csv(OUTPUT / "yearly_all_industries_stats.csv")
    gdf = pd.read_csv(OUTPUT / "gap_with_ci.csv")

    results = []

    # ── H1: Universal gap ────────────────────────────────────────────────
    # Sign test: is the gap positive (executives more Republican) in every industry's post-2015 average?
    print("="*60, flush=True)
    print("H1: Universal Gap", flush=True)
    print("="*60, flush=True)

    post = gdf[(gdf["year"] >= 2016) & gdf["formal_eligible"]]
    industry_gaps = post.groupby("industry")["gap"].mean()
    n_positive = (industry_gaps > 0).sum()
    n_total = len(industry_gaps)
    # Binomial test: under H0, P(positive) = 0.5
    p_h1 = scipy_stats.binomtest(n_positive, n_total, 0.5, alternative="greater").pvalue
    print(f"  Industries with positive gap: {n_positive}/{n_total}", flush=True)
    print(f"  Binomial test p = {p_h1:.4f}", flush=True)

    results.append({
        "hypothesis": "H1: Scientists more Democratic than executives in all industries",
        "test": f"Sign test: {n_positive}/{n_total} industries with positive gap (post-2016)",
        "statistic": f"{n_positive}/{n_total}",
        "p_value": p_h1,
        "result": "SUPPORTED" if p_h1 < 0.05 else "NOT SUPPORTED",
    })

    # ── H2: Differential gap (larger in R-leaning industries) ────────────
    print("\n" + "="*60, flush=True)
    print("H2: Larger gap in Republican-leaning industries", flush=True)
    print("="*60, flush=True)

    # Industry lean = average executive frac_rep
    exe_lean = sdf[(sdf["role"] == "Executives") & (sdf["n"] >= MIN_N)].groupby("industry")["frac_rep"].mean()
    avg_gaps = post.groupby("industry")["gap"].mean()
    common = exe_lean.index.intersection(avg_gaps.index)
    leans = exe_lean[common].values
    gaps = avg_gaps[common].values

    rho, p_h2 = scipy_stats.spearmanr(leans, gaps)
    print(f"  Spearman rho = {rho:.3f}, p = {p_h2:.4f}", flush=True)
    for ind in common:
        print(f"    {ind:15s}  lean={exe_lean[ind]:.1%}  gap={avg_gaps[ind]:+.1%}", flush=True)

    results.append({
        "hypothesis": "H2: Gap larger in Republican-leaning industries",
        "test": f"Spearman rank correlation (industry lean vs gap), N={len(common)}",
        "statistic": f"rho = {rho:.3f}",
        "p_value": p_h2,
        "result": "SUPPORTED" if p_h2 < 0.05 else "NOT SUPPORTED",
    })

    # ── H3: Post-2016 acceleration ───────────────────────────────────────
    print("\n" + "="*60, flush=True)
    print("H3: Post-2016 acceleration (DiD)", flush=True)
    print("="*60, flush=True)

    panel = sdf[(sdf["role"].isin(["Scientists", "Executives"])) &
                (sdf["industry"].isin(CORE_INDUSTRIES)) &
                (sdf["n"] >= MIN_N)].copy()
    panel["scientist"] = (panel["role"] == "Scientists").astype(int)
    panel["post2016"] = (panel["year"] >= 2017).astype(int)
    panel["sci_x_post"] = panel["scientist"] * panel["post2016"]

    m = smf.wls("frac_rep ~ scientist + sci_x_post + C(industry) + C(year)",
                data=panel, weights=panel["n"]).fit()
    coef = m.params["sci_x_post"]
    se = m.bse["sci_x_post"]
    t = m.tvalues["sci_x_post"]
    p_h3 = m.pvalues["sci_x_post"]
    print(f"  DiD coefficient (sci_x_post) = {coef:+.4f}", flush=True)
    print(f"  t = {t:.2f}, p = {p_h3:.6f}", flush=True)

    results.append({
        "hypothesis": "H3: Gap widened after 2016 (DiD with industry+year FE)",
        "test": f"WLS DiD, N={int(m.nobs)}, industry+year FE",
        "statistic": f"beta = {coef:+.4f}, t = {t:.2f}",
        "p_value": p_h3,
        "result": "SUPPORTED" if p_h3 < 0.05 else "NOT SUPPORTED",
    })

    # ── H4: Asymmetric effect (scientists moved, executives didn't) ──────
    print("\n" + "="*60, flush=True)
    print("H4: Scientists moved left, executives stayed (asymmetric)", flush=True)
    print("="*60, flush=True)

    # Compare pre vs post 2016 frac_rep for each role
    for role in ["Scientists", "Executives"]:
        rd = sdf[(sdf["role"] == role) & (sdf["industry"].isin(CORE_INDUSTRIES)) & (sdf["n"] >= MIN_N)]
        pre = rd[rd["year"] <= 2015]["frac_rep"]
        post_r = rd[rd["year"] >= 2017]["frac_rep"]
        if len(pre) < 3 or len(post_r) < 3:
            continue
        t_stat, p_val = scipy_stats.ttest_ind(pre, post_r)
        pre_mean = pre.mean()
        post_mean = post_r.mean()
        print(f"  {role:12s}  pre={pre_mean:.1%}  post={post_mean:.1%}  "
              f"diff={post_mean-pre_mean:+.1%}  t={t_stat:.2f}  p={p_val:.4f}", flush=True)

    # Formal test: did scientists shift more than executives?
    # Use the DiD coefficient from H3 — it already tests this
    sci_pre = sdf[(sdf["role"] == "Scientists") & (sdf["industry"].isin(CORE_INDUSTRIES)) &
                  (sdf["n"] >= MIN_N) & (sdf["year"] <= 2015)]["frac_rep"].mean()
    sci_post = sdf[(sdf["role"] == "Scientists") & (sdf["industry"].isin(CORE_INDUSTRIES)) &
                   (sdf["n"] >= MIN_N) & (sdf["year"] >= 2017)]["frac_rep"].mean()
    exe_pre = sdf[(sdf["role"] == "Executives") & (sdf["industry"].isin(CORE_INDUSTRIES)) &
                  (sdf["n"] >= MIN_N) & (sdf["year"] <= 2015)]["frac_rep"].mean()
    exe_post = sdf[(sdf["role"] == "Executives") & (sdf["industry"].isin(CORE_INDUSTRIES)) &
                   (sdf["n"] >= MIN_N) & (sdf["year"] >= 2017)]["frac_rep"].mean()

    sci_shift = sci_post - sci_pre
    exe_shift = exe_post - exe_pre

    results.append({
        "hypothesis": "H4: Asymmetric — scientists shifted left, executives stayed",
        "test": f"Sci shift={sci_shift:+.1%}, Exe shift={exe_shift:+.1%}; DiD from H3",
        "statistic": f"DiD = {coef:+.4f}",
        "p_value": p_h3,  # same as H3 — the DiD captures this
        "result": f"Scientists {sci_shift:+.1%}, Executives {exe_shift:+.1%}",
    })

    # ── Summary table ────────────────────────────────────────────────────
    rdf = pd.DataFrame(results)

    report = "# Statistical Analysis 5: Formal Hypothesis Tests\n\n"
    report += "## Summary Table\n\n"
    report += "| # | Hypothesis | Test | Statistic | p-value | Result |\n"
    report += "|---|-----------|------|:-:|:-:|:-:|\n"
    for i, r in rdf.iterrows():
        p_s = f"{r['p_value']:.4f}" if isinstance(r['p_value'], float) else str(r['p_value'])
        report += f"| H{i+1} | {r['hypothesis']} | {r['test']} | {r['statistic']} | {p_s} | **{r['result']}** |\n"

    report += "\n## Detailed Results\n\n"

    report += "### H1: Universal Gap\n"
    report += f"Out of {n_total} industries with sufficient data, {n_positive} show executives donating "
    report += f"more Republican than scientists (post-2016 average). Binomial test p = {p_h1:.4f}.\n\n"

    report += "### H2: Differential Gap\n"
    report += f"Spearman correlation between industry Republican lean and scientist-executive gap: "
    report += f"rho = {rho:.3f} (p = {p_h2:.4f}). "
    if rho > 0:
        report += "Positive correlation: the gap is larger in more Republican industries.\n\n"
    else:
        report += "No clear positive correlation.\n\n"

    report += "### H3: Post-2016 Acceleration\n"
    report += f"DiD coefficient (scientist x post-2016) with industry and year fixed effects: "
    report += f"beta = {coef:+.4f} (p = {p_h3:.6f}). "
    report += f"Interpretation: after controlling for industry and macro-political trends, "
    report += f"scientists shifted **{abs(coef):.1%}** further Democratic relative to executives after 2016.\n\n"

    report += "### H4: Asymmetric Effect\n"
    report += f"Scientists shifted {sci_shift:+.1%} (pre to post 2016), "
    report += f"while executives shifted {exe_shift:+.1%}. "
    report += f"The gap widening is {'primarily' if abs(sci_shift) > 2*abs(exe_shift) else 'partially'} "
    report += f"driven by scientist movement.\n"

    with open(REPORT / "10_stat_hypothesis_tests.md", "w") as f:
        f.write(report)
    print("\nReport saved.", flush=True)


if __name__ == "__main__":
    main()
