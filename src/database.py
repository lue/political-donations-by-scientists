import duckdb
from pathlib import Path
from src.config import DATA_DIR

DB_PATH = DATA_DIR / "fec.duckdb"

def get_connection():
    """Get a connection to the DuckDB database."""
    return duckdb.connect(str(DB_PATH))

def init_db():
    """Initialize the database schema."""
    con = get_connection()
    
    # Create tables if they don't exist
    # Individual Contributions
    con.execute("""
        CREATE TABLE IF NOT EXISTS individual_contributions (
            CMTE_ID VARCHAR,
            AMNDT_IND VARCHAR,
            RPT_TP VARCHAR,
            TRANSACTION_PGI VARCHAR,
            IMAGE_NUM VARCHAR,
            TRANSACTION_TP VARCHAR,
            ENTITY_TP VARCHAR,
            NAME VARCHAR,
            CITY VARCHAR,
            STATE VARCHAR,
            ZIP_CODE VARCHAR,
            EMPLOYER VARCHAR,
            OCCUPATION VARCHAR,
            TRANSACTION_DT VARCHAR,
            TRANSACTION_AMT DOUBLE,
            OTHER_ID VARCHAR,
            TRAN_ID VARCHAR,
            FILE_NUM VARCHAR,
            MEMO_CD VARCHAR,
            MEMO_TEXT VARCHAR,
            SUB_ID VARCHAR,
            YEAR VARCHAR
        )
    """)
    
    # Committee Master
    con.execute("""
        CREATE TABLE IF NOT EXISTS committees (
            CMTE_ID VARCHAR,
            CMTE_NM VARCHAR,
            TRES_NM VARCHAR,
            CMTE_ST1 VARCHAR,
            CMTE_ST2 VARCHAR,
            CMTE_CITY VARCHAR,
            CMTE_ST VARCHAR,
            CMTE_ZIP VARCHAR,
            CMTE_DSGN VARCHAR,
            CMTE_TP VARCHAR,
            CMTE_PTY_AFFILIATION VARCHAR,
            CMTE_FILING_FREQ VARCHAR,
            ORG_TP VARCHAR,
            CONNECTED_ORG_NM VARCHAR,
            CAND_ID VARCHAR,
            YEAR VARCHAR
        )
    """)
    
    con.close()

def ingest_year(year_short, headers):
    """Ingest data for a specific year into DuckDB."""
    con = get_connection()
    
    # Paths
    indiv_path = DATA_DIR / f"indiv{year_short}" / "itcont.txt"
    cm_path = DATA_DIR / f"cm{year_short}" / "cm.txt"
    
    if not indiv_path.exists() or not cm_path.exists():
        print(f"Data missing for year {year_short}, skipping.")
        return

    print(f"Ingesting year {year_short} into DuckDB...")
    
    # Ingest Committees
    # Using read_csv_auto or COPY FROM
    # FEC files are pipe-delimited, no header
    # We need to specify columns or let DuckDB infer, but inference might fail on schema mismatch across years if we are not careful.
    # Safe bet: read as CSV with specific columns matching our table, or just load all as varchar then cast?
    # DuckDB's CSV reader is very powerful.
    
    # We add a YEAR column to distinguish data
    # It's easier to load into a temp table, add year, then insert.
    
    try:
        # Committees
        # Construct columns struct for read_csv
        # We assume the order in headers['cm'] matches the file
        cm_columns = {col: 'VARCHAR' for col in headers.get('cm')}
        
        con.execute(f"""
            INSERT INTO committees 
            SELECT 
                CMTE_ID,
                CMTE_NM,
                TRES_NM,
                CMTE_ST1,
                CMTE_ST2,
                CMTE_CITY,
                CMTE_ST,
                CMTE_ZIP,
                CMTE_DSGN,
                CMTE_TP,
                CMTE_PTY_AFFILIATION,
                CMTE_FILING_FREQ,
                ORG_TP,
                CONNECTED_ORG_NM,
                CAND_ID,
                '{year_short}' as YEAR
            FROM read_csv('{cm_path}', delim='|', header=False, columns={cm_columns}, nullstr='nan', quote='', escape='', ignore_errors=True)
        """)
        
        # Individual Contributions
        # Construct columns struct
        # We need to be careful about types. Let's load all as VARCHAR then cast specific ones if needed, 
        # or specify types in columns struct.
        # TRANSACTION_AMT should be DOUBLE.
        indiv_header = headers.get('indiv')
        indiv_columns = {}
        for col in indiv_header:
            if col == 'TRANSACTION_AMT':
                indiv_columns[col] = 'DOUBLE'
            else:
                indiv_columns[col] = 'VARCHAR'
                
        con.execute(f"""
            INSERT INTO individual_contributions 
            SELECT 
                CMTE_ID,
                AMNDT_IND,
                RPT_TP,
                TRANSACTION_PGI,
                IMAGE_NUM,
                TRANSACTION_TP,
                ENTITY_TP,
                NAME,
                CITY,
                STATE,
                ZIP_CODE,
                EMPLOYER,
                OCCUPATION,
                TRANSACTION_DT,
                TRANSACTION_AMT,
                OTHER_ID,
                TRAN_ID,
                FILE_NUM,
                MEMO_CD,
                MEMO_TEXT,
                SUB_ID,
                '{year_short}' as YEAR
            FROM read_csv('{indiv_path}', delim='|', header=False, columns={indiv_columns}, nullstr='nan', quote='', escape='', ignore_errors=True)
        """)
        
        print(f"Ingested year {year_short}.")
        
    except Exception as e:
        print(f"Error ingesting year {year_short}: {e}")
    finally:
        con.close()

