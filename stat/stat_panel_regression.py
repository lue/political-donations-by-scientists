"""Script 2: Panel regression framework.

Formalizes the core claim in a regression: scientists donate more Democratic than
executives, and this gap grew after 2016. Tests with industry and year fixed effects.
"""

import pandas as pd
import numpy as np
import statsmodels.api as sm
import statsmodels.formula.api as smf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent.parent / "output"
REPORT = Path(__file__).resolve().parent.parent / "reports"
STATS = OUTPUT / "yearly_all_industries_stats.csv"

CORE_INDUSTRIES = ["Oil/Energy", "Tech", "Finance", "Defense", "Pharma", "Automotive"]
MIN_N = 50


def main():
    df = pd.read_csv(STATS)

    # ── Build panel dataset: restrict to Sci/Exe, core industries, N >= MIN_N ──
    panel = df[(df["role"].isin(["Scientists", "Executives"])) &
               (df["industry"].isin(CORE_INDUSTRIES)) &
               (df["n"] >= MIN_N)].copy()

    panel["scientist"] = (panel["role"] == "Scientists").astype(int)
    panel["post2016"] = (panel["year"] >= 2017).astype(int)
    panel["sci_x_post"] = panel["scientist"] * panel["post2016"]
    panel["year_c"] = panel["year"] - 2015  # centered for trend

    # Industry lean: average executive frac_rep across all years
    exe_lean = panel[panel["role"] == "Executives"].groupby("industry")["frac_rep"].mean()
    panel["industry_lean"] = panel["industry"].map(exe_lean)
    panel["sci_x_lean"] = panel["scientist"] * panel["industry_lean"]
    panel["sci_x_post_x_lean"] = panel["sci_x_post"] * panel["industry_lean"]
    panel["sci_x_year"] = panel["scientist"] * panel["year_c"]

    print(f"Panel: {len(panel)} observations, {panel['industry'].nunique()} industries, "
          f"{panel['year'].nunique()} years", flush=True)

    results = {}

    # ── Model 1: Baseline DiD (no fixed effects) ────────────────────────
    m1 = smf.wls("frac_rep ~ scientist + post2016 + sci_x_post", data=panel, weights=panel["n"]).fit()
    results["M1_baseline"] = m1
    print("\n" + "="*60, flush=True)
    print("MODEL 1: Baseline DiD (no FE)", flush=True)
    print("="*60, flush=True)
    print(m1.summary2().tables[1].to_string(), flush=True)

    # ── Model 2: With industry fixed effects ─────────────────────────────
    m2 = smf.wls("frac_rep ~ scientist + post2016 + sci_x_post + C(industry)", data=panel, weights=panel["n"]).fit()
    results["M2_industry_fe"] = m2
    print("\n" + "="*60, flush=True)
    print("MODEL 2: With industry FE", flush=True)
    print("="*60, flush=True)
    # Print only key coefficients
    for var in ["Intercept", "scientist", "post2016", "sci_x_post"]:
        if var in m2.params:
            print(f"  {var:20s}  coef={m2.params[var]:+.4f}  se={m2.bse[var]:.4f}  p={m2.pvalues[var]:.4f}", flush=True)

    # ── Model 3: With industry + year fixed effects ──────────────────────
    m3 = smf.wls("frac_rep ~ scientist + sci_x_post + C(industry) + C(year)", data=panel, weights=panel["n"]).fit()
    results["M3_full_fe"] = m3
    print("\n" + "="*60, flush=True)
    print("MODEL 3: Industry + Year FE", flush=True)
    print("="*60, flush=True)
    for var in ["scientist", "sci_x_post"]:
        if var in m3.params:
            print(f"  {var:20s}  coef={m3.params[var]:+.4f}  se={m3.bse[var]:.4f}  p={m3.pvalues[var]:.4f}", flush=True)

    # ── Model 4: Continuous trend interaction ────────────────────────────
    m4 = smf.wls("frac_rep ~ scientist + year_c + sci_x_year + C(industry)", data=panel, weights=panel["n"]).fit()
    results["M4_trend"] = m4
    print("\n" + "="*60, flush=True)
    print("MODEL 4: Annual trend interaction", flush=True)
    print("="*60, flush=True)
    for var in ["scientist", "year_c", "sci_x_year"]:
        if var in m4.params:
            print(f"  {var:20s}  coef={m4.params[var]:+.4f}  se={m4.bse[var]:.4f}  p={m4.pvalues[var]:.4f}", flush=True)

    # ── Model 5: Triple interaction with industry lean ───────────────────
    m5 = smf.wls("frac_rep ~ scientist + post2016 + sci_x_post + sci_x_lean + sci_x_post_x_lean + C(year)",
                  data=panel, weights=panel["n"]).fit()
    results["M5_triple"] = m5
    print("\n" + "="*60, flush=True)
    print("MODEL 5: Triple interaction (industry lean)", flush=True)
    print("="*60, flush=True)
    for var in ["scientist", "sci_x_post", "sci_x_lean", "sci_x_post_x_lean"]:
        if var in m5.params:
            print(f"  {var:20s}  coef={m5.params[var]:+.4f}  se={m5.bse[var]:.4f}  p={m5.pvalues[var]:.4f}", flush=True)

    # ── Build regression table for report ────────────────────────────────
    key_vars = ["scientist", "post2016", "sci_x_post", "year_c", "sci_x_year",
                "sci_x_lean", "sci_x_post_x_lean"]
    model_names = ["M1: Baseline", "M2: Industry FE", "M3: Ind+Year FE",
                   "M4: Trend", "M5: Triple"]
    models = [m1, m2, m3, m4, m5]

    report = "# Statistical Analysis 2: Panel Regression\n\n"
    report += "## Setup\n"
    report += f"- Unit of observation: industry-year-role cell\n"
    report += f"- Sample: {len(panel)} observations from {panel['industry'].nunique()} core industries\n"
    report += f"- Years: {panel['year'].min()}-{panel['year'].max()}\n"
    report += f"- Minimum N per cell: {MIN_N}\n"
    report += f"- Weights: number of donations (WLS)\n\n"

    report += "## Key Variables\n"
    report += "- `scientist`: 1 if Scientists/Engineers, 0 if Executives\n"
    report += "- `post2016`: 1 if year >= 2017\n"
    report += "- `sci_x_post`: interaction (the DiD estimate: did the gap widen after 2016?)\n"
    report += "- `year_c`: year centered at 2015\n"
    report += "- `sci_x_year`: annual divergence rate\n"
    report += "- `industry_lean`: avg executive %Rep (industry political orientation)\n"
    report += "- `sci_x_post_x_lean`: triple interaction (did the gap grow more in R-leaning industries?)\n\n"

    report += "## Regression Table\n\n"
    header = "| Variable |"
    for mn in model_names:
        header += f" {mn} |"
    report += header + "\n"
    report += "|" + "---|" * (len(model_names) + 1) + "\n"

    for var in key_vars:
        row = f"| `{var}` |"
        for m in models:
            if var in m.params:
                coef = m.params[var]
                se = m.bse[var]
                p = m.pvalues[var]
                stars = "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else ""
                row += f" {coef:+.4f}{stars} ({se:.4f}) |"
            else:
                row += " -- |"
        report += row + "\n"

    # Add N, R2
    report += f"| N |"
    for m in models:
        report += f" {int(m.nobs)} |"
    report += "\n"
    report += f"| R-squared |"
    for m in models:
        report += f" {m.rsquared:.3f} |"
    report += "\n"
    report += f"| Industry FE |"
    for i, m in enumerate(models):
        report += " Yes |" if i >= 1 else " No |"
    report += "\n"
    report += f"| Year FE |"
    for i, m in enumerate(models):
        report += " Yes |" if i in [2, 4] else " No |"
    report += "\n"

    report += "\n*Significance: \\*p<0.05, \\*\\*p<0.01, \\*\\*\\*p<0.001*\n\n"

    # Interpretation
    report += "## Key Results\n\n"
    b3 = m3.params.get("sci_x_post", np.nan)
    p3 = m3.pvalues.get("sci_x_post", np.nan)
    report += f"1. **Headline (Model 3)**: After controlling for industry and year fixed effects, "
    report += f"the scientist-executive gap widened by **{b3:+.1%}** after 2016 (p = {p3:.4f}).\n\n"

    b1_sci = m3.params.get("scientist", np.nan)
    p1_sci = m3.pvalues.get("scientist", np.nan)
    report += f"2. **Baseline gap**: Scientists are **{b1_sci:+.1%}** more Democratic than executives "
    report += f"in the pre-2016 period (p = {p1_sci:.4f}).\n\n"

    b_trend = m4.params.get("sci_x_year", np.nan)
    p_trend = m4.pvalues.get("sci_x_year", np.nan)
    report += f"3. **Annual divergence (Model 4)**: The gap widens by **{b_trend:+.2%} per year** "
    report += f"(p = {p_trend:.4f}).\n\n"

    b_triple = m5.params.get("sci_x_post_x_lean", np.nan)
    p_triple = m5.pvalues.get("sci_x_post_x_lean", np.nan)
    report += f"4. **Triple interaction (Model 5)**: The post-2016 gap widening is "
    if p_triple < 0.05:
        report += f"**significantly larger in Republican-leaning industries** (coef = {b_triple:+.4f}, p = {p_triple:.4f}).\n\n"
    else:
        report += f"not significantly different by industry lean (coef = {b_triple:+.4f}, p = {p_triple:.4f}).\n\n"

    with open(REPORT / "07_stat_panel_regression.md", "w") as f:
        f.write(report)
    print("\nReport saved.", flush=True)


if __name__ == "__main__":
    main()
