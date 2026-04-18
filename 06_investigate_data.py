"""Investigate what analyses are possible with the full FEC donations database.

Produces a detailed report of data characteristics, patterns, and potential analyses.
"""

import sqlite3
import pandas as pd
import numpy as np
import json
from config import DB_PATH, OUTPUT_DIR

REPORT_DIR = OUTPUT_DIR.parent.parent / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def run_query(con, sql, desc=""):
    """Run a query and return results as DataFrame."""
    if desc:
        print(f"  {desc} ...")
    return pd.read_sql_query(sql, con)


def investigate(con):
    """Run a comprehensive investigation of the database."""
    results = {}

    # ── 1. Basic statistics ──────────────────────────────────────────────────
    print("\n1. BASIC STATISTICS")
    print("-" * 60)

    total = con.execute("SELECT COUNT(*) FROM contributions").fetchone()[0]
    print(f"  Total contributions: {total:,}")
    results["total_contributions"] = total

    total_cm = con.execute("SELECT COUNT(*) FROM committees").fetchone()[0]
    print(f"  Total committee records: {total_cm:,}")
    results["total_committees"] = total_cm

    total_amt = con.execute("SELECT SUM(transaction_amt) FROM contributions WHERE transaction_amt IS NOT NULL").fetchone()[0]
    print(f"  Total dollar amount: ${total_amt:,.0f}")
    results["total_amount"] = total_amt

    # ── 2. Per-cycle breakdown ───────────────────────────────────────────────
    print("\n2. PER-CYCLE BREAKDOWN")
    print("-" * 60)
    cycle_stats = run_query(con, """
        SELECT cycle,
               COUNT(*) as n_contributions,
               SUM(transaction_amt) as total_amount,
               AVG(transaction_amt) as avg_amount,
               MEDIAN(transaction_amt) as median_amount
        FROM contributions
        WHERE transaction_amt IS NOT NULL
        GROUP BY cycle
        ORDER BY cycle
    """, "Cycle stats")
    # SQLite doesn't have MEDIAN, let me use a simpler query
    cycle_stats = run_query(con, """
        SELECT cycle,
               COUNT(*) as n_contributions,
               SUM(transaction_amt) as total_amount,
               AVG(transaction_amt) as avg_amount,
               MIN(transaction_amt) as min_amount,
               MAX(transaction_amt) as max_amount
        FROM contributions
        WHERE transaction_amt IS NOT NULL
        GROUP BY cycle
        ORDER BY cycle
    """, "Cycle stats (retry)")
    print(cycle_stats.to_string(index=False))
    results["cycle_stats"] = cycle_stats.to_dict(orient="records")

    # ── 3. Top employers by donation volume ──────────────────────────────────
    print("\n3. TOP 50 EMPLOYERS BY TOTAL DONATIONS")
    print("-" * 60)
    top_employers = run_query(con, """
        SELECT UPPER(employer) as employer_norm,
               COUNT(*) as n_donations,
               SUM(transaction_amt) as total_amount,
               AVG(transaction_amt) as avg_amount
        FROM contributions
        WHERE employer IS NOT NULL
          AND employer != ''
          AND transaction_amt IS NOT NULL
        GROUP BY employer_norm
        ORDER BY total_amount DESC
        LIMIT 50
    """, "Top employers")
    print(top_employers.to_string(index=False))
    results["top_employers"] = top_employers.to_dict(orient="records")

    # ── 4. Top occupations ───────────────────────────────────────────────────
    print("\n4. TOP 30 OCCUPATIONS BY DONATION COUNT")
    print("-" * 60)
    top_occupations = run_query(con, """
        SELECT UPPER(occupation) as occupation_norm,
               COUNT(*) as n_donations,
               SUM(transaction_amt) as total_amount,
               AVG(transaction_amt) as avg_amount
        FROM contributions
        WHERE occupation IS NOT NULL
          AND occupation != ''
          AND transaction_amt IS NOT NULL
        GROUP BY occupation_norm
        ORDER BY n_donations DESC
        LIMIT 30
    """, "Top occupations")
    print(top_occupations.to_string(index=False))
    results["top_occupations"] = top_occupations.to_dict(orient="records")

    # ── 5. Party affiliation distribution ────────────────────────────────────
    print("\n5. PARTY AFFILIATION DISTRIBUTION")
    print("-" * 60)
    party_dist = run_query(con, """
        SELECT cm.cmte_pty_affiliation,
               COUNT(*) as n_donations,
               SUM(c.transaction_amt) as total_amount
        FROM contributions c
        JOIN committees cm ON c.cmte_id = cm.cmte_id AND c.cycle = cm.cycle
        WHERE c.transaction_amt IS NOT NULL
        GROUP BY cm.cmte_pty_affiliation
        ORDER BY total_amount DESC
        LIMIT 20
    """, "Party distribution")
    print(party_dist.to_string(index=False))
    results["party_distribution"] = party_dist.to_dict(orient="records")

    # ── 6. Employer field coverage ───────────────────────────────────────────
    print("\n6. EMPLOYER/OCCUPATION FIELD COVERAGE BY CYCLE")
    print("-" * 60)
    coverage = run_query(con, """
        SELECT cycle,
               COUNT(*) as total,
               SUM(CASE WHEN employer IS NOT NULL AND employer != '' THEN 1 ELSE 0 END) as has_employer,
               SUM(CASE WHEN occupation IS NOT NULL AND occupation != '' THEN 1 ELSE 0 END) as has_occupation,
               ROUND(100.0 * SUM(CASE WHEN employer IS NOT NULL AND employer != '' THEN 1 ELSE 0 END) / COUNT(*), 1) as pct_employer,
               ROUND(100.0 * SUM(CASE WHEN occupation IS NOT NULL AND occupation != '' THEN 1 ELSE 0 END) / COUNT(*), 1) as pct_occupation
        FROM contributions
        GROUP BY cycle
        ORDER BY cycle
    """, "Field coverage")
    print(coverage.to_string(index=False))
    results["field_coverage"] = coverage.to_dict(orient="records")

    # ── 7. Donation size distribution ────────────────────────────────────────
    print("\n7. DONATION SIZE DISTRIBUTION")
    print("-" * 60)
    size_dist = run_query(con, """
        SELECT
            CASE
                WHEN transaction_amt < 0 THEN 'Negative (refunds)'
                WHEN transaction_amt = 0 THEN 'Zero'
                WHEN transaction_amt <= 25 THEN '$1-25'
                WHEN transaction_amt <= 100 THEN '$26-100'
                WHEN transaction_amt <= 250 THEN '$101-250'
                WHEN transaction_amt <= 500 THEN '$251-500'
                WHEN transaction_amt <= 1000 THEN '$501-1000'
                WHEN transaction_amt <= 2700 THEN '$1001-2700'
                WHEN transaction_amt <= 5400 THEN '$2701-5400'
                ELSE '$5400+'
            END as size_bucket,
            COUNT(*) as n_donations,
            SUM(transaction_amt) as total_amount
        FROM contributions
        WHERE transaction_amt IS NOT NULL
        GROUP BY size_bucket
        ORDER BY MIN(transaction_amt)
    """, "Size distribution")
    print(size_dist.to_string(index=False))
    results["donation_size_distribution"] = size_dist.to_dict(orient="records")

    # ── 8. Industry-identifiable employers ───────────────────────────────────
    print("\n8. POTENTIAL INDUSTRY ANALYSES (employer keyword prevalence)")
    print("-" * 60)
    industries = {
        "Tech": ["GOOGLE", "APPLE", "MICROSOFT", "AMAZON", "META", "FACEBOOK", "NVIDIA", "INTEL", "IBM", "ORACLE", "SALESFORCE", "CISCO"],
        "Finance": ["GOLDMAN SACHS", "JP MORGAN", "JPMORGAN", "MORGAN STANLEY", "BANK OF AMERICA", "CITIGROUP", "WELLS FARGO", "BLACKROCK", "FIDELITY"],
        "Pharma/Health": ["PFIZER", "JOHNSON & JOHNSON", "MERCK", "ABBVIE", "UNITEDHEALTH", "ANTHEM", "CIGNA", "AETNA", "KAISER"],
        "Defense": ["LOCKHEED", "RAYTHEON", "NORTHROP", "BOEING", "GENERAL DYNAMICS", "BAE SYSTEMS", "L3HARRIS"],
        "Oil/Energy": ["EXXON", "CHEVRON", "SHELL", "BP ", "CONOCOPHILLIPS", "HALLIBURTON", "SCHLUMBERGER"],
        "Academic": ["UNIVERSITY", "COLLEGE", "INSTITUTE", "PROFESSOR"],
        "Legal": ["LAW FIRM", "ATTORNEY", "LAWYER", "LAW OFFICE", "LLP"],
        "Medical": ["HOSPITAL", "MEDICAL CENTER", "CLINIC", "PHYSICIAN", "DOCTOR"],
        "Government": ["US GOVERNMENT", "FEDERAL", "STATE OF", "CITY OF", "COUNTY OF", "US ARMY", "US NAVY", "US AIR FORCE"],
        "Retired": ["RETIRED", "NONE", "NOT EMPLOYED", "SELF-EMPLOYED", "SELF EMPLOYED"],
    }

    for industry, patterns in industries.items():
        clauses = " OR ".join([f"UPPER(employer) LIKE '%{p}%'" for p in patterns])
        row = con.execute(f"""
            SELECT COUNT(*) as n, SUM(transaction_amt) as amt
            FROM contributions
            WHERE ({clauses}) AND transaction_amt IS NOT NULL
        """).fetchone()
        pct = 100 * row[0] / total if total > 0 else 0
        amt = row[1] or 0
        print(f"  {industry:20s}: {row[0]:>12,} donations ({pct:5.1f}%), ${amt:>15,.0f}")

    # ── 9. Temporal patterns ─────────────────────────────────────────────────
    print("\n9. TEMPORAL PATTERNS (donations by month within election cycles)")
    print("-" * 60)
    temporal = run_query(con, """
        SELECT
            SUBSTR(transaction_dt, 5, 4) as year,
            SUBSTR(transaction_dt, 1, 2) as month,
            COUNT(*) as n_donations,
            SUM(transaction_amt) as total_amount
        FROM contributions
        WHERE transaction_dt IS NOT NULL
          AND LENGTH(transaction_dt) = 8
          AND transaction_amt IS NOT NULL
        GROUP BY year, month
        ORDER BY year, month
    """, "Monthly patterns")
    # Just show yearly totals for brevity
    yearly = temporal.groupby("year").agg(
        n_donations=("n_donations", "sum"),
        total_amount=("total_amount", "sum")
    ).reset_index()
    print(yearly.to_string(index=False))
    results["yearly_totals"] = yearly.to_dict(orient="records")

    # ── 10. Geographic analysis potential ────────────────────────────────────
    print("\n10. GEOGRAPHIC DATA CHECK")
    print("-" * 60)
    # Check if we have state data (we don't store it, but check if employer contains state info)
    print("  Note: Current DB schema stores cmte_id, employer, occupation, transaction_dt, transaction_amt, cycle")
    print("  For geographic analysis, would need to add STATE and ZIP_CODE from raw data")
    print("  This is a potential future enhancement")

    return results


