# Data Ingestion Report

## Date: 2026-04-14

## Source
FEC bulk data files downloaded from fec.gov for all election cycles 1980-2024 (+ partial 2026).

## Database Summary

| Metric | Value |
|--------|-------|
| **Total contributions** | ~210,160,000 |
| **Total committee records** | 277,561 |
| **Election cycles covered** | 24 (1980-2024) |
| **Database size** | ~12 GB |
| **Database path** | `data/donations.db` |

## Per-Cycle Breakdown

| Cycle | Contributions | Notes |
|-------|--------------|-------|
| 1980 | 308,696 | Sparse employer/occupation data |
| 1982 | 169,023 | |
| 1984 | 258,967 | |
| 1986 | 278,735 | |
| 1988 | 432,978 | |
| 1990 | 529,911 | |
| 1992 | 887,860 | |
| 1994 | 838,804 | |
| 1996 | 1,228,409 | |
| 1998 | 1,010,007 | |
| 2000 | 1,694,083 | |
| 2002 | 1,419,714 | |
| 2004 | 2,460,297 | First cycle with meaningful employer/occupation data |
| 2006 | 1,830,339 | |
| 2008 | 3,356,758 | |
| 2010 | 2,111,820 | |
| 2012 | 3,372,139 | |
| 2014 | 2,192,151 | |
| 2016 | 20,454,642 | Dramatic increase due to ActBlue/online donations |
| 2018 | 21,730,731 | |
| 2020 | 69,271,368 | Largest cycle (pandemic-era record engagement) |
| 2022 | 63,822,535 | |
| 2024 | 58,208,756 | Most recent complete cycle |
| 2026 | 21,685,617 | Current cycle (partial, still accumulating) |

## Schema

### contributions table
- `cmte_id` (TEXT) - Committee ID
- `employer` (TEXT) - Donor's employer
- `occupation` (TEXT) - Donor's occupation
- `transaction_dt` (TEXT) - Date in MMDDYYYY format
- `transaction_amt` (REAL) - Dollar amount
- `cycle` (INTEGER) - Election cycle year

### committees table
- `cmte_id` (TEXT) - Committee ID
- `cmte_pty_affiliation` (TEXT) - Party code (REP, DEM, etc.)
- `cycle` (INTEGER) - Election cycle year

### Indexes
- `idx_contrib_employer` on contributions(employer)
- `idx_contrib_cmte_id` on contributions(cmte_id)
- `idx_contrib_cycle` on contributions(cycle)
- `idx_cm_cmte_id` on committees(cmte_id)
- `idx_cm_cycle` on committees(cycle)

## Changes from Previous Ingestion
- Added cycle 2026 (new data, not in previous config)
- Re-ingested all cycles from updated raw files
- Updated `config.py` to include 2026 in `ALL_CYCLES`
- Created faster query script `03b_query_oil_fast.py` using Python-side regex filtering instead of SQL LIKE patterns (significantly faster on 210M+ rows)

## 1% Subsample
A random 1% subsample database was created at `data/donations_sample_1pct.db` for faster experimentation.
