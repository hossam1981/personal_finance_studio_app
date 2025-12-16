
"""
ETL (Extract, Transform, Load) functions for the Personal Finance Studio app.
"""

import pandas as pd
import hashlib
import logging
from io import BytesIO
import pdfplumber
import pytesseract
from pdf2image import convert_from_bytes
from pdf2image.exceptions import PDFInfoNotInstalledError
import re
import streamlit as st
import os

# Try to import specialized libraries (optional)
TABULA_AVAILABLE = False
try:
    import tabula
    TABULA_AVAILABLE = True
    logger.info("tabula-py is available for table extraction")
except ImportError:
    logger = logging.getLogger(__name__)
    logger.info("tabula-py not installed. Install with: pip install tabula-py (requires Java)")
except Exception as e:
    logger = logging.getLogger(__name__)
    logger.warning(f"tabula-py import failed: {e}. It requires Java to be installed.")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Poppler path - update this if your Poppler is in a different location
POPPLER_PATH = r"C:\Users\A854031\Downloads\Release-25.12.0-0\poppler-25.12.0\Library\bin"

# Tesseract path - will try to auto-detect if not in PATH
TESSERACT_PATH = None  # Can be set to specific path like r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def _find_tesseract():
    """
    Tries to find Tesseract executable in common locations.
    """
    # Common Tesseract installation paths on Windows
    common_paths = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        r"C:\Users\{}\AppData\Local\Programs\Tesseract-OCR\tesseract.exe".format(os.getenv('USERNAME', '')),
    ]
    
    # First, try to use it from PATH
    try:
        pytesseract.get_tesseract_version()
        logger.info("Tesseract found in PATH")
        return None  # None means use default PATH
    except:
        pass
    
    # Try common installation paths
    for path in common_paths:
        if os.path.exists(path):
            logger.info(f"Found Tesseract at: {path}")
            return path
    
    return None