def generate_ideas_report(results):
    """Generate a markdown report of analysis ideas based on investigation."""
    report = """# Investigation Report: FEC Donations Database Analysis Potential

## Database Overview

"""
    total = results.get("total_contributions", 0)
    total_amt = results.get("total_amount", 0)
    report += f"- **Total contributions**: {total:,}\n"
    report += f"- **Total dollar amount**: ${total_amt:,.0f}\n"
    report += f"- **Committee records**: {results.get('total_committees', 0):,}\n\n"

    report += "## Per-Cycle Statistics\n\n"
    report += "| Cycle | Contributions | Total Amount | Avg Amount |\n"
    report += "|-------|--------------|-------------|------------|\n"
    for row in results.get("cycle_stats", []):
        report += f"| {row['cycle']} | {row['n_contributions']:,} | ${row['total_amount']:,.0f} | ${row['avg_amount']:,.0f} |\n"

    report += "\n## Top Employers\n\n"
    report += "| Employer | Donations | Total Amount | Avg Amount |\n"
    report += "|----------|-----------|-------------|------------|\n"
    for row in results.get("top_employers", [])[:20]:
        report += f"| {row['employer_norm'][:40]} | {row['n_donations']:,} | ${row['total_amount']:,.0f} | ${row['avg_amount']:,.0f} |\n"

    report += "\n## Top Occupations\n\n"
    report += "| Occupation | Donations | Total Amount |\n"
    report += "|-----------|-----------|-------------|\n"
    for row in results.get("top_occupations", [])[:15]:
        report += f"| {row['occupation_norm'][:40]} | {row['n_donations']:,} | ${row['total_amount']:,.0f} |\n"

    report += "\n## Employer/Occupation Field Coverage\n\n"
    report += "| Cycle | Total | % Has Employer | % Has Occupation |\n"
    report += "|-------|-------|---------------|------------------|\n"
    for row in results.get("field_coverage", []):
        report += f"| {row['cycle']} | {row['total']:,} | {row['pct_employer']}% | {row['pct_occupation']}% |\n"

    report += """

## Proposed Additional Analyses

### 1. Industry Comparison Study
**What**: Replicate the oil company analysis for other major industries (Tech, Finance, Pharma, Defense, Legal, Academic).
**Why**: Compare partisan donation patterns across industries to identify which sectors lean most strongly toward each party and how this has changed over time.
**Data requirements**: Already have sufficient data. Just need industry-specific employer patterns.
**Expected output**: Multi-panel figure comparing Republican donation fraction across industries over time.

### 2. Occupation-Based Analysis (Cross-Industry)
**What**: Compare donation patterns by occupation type (engineers, lawyers, executives, scientists, physicians) regardless of employer.
**Why**: Understand if partisan preferences are more strongly driven by profession or employer/industry.
**Data requirements**: Already have occupation field. Need occupation classification patterns.
**Expected output**: Occupation-level partisan trend lines.

### 3. Donation Size Analysis
**What**: Analyze how donation sizes vary by party, industry, and over time. Compare small-dollar vs large-dollar donor patterns.
**Why**: Small-dollar donations indicate grassroots support; large-dollar donations indicate elite/institutional support. The balance has shifted dramatically with online fundraising.
**Data requirements**: Already have transaction_amt. Could bucket into small (<$200), medium ($200-$1000), large ($1000+), max-out ($2700+).
**Expected output**: Stacked area chart of donation sizes over time, split by party.

### 4. Geographic Analysis (Requires Schema Extension)
**What**: Map donations by state/zip code to analyze geographic patterns.
**Why**: Understand regional variations in partisan giving by industry.
**Data requirements**: Need to re-ingest with STATE and ZIP_CODE columns. This is a schema change.
**Expected output**: Choropleth maps, state-level comparison charts.

### 5. Committee Type Analysis
**What**: Analyze which types of committees (PACs, party committees, candidate committees) receive donations from different industries.
**Why**: PAC vs direct candidate donations reveal different engagement strategies.
**Data requirements**: Need to expand committee table to include CMTE_TP (committee type) and CMTE_DSGN (designation).
**Expected output**: Sankey diagram or stacked bar chart showing money flow.

### 6. Temporal Micro-Patterns
**What**: Analyze donation timing within election cycles — how donations spike around primaries, conventions, debates, and election day.
**Why**: Understand donor behavior and engagement triggers.
**Data requirements**: Already have transaction_dt. Need event calendar overlay.
**Expected output**: Time series with annotated political events.

### 7. Donor Concentration Analysis
**What**: Analyze how concentrated donations are — what fraction of total dollars comes from top 1%, 10%, 50% of donors.
**Why**: Understand the Gini coefficient of political donations and how it has changed.
**Data requirements**: Would need NAME field (not currently ingested) to group by individual donor.
**Expected output**: Lorenz curves by cycle, Gini coefficient trend line.

### 8. Party Switching Analysis
**What**: Track employers/occupations whose partisan preference has shifted over time.
**Why**: Identify industries or professions undergoing political realignment.
**Data requirements**: Already available. Compare Republican fraction across cycles.
**Expected output**: Heatmap showing partisan shift by industry/occupation over time.

### 9. Oil Company Deep Dive Extensions
**What**: Break down oil company analysis further — by specific company, by occupation subcategory, by donation size tier.
**Why**: Reveal differences between companies (e.g., ExxonMobil vs Shell) and between roles.
**Data requirements**: Already available in oil_donations.parquet.
**Expected output**: Company-level comparison figures, role-by-size breakdown.

### 10. Election Outcome Correlation
**What**: Compare donation patterns with actual election outcomes.
**Why**: Assess whether industry donation patterns predict or follow electoral shifts.
**Data requirements**: Would need external election results data.
**Expected output**: Scatter plots of donation share vs vote share.

## Recommended Priority Order

1. **Industry Comparison Study** — highest value, uses existing data
2. **Party Switching / Partisan Shift Heatmap** — compelling visualization, existing data
3. **Occupation-Based Cross-Industry Analysis** — novel angle, existing data
4. **Donation Size Analysis** — important context, existing data
5. **Oil Company Deep Dive** — extends existing work
6. **Temporal Micro-Patterns** — interesting, existing data
7. **Geographic Analysis** — high value but requires schema extension
8. **Committee Type Analysis** — requires schema extension
9. **Donor Concentration** — requires NAME field
10. **Election Outcome Correlation** — requires external data

## Technical Notes

- The 1% subsample DB (`donations_sample_1pct.db`) can be used for prototyping all analyses before running on the full dataset
- For analyses requiring schema extensions (geographic, committee type, donor name), modify `02_ingest_to_sqlite.py` to include additional columns from `INDIV_USECOLS`
- The database uses WAL mode for concurrent read access during analysis
"""
    return report


def main():
    print("Connecting to database ...")
    con = sqlite3.connect(str(DB_PATH))
    con.execute("PRAGMA cache_size=-500000;")

    results = investigate(con)
    con.close()

    # Generate and save investigation report
    report = generate_ideas_report(results)
    report_path = REPORT_DIR / "investigation_report.md"
    with open(report_path, "w") as f:
        f.write(report)
    print(f"\nInvestigation report saved to: {report_path}")


if __name__ == "__main__":
    main()
