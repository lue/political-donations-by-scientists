import os
from pathlib import Path

# Project root directory
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"

# Ensure data directory exists
DATA_DIR.mkdir(exist_ok=True)

# FEC Data Settings
# Years to download (1980 to 2022, every 2 years)
YEARS = [str(year) for year in range(1980, 2027, 2)]
# Years formatted as 2 digits for some file naming conventions in the original code
YEARS_SHORT = [str(year)[2:] for year in range(1980, 2027, 2)]

# FEC Bulk Data URL pattern
# Example: https://www.fec.gov/files/bulk-downloads/1980/indiv80.zip
FEC_BASE_URL = "https://www.fec.gov/files/bulk-downloads"

# Scopus API Keys
# These were extracted from the original notebook.
# Ideally, these should be loaded from environment variables.
SCOPUS_API_KEYS = [
    'a227ce8e04357c18f1ffb80270f07a02',
    '5a56c1429405660ade947deb1260a7c6',
    '8542d9eec4e3791cbbe8d5043215acb3',
    '0f5f55352206e75ff800ef4b47af19fd',
    '86ad2910d16cd1946ec1bc2296c68643',
    'ccf727f5c8354cfa92ee64395681efdb',
    '508410f93da3b8217a8857b97c285df6',
    '1dc4643cdc39ab0035c72939c04ae55a',
    '66b73b0f7c78970afa644d82bac01d78',
    'b5f3405db44bff95a068f5c00ef8a96a'
]

# Headers for FEC files (based on original code usage)
# These will be populated in the processing script or loaded from CSVs if they exist
