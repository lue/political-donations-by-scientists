import pandas as pd
from pathlib import Path
from src.config import DATA_DIR, YEARS_SHORT
from src import database

def load_headers():
    """Load headers from CSV files."""
    headers = {}
    for name in ['indiv', 'cm', 'cn']:
        path = DATA_DIR / f"{name}_header_file.csv"
        if path.exists():
            headers[name] = pd.read_csv(path).columns.tolist()
    return headers

def main():
    headers = load_headers()
    if not headers:
        print("Headers not found. Please run download_fec.py first.")
        return

    # Initialize Database
    print("Initializing database...")
    database.init_db()

    # Ingest Data
    for year in YEARS_SHORT:
        database.ingest_year(year, headers)

    # Create Views
    print("Creating views...")
    database.create_views()

    # Create output directory
    selections_dir = DATA_DIR / "selections"
    selections_dir.mkdir(exist_ok=True)
    
    # Filter and Save
    print("Filtering Ivy League...")
    ivy_df = database.query_ivy_league()
    if not ivy_df.empty:
        ivy_df.to_parquet(selections_dir / "ivy_league.parquet")
        print(f"Saved Ivy League data: {len(ivy_df)} records")

    print("Filtering National Labs...")
    labs_df = database.query_national_labs()
    if not labs_df.empty:
        labs_df.to_parquet(selections_dir / "nat_lab.parquet")
        print(f"Saved National Labs data: {len(labs_df)} records")

    print("Filtering Scientists...")
    scientists_df = database.query_scientists()
    if not scientists_df.empty:
        scientists_df.to_parquet(selections_dir / "scientists.parquet")
        print(f"Saved Scientists data: {len(scientists_df)} records")

if __name__ == "__main__":
    main()
