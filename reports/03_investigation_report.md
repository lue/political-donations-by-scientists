# Investigation Report: Cross-Industry Scientist vs Management Polarization

## Date: 2026-04-14

## Central Question
How do scientists/engineers within different industries become politically polarized relative to management, and how does this compare to the overall political orientation of their industry?

## Database Overview
- **210 million contributions** across 24 election cycles (1980-2024)
- **12 GB** SQLite database with employer, occupation, transaction amount, date, and committee party affiliation
- 1% random subsample available at `data/donations_sample_1pct.db` for rapid prototyping

## What We Know: Oil Industry Baseline

The oil industry analysis (the Nature 2022 replication) reveals a striking pattern:

- **Executives**: Donate ~80-87% Republican across all cycles, extremely stable
- **Scientists/Engineers**: Shifted from ~60% Republican (2010-2014) to ~26-41% Republican (2018-2024)
- **Polarization gap**: Grew from ~18pp to ~42-54pp between 2008 and 2024

This raises the key question you identified: **Is this scientist-vs-management polarization unique to oil, or is it a broader phenomenon across industries?**

## Proposed Analysis: Cross-Industry Comparison

### Industries to Compare

Using the existing employer field, we can identify employees of major companies in these sectors:

| Industry | Example Employers | Expected Political Lean |
|----------|------------------|------------------------|
| Oil/Energy | ExxonMobil, Chevron, Shell, Halliburton | Strongly Republican |
| Tech | Google, Apple, Microsoft, Meta, Amazon | Strongly Democratic |
| Finance | Goldman Sachs, JPMorgan, Morgan Stanley | Mixed/Republican leaning |
| Defense | Lockheed Martin, Raytheon, Boeing | Republican leaning |
| Pharma/Health | Pfizer, Merck, Johnson & Johnson | Mixed |
| Academic | Universities, research institutes | Strongly Democratic |

### Key Metrics Per Industry

For each industry, compute across cycles:
1. **Overall Republican fraction** (company political orientation)
2. **Scientist/Engineer Republican fraction** (technical workers)
3. **Executive/Management Republican fraction** (leadership)
4. **Scientist-Executive gap** (polarization measure)
5. **Scientist deviation from company norm** (how far scientists drift from their employer's median)

### Hypotheses to Test

1. **Universal scientist polarization**: Scientists lean more Democratic than their employers in ALL industries, not just oil
2. **Differential polarization**: The scientist-executive gap is largest in industries with strong Republican corporate culture (oil, defense) and smallest in industries with Democratic culture (tech, academic)
3. **Post-2016 acceleration**: The scientist leftward shift accelerated across all industries after 2016, not just oil
4. **Asymmetric effect**: Scientists in Republican-leaning companies moved left, but scientists in Democratic-leaning companies did NOT move right -- i.e., the polarization is directionally consistent

### Data Availability Assessment

| Feature | Status | Notes |
|---------|--------|-------|
| Employer field | Available | Requires pattern matching (LIKE/regex) |
| Occupation field | Available | Sparse before ~2004 |
| Party affiliation | Available via committee join | Requires committee-contribution join |
| Transaction amount | Available | Can weight by dollars or count |
| Geographic data | NOT in current schema | Would need to re-ingest with STATE/ZIP columns |
| Donor name | NOT in current schema | Would need for individual-level tracking |

### Implementation Plan

1. **Define industry employer patterns** (similar to `OIL_COMPANY_PATTERNS` in config.py)
2. **Create unified query script** that processes all industries in one pass
3. **Generate multi-panel comparison figure** showing scientist vs executive Republican fraction for each industry
4. **Compute polarization heatmap** (industry x cycle matrix of scientist-executive gap)

### Expected Output

A multi-panel figure with one subplot per industry, each showing:
- Executive Republican fraction (red line)
- Scientist/Engineer Republican fraction (blue line)
- All employees (gray line)
- 50% reference line

Plus a summary heatmap showing the "polarization gap" (executive - scientist) colored from blue (small gap) to red (large gap) across industries and cycles.

## Additional Analyses Possible with Current Data

### 1. Company-Level Oil Breakdown
Break down oil results by specific company (ExxonMobil vs Chevron vs Shell etc.) to see if the pattern varies by company culture.

### 2. Occupation-Level Deep Dive
Look at specific occupations within the "scientist" and "executive" categories. Are geologists different from chemical engineers? Are VPs different from CEOs?

### 3. Donation Size Analysis
Compare small-dollar (<$200) vs max-out ($2700+) donations by role. Do scientists make many small donations while executives make fewer large ones?

### 4. Temporal Micro-Patterns
Analyze within-cycle timing: do scientists donate earlier or later in the cycle than executives? Does donation timing correlate with specific political events?

### 5. Party-Switching Analysis
Track how the partisan lean of each industry's workforce has shifted over the full 1980-2024 timespan using a heatmap.

## Recommended Next Steps

**Priority 1**: Run the cross-industry comparison analysis. This directly answers your question about scientist polarization across industries and would produce the most compelling figures.

**Priority 2**: Company-level oil breakdown. Quick to implement since the data is already in the parquet file.

**Priority 3**: Donation size analysis by role. Would add another dimension to understanding the scientist-executive behavioral difference.

## Technical Notes

- The 1% subsample (`donations_sample_1pct.db`, ~120MB) should be used for prototyping new queries before running on the full 12GB database
- The `03b_query_oil_fast.py` script provides a template for efficient cycle-by-cycle extraction with Python regex filtering
- For cross-industry analysis, processing time will scale linearly with the number of industry patterns (each requires a full pass through the data per cycle)
- Consider building a pre-filtered "classified contributions" table in SQLite that tags each row with its industry/role at ingest time to avoid repeated full scans
