# Oil Company Donation Figures Report

## Date: 2026-04-14

## Oil Donations Dataset
- **Total oil company donations**: 718,655 (after employer matching and exclusion filtering)
- **Cycles covered**: 1980-2024 (24 cycles)
- **Source file**: `output/oil_donations.parquet` (3.9 MB)

## Role Classification
| Role | Count | Percentage |
|------|-------|-----------|
| Other (non-classified) | 480,692 | 66.9% |
| Executive | 140,007 | 19.5% |
| Scientist/Engineer | 97,956 | 13.6% |

## Key Findings: Republican Donation Fraction (Two-Party Share)

### Executives vs Scientists/Engineers Gap

| Cycle | All Employees | Executives | Scientists/Engineers | Gap (Exec - Sci) |
|-------|--------------|-----------|---------------------|------------------|
| 2004 | 65.6% | 78.2% | 39.8% | +38.4 pp |
| 2008 | 61.0% | 74.8% | 56.7% | +18.1 pp |
| 2012 | 75.4% | 85.4% | 63.8% | +21.6 pp |
| 2016 | 70.3% | 87.5% | 51.6% | +35.9 pp |
| 2018 | 59.1% | 80.3% | 26.3% | +54.0 pp |
| 2020 | 55.3% | 81.4% | 37.7% | +43.7 pp |
| 2022 | 70.2% | 85.7% | 40.5% | +45.2 pp |
| 2024 | 56.0% | 82.7% | 41.0% | +41.7 pp |

### Key Observations

1. **Executives are consistently and strongly Republican**: ~80-87% Republican donation share across all recent cycles, remarkably stable.

2. **Scientists shifted dramatically leftward post-2016**: Scientists went from ~60% Republican (2010-2014) to only ~26-41% Republican (2018-2024). The sharpest single-cycle shift was 2016->2018 (51.6% to 26.3%).

3. **The polarization gap has grown massively**: The executive-scientist gap widened from ~18 percentage points (2008) to ~42-54 percentage points (2018-2024).

4. **2020 and 2024 show scientists slightly recovering toward center**: Scientists at 37.7% (2020) and 41.0% (2024) Republican, up from the 26.3% low in 2018, but still far below executives.

5. **Volume explosion post-2016**: The number of donations per cycle jumped from ~5K (pre-2016) to ~110K-170K (2016-2024), driven by online donation platforms.

## Figures Generated

1. **`output/oil_donations_figure.png/pdf`** - Two-panel figure:
   - Top: Fraction of donations to Republicans by cycle (All, Scientists, Executives)
   - Bottom: Total donation volume (R vs D) by cycle

2. **`output/oil_donations_monthly.png/pdf`** - Monthly time series:
   - Top: 6-month rolling average Republican fraction
   - Bottom: Monthly donation volume

3. **`output/oil_donations_stats.csv`** - Underlying statistics table
