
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
    Uses OCR to extract text from a PDF and then uses regex to find transactions.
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
        page_text = pytesseract.image_to_string(img)
        full_text += page_text + "\n"
    
    logger.info(f"OCR extracted {len(full_text)} characters of text")

    # Multiple regex patterns to handle different transaction formats
    # Pattern 1: MM/DD/YYYY or DD/MM/YYYY followed by description and amount
    pattern1 = re.compile(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s+(.+?)\s+([-+]?[\d,]+\.?\d{0,2})')
    # Pattern 2: Date in various formats, description, amount with currency symbols
    pattern2 = re.compile(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s+(.+?)\s+([$€£]?\s*[-+]?[\d,]+\.?\d{0,2})')
    # Pattern 3: Just look for lines with dates and amounts
    pattern3 = re.compile(r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}).*?([-+]?[\d,]+\.?\d{0,2})')
    
    transactions = []
    seen_transactions = set()  # To avoid duplicates
    
    for line in full_text.split('\n'):
        line = line.strip()
        if not line or len(line) < 10:  # Skip very short lines
            continue
            
        # Try each pattern
        match = None
        for pattern in [pattern1, pattern2, pattern3]:
            match = pattern.search(line)
            if match:
                break
        
        if match:
            groups = match.groups()
            if len(groups) >= 2:
                date = groups[0]
                # Clean up the date
                date = date.replace('-', '/')
                
                # Get description and amount
                if len(groups) == 3:
                    description = groups[1].strip()
                    amount_str = groups[2].strip()
                else:
                    # Pattern 3 - need to extract description from the middle
                    parts = line.split(date, 1)
                    if len(parts) > 1:
                        remaining = parts[1]
                        # Try to find amount at the end
                        amount_match = re.search(r'([-+]?[\d,]+\.?\d{0,2})\s*$', remaining)
                        if amount_match:
                            amount_str = amount_match.group(1)
                            description = remaining[:amount_match.start()].strip()
                        else:
                            continue
                    else:
                        continue
                
                # Clean amount - remove currency symbols and commas
                amount_clean = re.sub(r'[$,€£\s]', '', amount_str)
                try:
                    amount = float(amount_clean)
                except ValueError:
                    continue
                
                # Create a unique key to avoid duplicates
                trans_key = (date, description[:50], amount)
                if trans_key not in seen_transactions:
                    seen_transactions.add(trans_key)
                    transactions.append({
                        'Date': date,
                        'Description': description,
                        'Amount': amount
                    })
            
    if not transactions:
        logger.warning("OCR ran, but no transactions matching the pattern were found.")
        logger.info(f"First 500 characters of extracted text:\n{full_text[:500]}")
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
                
                # Use OCR directly for PDF files
                logger.info("Using OCR to extract data from PDF...")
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

    for col in df.columns:
        col_lower = col.lower().strip()
        # Check for date columns
        if any(d_col in col_lower for d_col in date_cols):
            rename_map[col] = 'date'
        # Check for description columns
        elif any(d_col in col_lower for d_col in desc_cols):
            rename_map[col] = 'description'
        # Check for amount columns
        elif any(a_col in col_lower for a_col in amount_cols):
            rename_map[col] = 'amount'
        # Check for debit columns
        elif any(d_col in col_lower for d_col in debit_cols):
            rename_map[col] = 'debit'
        # Check for credit columns
        elif any(c_col in col_lower for c_col in credit_cols):
            rename_map[col] = 'credit'
            
    df.rename(columns=rename_map, inplace=True)
    return df

def normalize_transactions(df: pd.DataFrame):
    """
    Normalizes transactions into a unified schema by attempting
    to automatically detect relevant columns.
    """
    if df.empty:
        return pd.DataFrame()
    
    df = _find_and_rename_columns(df)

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
        if text_cols and 'description' not in df.columns:
            # Use the longest text column as description
            longest_col = max(text_cols, key=lambda x: df[x].astype(str).str.len().mean())
            df['description'] = df[longest_col].astype(str)
            logger.info(f"Using '{longest_col}' as description column")
        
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

    df["date"] = pd.to_datetime(df["date"], errors='coerce')
    df.dropna(subset=['date'], inplace=True)

    df["sign"] = df["amount"].apply(lambda x: "income" if x > 0 else "expense")

    # Add other standard columns with default values
    df["account"] = "default"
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
