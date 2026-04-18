"""Download FEC bulk data files (individual contributions + committee master)."""

import zipfile
import io
import os
import glob
import requests
from tqdm import tqdm
from config import FEC_BULK_BASE, ALL_CYCLES, RAW_DIR, parse_cycle_args


def download_file(url, dest_path):
    """Stream-download a file with progress bar. Skip if already exists."""
    if dest_path.exists():
        print(f"  Already exists: {dest_path.name} ({dest_path.stat().st_size / 1e6:.1f} MB)")
        return
    print(f"  Downloading {url} ...")
    resp = requests.get(url, stream=True, timeout=300)
    resp.raise_for_status()
    total = int(resp.headers.get("content-length", 0))
    with open(dest_path, "wb") as f:
        with tqdm(total=total, unit="B", unit_scale=True, desc=dest_path.name) as pbar:
            for chunk in resp.iter_content(chunk_size=1024 * 1024):
                f.write(chunk)
                pbar.update(len(chunk))


def extract_zip(zip_path, extract_dir):
    """Extract a ZIP file. Skip if target files already exist."""
    # Check if already extracted
    existing = glob.glob(str(extract_dir / "*.txt"))
    if existing:
        print(f"  Already extracted: {[os.path.basename(f) for f in existing]}")
        return
    print(f"  Extracting {zip_path.name} ...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_dir)
    extracted = glob.glob(str(extract_dir / "*.txt"))
    print(f"  -> {[os.path.basename(f) for f in extracted]}")


def main():
    cycles = parse_cycle_args("Download FEC bulk data")
    print(f"Downloading cycles: {cycles}")
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    for cycle in cycles:
        yy = f"{cycle % 100:02d}"
        print(f"\n{'='*60}")
        print(f"Cycle {cycle} (suffix: {yy})")
        print(f"{'='*60}")

        # Individual contributions
        indiv_dir = RAW_DIR / f"indiv{yy}"
        indiv_dir.mkdir(exist_ok=True)
        indiv_zip = RAW_DIR / f"indiv{yy}.zip"
        indiv_url = f"{FEC_BULK_BASE}/{cycle}/indiv{yy}.zip"
        try:
            download_file(indiv_url, indiv_zip)
            extract_zip(indiv_zip, indiv_dir)
        except Exception as e:
            print(f"  ERROR downloading individual contributions: {e}")

        # Committee master
        cm_dir = RAW_DIR / f"cm{yy}"
        cm_dir.mkdir(exist_ok=True)
        cm_zip = RAW_DIR / f"cm{yy}.zip"
        cm_url = f"{FEC_BULK_BASE}/{cycle}/cm{yy}.zip"
        try:
            download_file(cm_url, cm_zip)
            extract_zip(cm_zip, cm_dir)
        except Exception as e:
            print(f"  ERROR downloading committee master: {e}")

    # Summary
    print(f"\n{'='*60}")
    print("Download summary:")
    print(f"{'='*60}")
    for cycle in cycles:
        yy = f"{cycle % 100:02d}"
        indiv_files = glob.glob(str(RAW_DIR / f"indiv{yy}" / "*.txt"))
        cm_files = glob.glob(str(RAW_DIR / f"cm{yy}" / "*.txt"))
        indiv_size = sum(os.path.getsize(f) for f in indiv_files) / 1e9
        cm_size = sum(os.path.getsize(f) for f in cm_files) / 1e6
        print(f"  {cycle}: indiv={indiv_size:.2f} GB, cm={cm_size:.1f} MB")


if __name__ == "__main__":
    main()
