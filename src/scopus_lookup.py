import requests
import json
import time
import numpy as np
import pandas as pd
from pathlib import Path
from unidecode import unidecode
from tqdm import tqdm
from src.config import DATA_DIR, SCOPUS_API_KEYS

class ScopusLookup:
    def __init__(self, output_dir=None):
        self.output_dir = output_dir or DATA_DIR / "data_academics"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.api_keys = SCOPUS_API_KEYS
        self.current_key_idx = 0

    def get_api_key(self):
        """Rotate through API keys."""
        key = self.api_keys[self.current_key_idx]
        self.current_key_idx = (self.current_key_idx + 1) % len(self.api_keys)
        return key

    def clean_name(self, s):
        """Clean name string as per original notebook logic."""
        if not isinstance(s, str):
            return ""
        s = unidecode(s)
        s = s.upper()
        for char in ['.', '`', '"', "'", '*', '?', '\\\\']:
            s = s.replace(char, '')
        s = s.replace('/', ' ')
        
        parts = s.split(' ')
        # Remove titles
        titles = ['MS', 'MR', 'Mr', 'MRS', 'DR', 'PHD', '']
        parts = [p for p in parts if p not in titles]
        
        return ' '.join(parts)

    def split_name(self, s):
        """Split name into last and first."""
        parts = s.split(',')
        if len(parts) > 1:
            return parts[0].strip(), parts[1].strip()
        else:
            return '', ''

    def get_auth_data(self, lname, fname):
        """Query Scopus API."""
        api_key = self.get_api_key()
        url = f"https://api.elsevier.com/content/search/author"
        params = {
            'query': f"authlast({lname}) and authfirst({fname})",
            'apiKey': api_key,
            'httpAccept': 'application/json'
        }
        
        try:
            resp = requests.get(url, params=params, timeout=10)
            if resp.status_code == 200:
                return resp.json()
            elif resp.status_code == 429:
                # Rate limit, wait and try next key
                time.sleep(1)
                return self.get_auth_data(lname, fname)
            else:
                return {'error-response': resp.status_code, 'message': resp.text}
        except Exception as e:
            return {'service-error': str(e)}

    def process_names(self, names_df):
        """Process a DataFrame of names."""
        # Unique names
        unique_names = names_df['NAME'].unique()
        
        # Clean names
        cleaned_names = [self.clean_name(n) for n in unique_names]
        cleaned_names = np.unique(cleaned_names)
        cleaned_names = [n for n in cleaned_names if n != '']
        
        # Split names
        split_names = [self.split_name(n) for n in cleaned_names]
        split_names = [n for n in split_names if n[0] != '']
        
        print(f"Found {len(split_names)} unique names to process.")
        
        for lname, fname in tqdm(split_names):
            filename = self.output_dir / f"{lname}, {fname}.json"
            
            if not filename.exists():
                data = self.get_auth_data(lname, fname)
                
                # Check for errors before saving
                if 'error-response' not in data and 'service-error' not in data:
                    with open(filename, 'w', encoding='utf-8') as f:
                        json.dump(data, f, ensure_ascii=False, indent=4)
                
                # Be nice to the API
                time.sleep(0.1)

def main():
    # Example usage: Load scientists parquet and run lookup
    scientists_path = DATA_DIR / "selections" / "scientists.parquet"
    if not scientists_path.exists():
        print("Scientists data not found. Run process_fec.py first.")
        return

    df = pd.read_parquet(scientists_path)
    lookup = ScopusLookup()
    lookup.process_names(df)

if __name__ == "__main__":
    main()
