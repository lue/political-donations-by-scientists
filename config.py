"""Shared configuration for FEC donation analysis."""

from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────���─────────────
BASE_DIR = Path("/home/worker/Documents/donations")
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
OUTPUT_DIR = BASE_DIR / "output"
DB_PATH = BASE_DIR / "data" / "donations.db"

# ── FEC bulk data ────────────────────────────────────────────────────────────
FEC_BULK_BASE = "https://www.fec.gov/files/bulk-downloads"

# All two-year election cycles available from FEC (1980-2024)
# Note: employer/occupation data is sparse before ~2002, but still present in some records
ALL_CYCLES = [
    1980, 1982, 1984, 1986, 1988, 1990, 1992, 1994, 1996, 1998,
    2000, 2002, 2004, 2006, 2008, 2010, 2012, 2014, 2016, 2018, 2020, 2022, 2024, 2026,
]

# Default cycles to process (can be overridden via --cycles CLI arg)
CYCLES = ALL_CYCLES


def get_available_cycles():
    """Return cycles that have been fully downloaded (both indiv and cm files exist)."""
    import glob as _glob
    available = []
    for cycle in ALL_CYCLES:
        yy = f"{cycle % 100:02d}"
        indiv_files = _glob.glob(str(RAW_DIR / f"indiv{yy}" / "*.txt"))
        cm_files = _glob.glob(str(RAW_DIR / f"cm{yy}" / "*.txt"))
        if indiv_files and cm_files:
            available.append(cycle)
    return available


def parse_cycle_args(description="Process FEC data"):
    """Parse --cycles argument from command line. Returns list of cycles."""
    import argparse
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--cycles", type=int, nargs="+",
        help="Specific cycles to process (e.g., --cycles 2004 2006 2008). "
             "Default: all available downloaded cycles.",
    )
    args = parser.parse_args()
    if args.cycles:
        return args.cycles
    return get_available_cycles()

# Individual contributions columns (pipe-delimited, no header in data files)
INDIV_COLS = [
    "CMTE_ID", "AMNDT_IND", "RPT_TP", "TRANSACTION_PGI", "IMAGE_NUM",
    "TRANSACTION_TP", "ENTITY_TP", "NAME", "CITY", "STATE", "ZIP_CODE",
    "EMPLOYER", "OCCUPATION", "TRANSACTION_DT", "TRANSACTION_AMT",
    "OTHER_ID", "TRAN_ID", "FILE_NUM", "MEMO_CD", "MEMO_TEXT", "SUB_ID",
]

# Columns we actually need from individual contributions
INDIV_USECOLS = ["CMTE_ID", "EMPLOYER", "OCCUPATION", "TRANSACTION_DT", "TRANSACTION_AMT"]

# Committee master columns (pipe-delimited, no header)
CM_COLS = [
    "CMTE_ID", "CMTE_NM", "TRES_NM", "CMTE_ST1", "CMTE_ST2",
    "CMTE_CITY", "CMTE_ST", "CMTE_ZIP", "CMTE_DSGN", "CMTE_TP",
    "CMTE_PTY_AFFILIATION", "CMTE_FILING_FREQ", "ORG_TP",
    "CONNECTED_ORG_NM", "CAND_ID",
]

# ── Oil company employer patterns ────────────────────────��───────────────────
# Matched against uppercased EMPLOYER field with LIKE '%pattern%'
OIL_COMPANY_PATTERNS = [
    "EXXON",
    "MOBIL",           # catches ExxonMobil and pre-merger Mobil
    "CHEVRON",
    "CONOCOPHILLIPS",
    "CONOCO",
    "PHILLIPS 66",
    "PHILLIPS PETROLEUM",  # pre-merger name
    "MARATHON PETROLEUM",
    "MARATHON OIL",
    "VALERO",
    "HESS CORP",
    "PIONEER NATURAL",
    "DEVON ENERGY",
    "OCCIDENTAL",
    "EOG RESOURCES",
    "DIAMONDBACK",
    "APACHE",
    "APA CORP",
    "MURPHY OIL",
    "SHELL",
    "BP AMERICA",
    "BP EXPLORATION",
    "BP PRODUCTS",
    "BP P.L.C",
    "BRITISH PETROLEUM",
    "CITGO",
    "HALLIBURTON",
    "SCHLUMBERGER",
    "SLB",
    "BAKER HUGHES",
]

# False-positive exclusions (matched against uppercased EMPLOYER)
EMPLOYER_EXCLUSIONS = [
    "T-MOBILE",
    "AUTOMOBILE",
    "MOBILE HOME",
    "OLDSMOBILE",
    "BOMBSHELL",
    "NUTSHELL",
    "SEASHELL",
    "SHELL FEDERAL CREDIT",
    "CREDO MOBILE",
    "BOOST MOBILE",
    "CRICKET MOBILE",
    "MOBILE MINI",
    "MOBILITY",          # PRIDE MOBILITY, etc.
    "DIAMONDBACKS",      # ARIZONA DIAMONDBACKS
    "DIAMONDBACK BASEBALL",  # AZ DIAMONDBACK BASEBALL
    "APACHE INDIAN",
    "APACHE COUNTY",
    "APACHE JUNCTION",
    "IMMOBIL",           # IMMOBILIER, etc.
    "SNOWMOBIL",
    "BOOKMOBILE",
]

# ── Occupation classification ─────────────────────────���──────────────────────
SCIENTIST_KEYWORDS = [
    "ENGINEER", "GEOLOGIST", "CHEMIST", "GEOPHYSICIST",
    "SCIENTIST", "RESEARCHER", "PHYSICIST", "GEOSCIENTIST",
    "PETROPHYSICIST", "TECHNOLOGIST",
]

EXECUTIVE_KEYWORDS = [
    "CHAIRMAN", "CEO", "COO", "CFO", "CTO",
    "VICE PRESIDENT", "VP", "PRESIDENT",
    "EXECUTIVE", "DIRECTOR", "OFFICER",
]

# ── Party classification ─────────────────────────────────────────────────────
REPUBLICAN_CODES = {"REP"}
DEMOCRAT_CODES = {"DEM"}
