import os
import requests
import zipfile
import io
from pathlib import Path
from src.config import DATA_DIR, YEARS_SHORT, FEC_BASE_URL

from tqdm import tqdm

def download_file(url, dest_folder, extract=True, check_file=None):
    """
    Download a file from a URL and optionally extract it if it's a zip file.
    If check_file is provided and exists in dest_folder, download is skipped.
    """
    dest_folder = Path(dest_folder)
    dest_folder.mkdir(parents=True, exist_ok=True)
    
    if check_file and (dest_folder / check_file).exists():
        print(f"File {check_file} already exists in {dest_folder}. Skipping.")
        return
    
    filename = url.split('/')[-1]
    print(f"Downloading {filename} from {url}...")
    
    try:
        response = requests.get(url, stream=True)
        response.raise_for_status()
        
        # Download to disk first
        zip_path = dest_folder / filename
        
        # Remove partial file if it exists to ensure fresh download
        if zip_path.exists():
            zip_path.unlink()
            
        try:
            response = requests.get(url, stream=True)
            response.raise_for_status()
            
            total_size = int(response.headers.get('content-length', 0))
            
            with open(zip_path, 'wb') as f, tqdm(
                desc=f"Downloading {filename}",
                total=total_size,
                unit='iB',
                unit_scale=True,
                unit_divisor=1024,
            ) as bar:
                for chunk in response.iter_content(chunk_size=8192):
                    size = f.write(chunk)
                    bar.update(size)
                        
        except requests.exceptions.RequestException as e:
            print(f"Network error downloading {url}: {e}")
            if zip_path.exists():
                zip_path.unlink()
            return # Don't try to extract if download failed
        
        if filename.endswith('.zip') and extract:
            print(f"Extracting {filename}...")
            try:
                with zipfile.ZipFile(zip_path) as z:
                    # Use tqdm for extraction progress
                    members = z.infolist()
                    for member in tqdm(members, desc="Extracting", unit="file"):
                        z.extract(member, dest_folder)
            finally:
                # Remove zip file after extraction to save space
                zip_path.unlink()
                print(f"Removed {filename}")
        else:
            print(f"Saved to {zip_path}")
            
    except Exception as e:
        print(f"Failed to download {url}: {e}")

def download_headers():
    """Download header files."""
    headers = [
        "indiv_header_file.csv",
        "cm_header_file.csv",
        "cn_header_file.csv"
    ]
    header_base_url = "https://www.fec.gov/files/bulk-downloads/data_dictionaries"
    
    for header in headers:
        download_file(f"{header_base_url}/{header}", DATA_DIR, extract=False, check_file=header)

def download_year_data(year_short):
    """
    Download data for a specific year (2-digit string).
    Note: FEC URLs use 4-digit year for the folder, but 2-digit for the file.
    e.g. https://www.fec.gov/files/bulk-downloads/1980/indiv80.zip
    """
    # Convert 2-digit year to 4-digit year for URL construction
    # Pivot year is usually 19xx for >22 (conceptually) but here we know the range 1980-2022
    # 80-99 -> 1980-1999
    # 00-22 -> 2000-2022
    if int(year_short) < 50:
        year_full = f"20{year_short}"
    else:
        year_full = f"19{year_short}"
        
    # Indiv data
    # URL: .../1980/indiv80.zip
    # Target dir: data/indiv80/
    indiv_url = f"{FEC_BASE_URL}/{year_full}/indiv{year_short}.zip"
    download_file(indiv_url, DATA_DIR / f"indiv{year_short}", check_file="itcont.txt")
    
    # Committee Master
    # URL: .../1980/cm80.zip
    # Target dir: data/cm80/
    cm_url = f"{FEC_BASE_URL}/{year_full}/cm{year_short}.zip"
    download_file(cm_url, DATA_DIR / f"cm{year_short}", check_file="cm.txt")
    
    # Candidate Master
    # URL: .../1980/cn80.zip
    # Target dir: data/cn80/
    cn_url = f"{FEC_BASE_URL}/{year_full}/cn{year_short}.zip"
    download_file(cn_url, DATA_DIR / f"cn{year_short}", check_file="cn.txt")

def main():
    print("Starting data download...")
    download_headers()
    
    for year in YEARS_SHORT:
        print(f"Processing year {year}...")
        download_year_data(year)
    
    print("Download complete.")

if __name__ == "__main__":
    main()
