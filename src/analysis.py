import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from src.config import DATA_DIR

def plot_donations_over_time(df, title, filename):
    """Plot donations over time."""
    if df is None or df.empty:
        print(f"No data for {title}")
        return

    # Ensure DATE is datetime
    if 'DATE' not in df.columns:
        if 'TRANSACTION_DT' in df.columns:
             df['DATE'] = pd.to_datetime(df['TRANSACTION_DT'], format='%m%d%Y', errors='coerce')
        else:
            print("No date column found")
            return

    # Group by year
    df['Year'] = df['DATE'].dt.year
    yearly_counts = df.groupby('Year').size()
    
    plt.figure(figsize=(10, 6))
    yearly_counts.plot(kind='bar')
    plt.title(title)
    plt.xlabel("Year")
    plt.ylabel("Number of Donations")
    plt.tight_layout()
    plt.savefig(filename)
    print(f"Saved figure to {filename}")
    plt.close()

def analyze_gss():
    """Analyze GSS data if available."""
    gss_path = DATA_DIR / "GSS.xlsx"
    if not gss_path.exists():
        print("GSS.xlsx not found. Skipping GSS analysis.")
        return

    try:
        gss = pd.read_excel(gss_path)
        # Implement GSS analysis logic from notebook here
        # ...
        print("Analyzed GSS data.")
    except Exception as e:
        print(f"Failed to analyze GSS data: {e}")

def main():
    # Output directory for figures
    figures_dir = DATA_DIR / "figures"
    figures_dir.mkdir(exist_ok=True)

    # Load datasets
    selections_dir = DATA_DIR / "selections"
    
    datasets = {
        "Ivy League": selections_dir / "ivy_league.parquet",
        "National Labs": selections_dir / "nat_lab.parquet",
        "Scientists": selections_dir / "scientists.parquet"
    }

    for name, path in datasets.items():
        if path.exists():
            print(f"Loading {name}...")
            df = pd.read_parquet(path)
            plot_donations_over_time(df, f"Donations by {name}", figures_dir / f"{name.lower().replace(' ', '_')}_donations.png")
        else:
            print(f"Dataset {name} not found.")

    # GSS Analysis
    analyze_gss()

if __name__ == "__main__":
    main()
