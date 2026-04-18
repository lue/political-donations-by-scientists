"""Analyze oil company donations and produce Figure 3-style visualization.

Reads output/oil_donations.parquet, computes Republican donation fraction
by cycle and role, and produces a two-panel matplotlib figure.
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
from config import OUTPUT_DIR


def compute_fractions(df):
    """Compute fraction of donations going to Republicans per cycle and role group.

    Returns a DataFrame with columns: cycle, group, frac_republican,
    rep_amount, dem_amount, other_amount, total_amount, n_donations.
    """
    results = []

    for group_name, group_filter in [
        ("All employees", None),
        ("Scientists/Engineers", "scientist"),
        ("Executives", "executive"),
    ]:
        if group_filter is not None:
            subset = df[df["role"] == group_filter]
        else:
            subset = df

        for cycle in sorted(df["cycle"].unique()):
            cycle_data = subset[subset["cycle"] == cycle]
            if len(cycle_data) == 0:
                continue

            rep_amt = cycle_data.loc[cycle_data["party"] == "republican", "transaction_amt"].sum()
            dem_amt = cycle_data.loc[cycle_data["party"] == "democrat", "transaction_amt"].sum()
            other_amt = cycle_data.loc[cycle_data["party"] == "other", "transaction_amt"].sum()
            total = rep_amt + dem_amt + other_amt

            two_party_total = rep_amt + dem_amt
            frac_rep = rep_amt / two_party_total if two_party_total > 0 else np.nan

            results.append({
                "cycle": cycle,
                "group": group_name,
                "frac_republican": frac_rep,
                "rep_amount": rep_amt,
                "dem_amount": dem_amt,
                "other_amount": other_amt,
                "total_amount": total,
                "n_donations": len(cycle_data),
            })

    return pd.DataFrame(results)


def plot_figure(stats_df):
    """Create a two-panel figure: donation fraction + volume."""
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(12, 8),
        gridspec_kw={"height_ratios": [3, 1]},
        sharex=True,
    )

    # ── Top panel: Fraction of donations to Republicans ──────────────────
    colors = {
        "All employees": "#333333",
        "Scientists/Engineers": "#2166ac",
        "Executives": "#b2182b",
    }
    markers = {
        "All employees": "o",
        "Scientists/Engineers": "s",
        "Executives": "^",
    }

    for group_name in ["All employees", "Scientists/Engineers", "Executives"]:
        gdata = stats_df[stats_df["group"] == group_name]
        if len(gdata) == 0:
            continue
        ax1.plot(
            gdata["cycle"], gdata["frac_republican"],
            color=colors[group_name],
            marker=markers[group_name],
            markersize=6,
            linewidth=2,
            label=group_name,
        )

    ax1.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.8, alpha=0.5)
    ax1.set_ylabel("Fraction of donations to Republicans", fontsize=12)
    ax1.set_ylim(0, 1)
    ax1.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax1.legend(loc="best", fontsize=10)
    ax1.set_title("Political Donations by Oil Company Employees", fontsize=14, fontweight="bold")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(axis="y", alpha=0.3)

    # ── Bottom panel: Total donation volume ──────────────────────────────
    all_data = stats_df[stats_df["group"] == "All employees"].copy()
    bar_width = 1.2

    ax2.bar(
        all_data["cycle"] - bar_width / 2,
        all_data["rep_amount"] / 1e6,
        width=bar_width,
        color="#b2182b",
        alpha=0.8,
        label="Republican",
    )
    ax2.bar(
        all_data["cycle"] + bar_width / 2,
        all_data["dem_amount"] / 1e6,
        width=bar_width,
        color="#2166ac",
        alpha=0.8,
        label="Democrat",
    )

    ax2.set_ylabel("Donations ($M)", fontsize=12)
    ax2.set_xlabel("Election Cycle", fontsize=12)
    ax2.legend(loc="best", fontsize=9)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.grid(axis="y", alpha=0.3)

    # X-axis ticks
    cycles = sorted(stats_df["cycle"].unique())
    ax2.set_xticks(cycles)
    ax2.set_xticklabels([str(c) for c in cycles], rotation=45)

    plt.tight_layout()
    return fig


def parse_month(dt_str):
    """Parse FEC transaction_dt (MMDDYYYY) to a month Period."""
    if not isinstance(dt_str, str) or len(dt_str) != 8:
        return pd.NaT
    try:
        return pd.Period(f"{dt_str[4:8]}-{dt_str[:2]}", freq="M")
    except Exception:
        return pd.NaT


def compute_monthly_fractions(df):
    """Compute monthly Republican fraction by group with 6-month rolling average."""
    df = df.copy()
    df["month"] = df["transaction_dt"].apply(parse_month)
    df = df.dropna(subset=["month"])

    results = []
    for group_name, group_filter in [
        ("All employees", None),
        ("Scientists/Engineers", "scientist"),
        ("Executives", "executive"),
    ]:
        subset = df if group_filter is None else df[df["role"] == group_filter]

        for month in sorted(subset["month"].unique()):
            mdata = subset[subset["month"] == month]
            rep_amt = mdata.loc[mdata["party"] == "republican", "transaction_amt"].sum()
            dem_amt = mdata.loc[mdata["party"] == "democrat", "transaction_amt"].sum()
            two_party = rep_amt + dem_amt
            frac_rep = rep_amt / two_party if two_party > 0 else np.nan

            results.append({
                "month": month,
                "group": group_name,
                "frac_republican": frac_rep,
                "rep_amount": rep_amt,
                "dem_amount": dem_amt,
            })

    return pd.DataFrame(results)


def plot_monthly_figure(monthly_df):
    """Create monthly time series figure with rolling average."""
    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(14, 8),
        gridspec_kw={"height_ratios": [3, 1]},
        sharex=True,
    )

    colors = {
        "All employees": "#333333",
        "Scientists/Engineers": "#2166ac",
        "Executives": "#b2182b",
    }

    for group_name in ["All employees", "Scientists/Engineers", "Executives"]:
        gdata = monthly_df[monthly_df["group"] == group_name].copy()
        gdata = gdata.sort_values("month")
        gdata["date"] = gdata["month"].apply(lambda p: p.to_timestamp())
        gdata = gdata.set_index("date")

        # 6-month rolling average
        rolled = gdata["frac_republican"].rolling(6, min_periods=3).mean()
        ax1.plot(
            rolled.index, rolled.values,
            color=colors[group_name],
            linewidth=1.5,
            label=group_name,
            alpha=0.9,
        )

    ax1.axhline(y=0.5, color="gray", linestyle="--", linewidth=0.8, alpha=0.5)
    ax1.set_ylabel("Fraction of donations to Republicans\n(6-month rolling avg)", fontsize=11)
    ax1.set_ylim(0, 1)
    ax1.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax1.legend(loc="best", fontsize=10)
    ax1.set_title("Political Donations by Oil Company Employees (Monthly)", fontsize=14, fontweight="bold")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.grid(axis="y", alpha=0.3)

    # Bottom panel: monthly donation volume
    all_data = monthly_df[monthly_df["group"] == "All employees"].copy()
    all_data = all_data.sort_values("month")
    all_data["date"] = all_data["month"].apply(lambda p: p.to_timestamp())

    ax2.bar(all_data["date"], all_data["rep_amount"] / 1e6, width=25, color="#b2182b", alpha=0.8, label="Republican")
    ax2.bar(all_data["date"], all_data["dem_amount"] / 1e6, width=25, color="#2166ac", alpha=0.8, label="Democrat", bottom=0)

    # Overlay dem bars offset slightly for visibility
    ax2.set_ylabel("Donations ($M)", fontsize=11)
    ax2.set_xlabel("Date", fontsize=11)
    ax2.legend(loc="best", fontsize=9)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.grid(axis="y", alpha=0.3)

    plt.tight_layout()
    return fig


def main():
    parquet_path = OUTPUT_DIR / "oil_donations.parquet"
    print(f"Loading {parquet_path} ...")
    df = pd.read_parquet(parquet_path)
    print(f"Loaded {len(df):,} donations.")

    # Compute statistics
    stats_df = compute_fractions(df)

    # Print summary table
    print("\n" + "=" * 80)
    print("Summary: Fraction of donations to Republicans (two-party share)")
    print("=" * 80)
    pivot = stats_df.pivot(index="cycle", columns="group", values="frac_republican")
    pivot.columns.name = None
    print(pivot.to_string(float_format="{:.1%}".format))

    print("\n" + "=" * 80)
    print("Donation counts by cycle and group")
    print("=" * 80)
    pivot_n = stats_df.pivot(index="cycle", columns="group", values="n_donations")
    pivot_n.columns.name = None
    print(pivot_n.to_string(float_format="{:,.0f}".format))

    # Plot
    fig = plot_figure(stats_df)

    # Save
    png_path = OUTPUT_DIR / "oil_donations_figure.png"
    pdf_path = OUTPUT_DIR / "oil_donations_figure.pdf"
    fig.savefig(png_path, dpi=300, bbox_inches="tight")
    fig.savefig(pdf_path, bbox_inches="tight")
    print(f"\nFigure saved to:\n  {png_path}\n  {pdf_path}")

    # Also save the stats table
    csv_path = OUTPUT_DIR / "oil_donations_stats.csv"
    stats_df.to_csv(csv_path, index=False)
    print(f"Stats saved to: {csv_path}")

    # Monthly figure
    print("\nComputing monthly fractions ...")
    monthly_df = compute_monthly_fractions(df)
    fig_monthly = plot_monthly_figure(monthly_df)

    monthly_png = OUTPUT_DIR / "oil_donations_monthly.png"
    monthly_pdf = OUTPUT_DIR / "oil_donations_monthly.pdf"
    fig_monthly.savefig(monthly_png, dpi=300, bbox_inches="tight")
    fig_monthly.savefig(monthly_pdf, bbox_inches="tight")
    print(f"Monthly figure saved to:\n  {monthly_png}\n  {monthly_pdf}")


if __name__ == "__main__":
    main()