def _ocr_and_extract_transactions(file_bytes):
    """
    Uses OCR to extract text from a PDF and then intelligently finds transactions.
    Uses multiple strategies and flexible pattern matching.
    """
    logger.info("Starting OCR process...")
    
    # Try to find Tesseract if not already configured
    global TESSERACT_PATH
    if TESSERACT_PATH is None:
        TESSERACT_PATH = _find_tesseract()
    
    # Configure Tesseract path if found
    if TESSERACT_PATH:
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
    
    # Use the direct Poppler path if it exists, otherwise try default
    try:
        if os.path.exists(POPPLER_PATH):
            logger.info(f"Using Poppler from: {POPPLER_PATH}")
            images = convert_from_bytes(file_bytes, poppler_path=POPPLER_PATH)
        else:
            logger.info("Trying to use Poppler from PATH...")
            images = convert_from_bytes(file_bytes)
    except Exception as e:
        logger.error(f"Error converting PDF to images: {e}")
        # Try alternative Poppler paths
        alternative_poppler_paths = [
            r"C:\poppler\bin",
            r"C:\Program Files\poppler\bin",
        ]
        images = None
        for alt_path in alternative_poppler_paths:
            if os.path.exists(alt_path):
                try:
                    logger.info(f"Trying alternative Poppler path: {alt_path}")
                    images = convert_from_bytes(file_bytes, poppler_path=alt_path)
                    break
                except:
                    continue
        if images is None:
            raise Exception(f"Could not convert PDF to images. Poppler not found. Error: {e}")
    
    logger.info(f"Converting {len(images)} PDF pages to images for OCR...")
    full_text = ""
    for i, img in enumerate(images):
        logger.info(f"Processing page {i + 1}/{len(images)}...")
        # Use optimized OCR config for financial documents
        custom_config = r'--oem 3 --psm 6 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.,/-$€£ '
        try:
            page_text = pytesseract.image_to_string(img, config=custom_config)
        except:
            page_text = pytesseract.image_to_string(img)
        full_text += page_text + "\n"
    
    logger.info(f"OCR extracted {len(full_text)} characters of text")

    # Store full text for debugging in session state
    if hasattr(st, 'session_state'):
        st.session_state._last_ocr_text = full_text

    # Multiple flexible regex patterns to handle different transaction formats
    patterns = [
        # Pattern 1: Date, description, amount (standard format)
        re.compile(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s+(.+?)\s+([-+]?[$€£]?\s*[\d,]+\.?\d{0,2})'),
        # Pattern 2: Date with spaces, description, amount
        re.compile(r'(\d{1,2}\s+[/-]\s+\d{1,2}\s+[/-]\s+\d{2,4})\s+(.+?)\s+([-+]?[\d,]+\.?\d{0,2})'),
        # Pattern 3: Date, amount, description (reversed)
        re.compile(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s+([-+]?[\d,]+\.?\d{0,2})\s+(.+?)'),
        # Pattern 4: Just date and amount (minimal)
        re.compile(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}).*?([-+]?[\d,]+\.?\d{0,2})\s*$'),
        # Pattern 5: Date in DD-MMM-YYYY or MMM DD YYYY format (e.g., "Nov 04 2025" or "04-Nov-2025")
        re.compile(r'(\d{1,2}[-]\s*\w{3}[-]\s*\d{2,4}|\w{3}\s+\d{1,2}\s+\d{2,4})\s+(.+?)\s+([-+]?[\d,]+\.?\d{0,2})'),
        # Pattern 6: Date with year first (YYYY-MM-DD or YYYY/MM/DD)
        re.compile(r'(\d{4}[/-]\d{1,2}[/-]\d{1,2})\s+(.+?)\s+([-+]?[\d,]+\.?\d{0,2})'),
        # Pattern 7: Amount with parentheses (negative)
        re.compile(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\w{3}\s+\d{1,2}\s+\d{2,4})\s+(.+?)\s+\(([\d,]+\.?\d{0,2})\)'),
        # Pattern 8: MMM DD format (e.g., "Nov 04")
        re.compile(r'(\w{3}\s+\d{1,2})\s+(.+?)\s+([-+]?[\d,]+\.?\d{0,2})'),
        # Pattern 9: Look for lines with multiple numbers (likely transaction lines)
        re.compile(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\w{3}\s+\d{1,2}\s+\d{2,4}|\w{3}\s+\d{1,2}).*?([-+]?[\d,]+\.?\d{2})\s*$'),
    ]
    
    transactions = []
    seen_transactions = set()
    
    # Process line by line
    lines = full_text.split('\n')
    for line_num, line in enumerate(lines):
        line = line.strip()
        if not line or len(line) < 8:  # Skip very short lines
            continue
        
        # Skip header/footer lines (common words in statements)
        skip_words = ['page', 'statement', 'balance', 'account number', 'total', 'summary', 'date', 'description', 'amount']
        if any(skip_word in line.lower() for skip_word in skip_words):
            if line_num < 3 or line_num > len(lines) - 3:  # Only skip if near top/bottom
                continue
        
        # Try each pattern
        match = None
        matched_pattern = None
        for pattern in patterns:
            match = pattern.search(line)
            if match:
                matched_pattern = pattern
                break
        
        if match:
            groups = match.groups()
            try:
                date_raw = groups[0].strip()
                
                # Normalize date format - handle various formats
                # Convert "Nov 04 2025" to "11/04/2025" or keep as is for parsing
                date = date_raw
                # Try to normalize month names
                month_map = {
                    'jan': '01', 'feb': '02', 'mar': '03', 'apr': '04', 'may': '05', 'jun': '06',
                    'jul': '07', 'aug': '08', 'sep': '09', 'oct': '10', 'nov': '11', 'dec': '12'
                }
                for month_name, month_num in month_map.items():
                    if month_name in date_raw.lower():
                        # Try to convert "Nov 04 2025" to "11/04/2025"
                        date_match = re.search(r'(\w{3})\s+(\d{1,2})\s+(\d{2,4})', date_raw, re.IGNORECASE)
                        if date_match:
                            month_str, day, year = date_match.groups()
                            if month_str.lower()[:3] in month_map:
                                date = f"{month_map[month_str.lower()[:3]]}/{day.zfill(2)}/{year}"
                                break
                
                # Extract amount and description based on pattern
                if len(groups) == 3:
                    if matched_pattern == patterns[2]:  # Reversed format
                        amount_str = groups[1].strip()
                        description = groups[2].strip()
                    elif matched_pattern == patterns[6]:  # Parentheses format
                        description = groups[1].strip()
                        amount_str = f"-{groups[2].strip()}"  # Negative amount
                    else:
                        description = groups[1].strip()
                        amount_str = groups[2].strip()
                elif len(groups) == 2:
                    # Pattern 4 or 9 - minimal format, extract description from context
                    amount_str = groups[1].strip()
                    description = "Transaction"
                    # Try to get description from previous or next line
                    if line_num > 0 and len(lines[line_num - 1].strip()) > 5:
                        prev_line = lines[line_num - 1].strip()
                        # Check if previous line doesn't look like a date/transaction
                        if not re.search(r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\w{3}\s+\d{1,2}', prev_line):
                            description = prev_line[:100]
                    # Also try to extract from current line
                    if description == "Transaction" and date_raw in line:
                        parts = line.split(date_raw, 1)
                        if len(parts) > 1:
                            remaining = parts[1]
                            # Remove the amount part
                            remaining = re.sub(r'[-+]?[\d,]+\.?\d{0,2}\s*$', '', remaining).strip()
                            if remaining:
                                description = remaining[:100]
                else:
                    continue
                
                # Clean description
                description = re.sub(r'\s+', ' ', description).strip()
                if len(description) > 200:
                    description = description[:200]
                
                # Clean and parse amount
                amount_clean = re.sub(r'[$,€£\s]', '', amount_str)
                # Handle negative amounts
                is_negative = amount_clean.startswith('-') or amount_str.strip().startswith('(')
                amount_clean = amount_clean.replace('(', '').replace(')', '')
                
                try:
                    amount = float(amount_clean)
                    if is_negative or (amount_str.strip().endswith(')') and not amount_str.strip().startswith('(')):
                        amount = -abs(amount)
                except ValueError:
                    continue
                
                # Validate date format
                try:
                    test_date = pd.to_datetime(date, errors='coerce')
                    if pd.isna(test_date):
                        # Try alternative date formats
                        date_formats = ['%m/%d/%Y', '%d/%m/%Y', '%m-%d-%Y', '%d-%m-%Y', '%Y-%m-%d', '%m/%d/%y', '%d/%m/%y']
                        for fmt in date_formats:
                            try:
                                test_date = pd.to_datetime(date, format=fmt)
                                break
                            except:
                                continue
                        if pd.isna(test_date):
                            continue
                except:
                    continue
                
                # Create unique key to avoid duplicates
                trans_key = (date, description[:50], round(amount, 2))
                if trans_key not in seen_transactions:
                    seen_transactions.add(trans_key)
                    transactions.append({
                        'Date': date,
                        'Description': description,
                        'Amount': amount
                    })
            except Exception as e:
                logger.debug(f"Error parsing line: {line[:50]}... Error: {e}")
                continue
            
    if not transactions:
        logger.warning("OCR ran, but no transactions matching the pattern were found.")
        logger.info(f"First 1000 characters of extracted text:\n{full_text[:1000]}")
        return pd.DataFrame()
        
    logger.info(f"Found {len(transactions)} transactions via OCR.")
    return pd.DataFrame(transactions)


def ingest_files(uploaded_files):
    """
    Ingests data from uploaded files (CSV, XLSX, PDF).
    """
    all_dfs = []
    for file in uploaded_files:
        try:
            if file.name.lower().endswith(".csv"):
                df = pd.read_csv(file)
            elif file.name.lower().endswith(".xlsx"):
                df = pd.read_excel(file)
            elif file.name.lower().endswith(".pdf"):
                logger.info(f"Processing PDF file: {file.name}")
                file.seek(0)
                file_bytes = file.read()
                
                # Try multiple extraction methods in order of preference
                df = pd.DataFrame()
                
                # Method 1: Try tabula-py for table extraction (best for structured PDFs)
                if TABULA_AVAILABLE:
                    try:
                        logger.info("Attempting table extraction with tabula-py...")
                        # Save file temporarily for tabula
                        import tempfile
                        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp_file:
                            tmp_file.write(file_bytes)
                            tmp_path = tmp_file.name
                        
                        try:
                            # Extract all tables from PDF
                            tables = tabula.read_pdf(tmp_path, pages='all', multiple_tables=True, silent=True)
                            if tables:
                                logger.info(f"Tabula extracted {len(tables)} table(s)")
                                # Combine all tables
                                df = pd.concat(tables, ignore_index=True)
                                df.dropna(how='all', inplace=True)
                                logger.info(f"Successfully extracted {len(df)} rows using tabula-py")
                        finally:
                            # Clean up temp file
                            try:
                                os.unlink(tmp_path)
                            except:
                                pass
                    except Exception as e:
                        logger.warning(f"Tabula extraction failed: {e}")
                
                # Method 2: Try pdfplumber for direct text/table extraction
                if df.empty:
                    try:
                        logger.info("Attempting extraction with pdfplumber...")
                        pdf_file = BytesIO(file_bytes)
                        with pdfplumber.open(pdf_file) as pdf:
                            all_tables = []
                            for i, page in enumerate(pdf.pages):
                                # Try extracting tables
                                tables = page.extract_tables()
                                if tables:
                                    for table in tables:
                                        if table and len(table) > 1:
                                            # Use first row as header
                                            header = table[0] if table[0] else None
                                            data = table[1:] if header else table
                                            if header:
                                                df_temp = pd.DataFrame(data, columns=header)
                                            else:
                                                df_temp = pd.DataFrame(data)
                                            df_temp.dropna(how='all', inplace=True)
                                            if not df_temp.empty:
                                                all_tables.append(df_temp)
                            
                            if all_tables:
                                df = pd.concat(all_tables, ignore_index=True)
                                logger.info(f"Successfully extracted {len(df)} rows using pdfplumber")
                    except Exception as e:
                        logger.warning(f"Pdfplumber extraction failed: {e}")
                
                # Method 3: Fall back to OCR if table extraction failed
                if df.empty:
                    logger.info("Table extraction failed. Falling back to OCR...")
                    try:
                        df = _ocr_and_extract_transactions(file_bytes)
                        if df.empty:
                            logger.warning("OCR completed but no transactions were extracted.")
                            st.warning("OCR completed but no transactions were found. The PDF might not contain recognizable transaction data, or the format might need adjustment.")
                    except pytesseract.TesseractNotFoundError as e:
                        error_msg = "Tesseract is not installed or not in your PATH."
                        logger.error(f"{error_msg} Error: {e}")
                        st.error(error_msg)
                        st.info("Please install Tesseract from: https://github.com/UB-Mannheim/tesseract/wiki")
                        st.info("Or update the TESSERACT_PATH in etl.py if Tesseract is installed in a non-standard location.")
                        return pd.DataFrame()
                    except PDFInfoNotInstalledError as e:
                        error_msg = "Poppler is not installed or not accessible."
                        logger.error(f"{error_msg} Error: {e}")
                        st.error(error_msg)
                        st.info(f"Current Poppler path: {POPPLER_PATH}")
                        if not os.path.exists(POPPLER_PATH):
                            st.warning(f"Poppler path does not exist: {POPPLER_PATH}")
                            st.info("Please download Poppler from: https://github.com/oschwartz10612/poppler-windows/releases/")
                            st.info("Or update the POPPLER_PATH in etl.py to point to your Poppler installation.")
                        return pd.DataFrame()
                    except Exception as e:
                        error_msg = f"An unexpected error occurred during OCR processing: {str(e)}"
                        logger.error(error_msg)
                        import traceback
                        logger.error(traceback.format_exc())
                        st.error(error_msg)
                        st.info("Check the terminal logs for more details. You may need to adjust OCR settings or file format.")
                        return pd.DataFrame()
            else:
                logger.error(f"Unsupported file format: {file.name}")
                continue
            all_dfs.append(df)
        except Exception as e:
            logger.error(f"Error processing file {file.name}: {e}")
    if not all_dfs:
        return pd.DataFrame()
    return pd.concat(all_dfs, ignore_index=True)


def _find_and_rename_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Tries to automatically find and rename standard columns based on common keywords.
    """
    # Convert all column names to lowercase strings, handling None values
    df.columns = [str(c).lower().strip() if c is not None else f'col_{i}' for i, c in enumerate(df.columns)]
    
    rename_map = {}
    
    # Expanded list of possible column name variations
    date_cols = ['date', 'transaction date', 'posting date', 'trans date', 'value date', 'posted date', 
                 'transaction_date', 'posting_date', 'trans_date', 'value_date', 'posted_date']
    desc_cols = ['description', 'details', 'narrative', 'memo', 'particulars', 'transaction details',
                 'transaction_description', 'description of transaction', 'narration', 'remarks']
    amount_cols = ['amount', 'value', 'transaction amount', 'amount (usd)', 'amount(usd)', 
                   'transaction_amount', 'amount_usd', 'balance', 'transaction_amount']
    debit_cols = ['debit', 'withdrawal', 'dr', 'withdraw', 'debit amount', 'debit_amount']
    credit_cols = ['credit', 'deposit', 'cr', 'dep', 'credit amount', 'credit_amount']

    # Track which standard columns we've already assigned to avoid duplicates
    assigned_cols = {'date': False, 'description': False, 'amount': False, 'debit': False, 'credit': False}
    
    for col in df.columns:
        col_lower = col.lower().strip()
        # Check for date columns (only assign to first match)
        if not assigned_cols['date'] and any(d_col in col_lower for d_col in date_cols):
            rename_map[col] = 'date'
            assigned_cols['date'] = True
        # Check for description columns (only assign to first match)
        elif not assigned_cols['description'] and any(d_col in col_lower for d_col in desc_cols):
            rename_map[col] = 'description'
            assigned_cols['description'] = True
        # Check for amount columns (only assign to first match)
        elif not assigned_cols['amount'] and any(a_col in col_lower for a_col in amount_cols):
            rename_map[col] = 'amount'
            assigned_cols['amount'] = True
        # Check for debit columns (only assign to first match)
        elif not assigned_cols['debit'] and any(d_col in col_lower for d_col in debit_cols):
            rename_map[col] = 'debit'
            assigned_cols['debit'] = True
        # Check for credit columns (only assign to first match)
        elif not assigned_cols['credit'] and any(c_col in col_lower for c_col in credit_cols):
            rename_map[col] = 'credit'
            assigned_cols['credit'] = True
            
    df.rename(columns=rename_map, inplace=True)
    return df

def normalize_transactions(df: pd.DataFrame, account_type: str = "bank_account"):
    """
    Normalizes transactions into a unified schema by attempting
    to automatically detect relevant columns.
    
    Args:
        df: DataFrame with raw transaction data
        account_type: "bank_account" or "credit_card" - determines how amounts are interpreted
    """
    if df.empty:
        return pd.DataFrame()
    
    # Handle duplicate column names by renaming them
    if df.columns.duplicated().any():
        logger.warning("Found duplicate column names, renaming duplicates...")
        cols = pd.Series(df.columns)
        for dup in cols[cols.duplicated()].unique():
            dup_indices = cols[cols == dup].index.tolist()
            cols.iloc[dup_indices] = [dup if i == 0 else f"{dup}_{i}" for i in range(len(dup_indices))]
        df.columns = cols
    
    # Remove empty column names
    df.columns = [col if col and str(col).strip() else f"col_{i}" for i, col in enumerate(df.columns)]
    
    df = _find_and_rename_columns(df)
    
    # Check for duplicate columns again after renaming (in case _find_and_rename_columns created duplicates)
    if df.columns.duplicated().any():
        logger.warning("Found duplicate column names after renaming, fixing...")
        cols = pd.Series(df.columns)
        new_cols = []
        seen = {}
        for col in cols:
            if col in seen:
                seen[col] += 1
                new_cols.append(f"{col}_{seen[col]}")
            else:
                seen[col] = 0
                new_cols.append(col)
        df.columns = new_cols
        # If we have multiple 'date' columns, keep the first one and drop the rest
        if 'date' in df.columns:
            date_cols = [col for col in df.columns if col == 'date' or col.startswith('date_')]
            if len(date_cols) > 1:
                logger.info(f"Found multiple date columns: {date_cols}, keeping the first one")
                for col in date_cols[1:]:
                    df = df.drop(columns=[col])

    # If 'amount' column doesn't exist, try creating it from 'debit' and 'credit'
    if 'amount' not in df.columns and 'debit' in df.columns and 'credit' in df.columns:
        df['debit'] = pd.to_numeric(df['debit'], errors='coerce').fillna(0)
        df['credit'] = pd.to_numeric(df['credit'], errors='coerce').fillna(0)
        df['amount'] = df['credit'] - df['debit']
        
    required_cols = ['date', 'description', 'amount']
    if not all(col in df.columns for col in required_cols):
        missing_cols = [col for col in required_cols if col not in df.columns]
        logger.warning(f"Could not find required columns after normalization: {missing_cols}")
        logger.info(f"Available columns in DataFrame: {list(df.columns)}")
        logger.info(f"First few rows of data:\n{df.head()}")
        
        # Try to infer columns from data if column names don't match
        # Check if we have numeric columns that could be amounts
        numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
        if numeric_cols and 'amount' not in df.columns:
            logger.info(f"Found numeric columns that might be amounts: {numeric_cols}")
            # Use the first numeric column as amount if it looks like money
            if len(numeric_cols) > 0:
                df['amount'] = df[numeric_cols[0]]
                logger.info(f"Using '{numeric_cols[0]}' as amount column")
        
        # Also try to find amounts in string columns (might have $ or commas)
        if 'amount' not in df.columns:
            for col in df.select_dtypes(include=['object']).columns:
                try:
                    # Try to convert to numeric after cleaning
                    test_vals = df[col].astype(str).str.replace(r'[$,€£\s]', '', regex=True)
                    test_numeric = pd.to_numeric(test_vals, errors='coerce')
                    if test_numeric.notna().sum() > len(df) * 0.5:  # If more than 50% are numeric
                        df['amount'] = test_numeric
                        logger.info(f"Using '{col}' as amount column (after cleaning)")
                        break
                except:
                    pass
        
        # Check if we have text columns that could be descriptions
        text_cols = df.select_dtypes(include=['object']).columns.tolist()
        # Filter out empty column names and duplicates
        text_cols = [col for col in text_cols if col and col.strip() and col in df.columns]
        if text_cols and 'description' not in df.columns:
            # Use the longest text column as description
            # Safely calculate average length for each text column
            def get_avg_length(col_name):
                try:
                    if col_name not in df.columns:
                        return 0
                    col_series = df[col_name].fillna('').astype(str)
                    if len(col_series) > 0:
                        lengths = col_series.str.len()
                        if len(lengths) > 0:
                            return lengths.mean()
                    return 0
                except Exception as e:
                    logger.debug(f"Error calculating length for column '{col_name}': {e}")
                    return 0
            
            if text_cols:
                longest_col = max(text_cols, key=get_avg_length)
                df['description'] = df[longest_col].fillna('').astype(str)
                logger.info(f"Using '{longest_col}' as description column")
            else:
                df['description'] = 'Transaction'
                logger.info("No suitable text column found, using default description")
        
        # Check if we have date-like columns
        for col in df.columns:
            if col not in ['date', 'description', 'amount']:
                try:
                    # Try to parse as date
                    test_date = pd.to_datetime(df[col].head(10), errors='coerce')
                    if test_date.notna().sum() > 0:
                        df['date'] = pd.to_datetime(df[col], errors='coerce')
                        logger.info(f"Using '{col}' as date column")
                        break
                except:
                    pass
        
        # If still missing date, try to find dates in any column
        if 'date' not in df.columns:
            for col in df.columns:
                try:
                    # Look for date patterns in the column
                    date_pattern = re.compile(r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}')
                    if df[col].astype(str).str.contains(date_pattern, na=False).sum() > 0:
                        df['date'] = pd.to_datetime(df[col], errors='coerce')
                        logger.info(f"Found date patterns in '{col}', using as date column")
                        break
                except:
                    pass
        
        # If still missing description, use first text column or create placeholder
        if 'description' not in df.columns:
            text_cols = df.select_dtypes(include=['object']).columns.tolist()
            if text_cols:
                df['description'] = df[text_cols[0]].astype(str)
                logger.info(f"Using '{text_cols[0]}' as description column")
            else:
                df['description'] = 'Transaction'
                logger.warning("No description column found, using placeholder")
        
        # If still missing amount, try to create from any numeric column or set to 0
        if 'amount' not in df.columns:
            numeric_cols = df.select_dtypes(include=['number']).columns.tolist()
            if numeric_cols:
                df['amount'] = df[numeric_cols[0]]
                logger.info(f"Using '{numeric_cols[0]}' as amount column")
            else:
                df['amount'] = 0.0
                logger.warning("No amount column found, setting to 0.0")
        
        # If still missing date, use current date as placeholder
        if 'date' not in df.columns:
            df['date'] = pd.Timestamp.now()
            logger.warning("No date column found, using current date as placeholder")
        
        # Final check - if we still don't have required columns, log but don't fail completely
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            logger.error(f"Still missing required columns after all inference attempts: {missing_cols}")
            # Don't return empty - try to work with what we have
            for col in missing_cols:
                if col == 'date':
                    df['date'] = pd.Timestamp.now()
                elif col == 'description':
                    df['description'] = 'Transaction'
                elif col == 'amount':
                    df['amount'] = 0.0

    if df['amount'].dtype == 'object':
        df['amount'] = df['amount'].astype(str).str.replace(r'[$,]', '', regex=True)
        df['amount'] = pd.to_numeric(df['amount'], errors='coerce').fillna(0)

    # Ensure we only have one 'date' column before converting
    if 'date' in df.columns:
        # If there are multiple date columns, use the first one
        date_cols = [col for col in df.columns if col == 'date' or col.startswith('date_')]
        if len(date_cols) > 1:
            logger.warning(f"Multiple date columns found: {date_cols}. Using the first one: {date_cols[0]}")
            # Keep only the first date column
            for col in date_cols[1:]:
                if col in df.columns:
                    df = df.drop(columns=[col])
        
        # Convert date column to datetime
        df["date"] = pd.to_datetime(df["date"], errors='coerce')
        df.dropna(subset=['date'], inplace=True)
    else:
        logger.error("No 'date' column found after normalization")
        return pd.DataFrame()

    # Apply account type logic
    if account_type == "credit_card":
        # For credit cards: 
        # - Positive amounts = purchases (spending/debt increase) = should be negative
        # - Negative amounts = payments/credits (debt reduction) = should be positive
        df["amount"] = df["amount"] * -1  # Invert all amounts
        df["sign"] = df["amount"].apply(lambda x: "income" if x > 0 else "expense")
        logger.info("Applied credit card logic: inverted amounts (positive purchases → negative, negative payments → positive)")
    else:
        # For bank accounts: standard logic
        df["sign"] = df["amount"].apply(lambda x: "income" if x > 0 else "expense")

    # Add other standard columns with default values
    df["account"] = "default"
    df["account_type"] = account_type
    df["category"] = "uncategorized"
    df["flags"] = ""
    
    # Create a unique hash for each transaction to prevent duplicates
    df["hash"] = df.apply(
        lambda row: hashlib.md5(
            "".join(map(str, row.values)).encode("utf-8")
        ).hexdigest(),
        axis=1,
    )
    
    return df[
        [
            "date",
            "description",
            "amount",
            "account",
            "account_type",
            "sign",
            "category",
            "flags",
            "hash",
        ]
    ]


def categorize_transactions(df: pd.DataFrame):
    """
    Applies categorization rules to transactions.
    """
    # Placeholder for categorization logic (e.g., using keywords)
    if df.empty:
        return df
        
    def apply_category(description):
        if "supermarket" in description.lower():
            return "Groceries"
        if "restaurant" in description.lower():
            return "Dining Out"
        # Add more rules here
        return "uncategorized"

    df["category"] = df["description"].apply(apply_category)
    return df


def detect_transfers_and_refunds(df: pd.DataFrame):
    """
    Identifies transfers and refunds and applies corresponding flags.
    """
    # Placeholder for transfer/refund detection logic
    if df.empty:
        return df

    # Example: flag transactions with 'transfer' in description
    df.loc[df["description"].str.contains("transfer", case=False), "flags"] = "transfer"
    
    # Example: flag transactions with 'refund' in description
    df.loc[df["description"].str.contains("refund", case=False), "flags"] = "refund"
    
    return df

def export_to_csv(df: pd.DataFrame):
    """
    Exports a DataFrame to a CSV file in memory.
    """
    return df.to_csv(index=False).encode('utf-8')

def export_to_xlsx(df: pd.DataFrame):
    """
    Exports a DataFrame to an XLSX file in memory.
    """
    output = BytesIO()
    writer = pd.ExcelWriter(output, engine='xlsxwriter')
    df.to_excel(writer, index=False, sheet_name='Transactions')
    writer.close()
    processed_data = output.getvalue()
    return processed_data