def create_views():
    """Create views for filtered data."""
    con = get_connection()
    
    # View: Contributions with Committee Info
    con.execute("""
        CREATE OR REPLACE VIEW full_contributions AS
        SELECT 
            i.*,
            c.CMTE_NM,
            c.CMTE_PTY_AFFILIATION
        FROM individual_contributions i
        LEFT JOIN committees c ON i.CMTE_ID = c.CMTE_ID AND i.YEAR = c.YEAR
    """)
    
    con.close()

def query_ivy_league():
    con = get_connection()
    employers = [
        'Brown University', 'Columbia University', 'Cornell University', 'Dartmouth College',
        'Harvard University', 'University of Pennsylvania', 'Princeton University', 'Yale University'
    ]
    # Construct SQL OR clause
    # Using ILIKE for case-insensitive matching
    conditions = " OR ".join([f"EMPLOYER ILIKE '%{emp}%'" for emp in employers])
    
    df = con.execute(f"""
        SELECT * FROM full_contributions
        WHERE {conditions}
    """).fetchdf()
    con.close()
    return df

def query_national_labs():
    con = get_connection()
    employers = [
        'Ames Laboratory', 'Argonne National Laboratory', 'Argonne',
        'Brookhaven National Laboratory', 'Fermi National Accelerator Laboratory', 'Fermilab',
        'Frederick National Laboratory for Cancer Research', 'Idaho National Laboratory',
        'Lawrence Berkeley National Laboratory', 'Lawrence Livermore National Laboratory',
        'Los Alamos National Laboratory', 'National Energy Technology Laboratory',
        'National Renewable Energy Laboratory', 'Oak Ridge National Laboratory',
        'Pacific Northwest National Laboratory', 'Princeton Plasma Physics Laboratory',
        'Sandia National Laboratory', 'Savannah River National Laboratory',
        'SLAC National Accelerator Laboratory', 'Thomas Jefferson National Accelerator Facility'
    ]
    conditions = " OR ".join([f"EMPLOYER ILIKE '%{emp}%'" for emp in employers])
    
    df = con.execute(f"""
        SELECT * FROM full_contributions
        WHERE {conditions}
    """).fetchdf()
    con.close()
    return df

def query_scientists():
    con = get_connection()
    occupations = ['professor', 'faculty', 'SCIENTIST', 'LECTURER']
    conditions = " OR ".join([f"OCCUPATION ILIKE '%{occ}%'" for occ in occupations])
    
    df = con.execute(f"""
        SELECT * FROM full_contributions
        WHERE {conditions}
    """).fetchdf()
    con.close()
    return df
