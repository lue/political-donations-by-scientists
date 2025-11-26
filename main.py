import argparse
from src import download_fec, process_fec, scopus_lookup, analysis

def main():
    parser = argparse.ArgumentParser(description="Political Donations by Scientists Analysis Pipeline")
    parser.add_argument("--download", action="store_true", help="Download FEC data")
    parser.add_argument("--process", action="store_true", help="Process FEC data to Parquet")
    parser.add_argument("--lookup", action="store_true", help="Run Scopus author lookup")
    parser.add_argument("--analyze", action="store_true", help="Run analysis and generate figures")
    parser.add_argument("--all", action="store_true", help="Run all steps")
    
    args = parser.parse_args()
    
    if args.all or args.download:
        print("=== Step 1: Downloading Data ===")
        download_fec.main()
        
    if args.all or args.process:
        print("\n=== Step 2: Processing Data ===")
        process_fec.main()
        
    if args.all or args.lookup:
        print("\n=== Step 3: Scopus Lookup ===")
        scopus_lookup.main()
        
    if args.all or args.analyze:
        print("\n=== Step 4: Analysis ===")
        analysis.main()

    if not any([args.download, args.process, args.lookup, args.analyze, args.all]):
        parser.print_help()

if __name__ == "__main__":
    main()
