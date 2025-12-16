"""
SQLite database operations for Personal Finance Studio.
"""

import sqlite3
import pandas as pd
from typing import Optional, List, Dict, Any
from datetime import datetime, date
from decimal import Decimal
import logging
import os

logger = logging.getLogger(__name__)

def to_primitive(x):
    """Convert date, datetime, Decimal to SQLite-compatible types."""
    if isinstance(x, (date, datetime)):
        return x.isoformat()  # Convert to ISO string
    if isinstance(x, Decimal):
        return float(x)  # Convert Decimal to float
    return x

class FinanceDB:
    """Database manager for financial data."""
    
    def __init__(self, db_path: str = "finance_studio.db"):
        """Initialize database connection."""
        self.db_path = db_path
        self.init()
    
    def init(self):
        """Initialize database schema."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Check if transactions table exists and has old schema
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='transactions'")
            table_exists = cursor.fetchone() is not None
            
            if table_exists:
                # Check if statement_id column exists
                cursor.execute("PRAGMA table_info(transactions)")
                columns = [col[1] for col in cursor.fetchall()]
                
                if 'statement_id' not in columns:
                    logger.info("Migrating database schema to add statement_id...")
                    # Drop old table and recreate with new schema
                    cursor.execute("DROP TABLE IF EXISTS transactions")
                    table_exists = False
            
            # Create transactions table with statement_id
            if not table_exists:
                cursor.execute("""
                    CREATE TABLE transactions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        date TEXT NOT NULL,
                        description TEXT NOT NULL,
                        amount REAL NOT NULL,
                        currency TEXT DEFAULT 'USD',
                        sign INTEGER NOT NULL,
                        category TEXT DEFAULT 'Uncategorized',
                        is_transfer BOOLEAN DEFAULT 0,
                        is_refund BOOLEAN DEFAULT 0,
                        statement_id TEXT NOT NULL,
                        source_file TEXT,
                        account_name TEXT,
                        statement_type TEXT,
                        confidence REAL DEFAULT 1.0,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        UNIQUE(date, description, amount, statement_id)
                    )
                """)
            
            # Budgets table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS budgets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    month TEXT NOT NULL,
                    category TEXT NOT NULL,
                    amount REAL NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(month, category)
                )
            """)
            
            # Edits log for learning from corrections
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS edits_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaction_id INTEGER,
                    field_name TEXT,
                    old_value TEXT,
                    new_value TEXT,
                    edited_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (transaction_id) REFERENCES transactions(id)
                )
            """)
            
            # User corrections for normalization improvement
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS corrections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    original_description TEXT,
                    original_amount REAL,
                    corrected_category TEXT,
                    corrected_is_transfer BOOLEAN,
                    corrected_is_refund BOOLEAN,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(original_description, original_amount)
                )
            """)
            
            # Create indexes for performance
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_trans_date ON transactions(date)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_trans_statement ON transactions(statement_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_trans_category ON transactions(category)")
            
            conn.commit()
            logger.info(f"Database initialized at {self.db_path}")
    
    def upsert_transactions(self, df: pd.DataFrame, source_file: str = None) -> int:
        """
        Insert or update transactions, returning count of new records.
        """
        if df.empty:
            return 0
        
        df = df.copy()
        df['source_file'] = source_file
        df['updated_at'] = datetime.now()
        
        with sqlite3.connect(self.db_path) as conn:
            # Use INSERT OR REPLACE to handle duplicates
            inserted = 0
            for _, row in df.iterrows():
                try:
                    cursor = conn.cursor()
                    # Sanitize all values to primitives (convert dates/Decimals)
                    cursor.execute("""
                        INSERT OR REPLACE INTO transactions 
                        (date, description, amount, currency, sign, category, 
                         is_transfer, is_refund, statement_id, source_file,
                         account_name, statement_type, confidence, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        to_primitive(row.get('date')),
                        to_primitive(row.get('description')),
                        to_primitive(row.get('amount')),
                        to_primitive(row.get('currency', 'USD')),
                        to_primitive(row.get('sign')),
                        to_primitive(row.get('category', 'Uncategorized')),
                        to_primitive(row.get('is_transfer', False)),
                        to_primitive(row.get('is_refund', False)),
                        to_primitive(row.get('statement_id')),
                        to_primitive(row.get('source_file')),
                        to_primitive(row.get('account_name')),
                        to_primitive(row.get('statement_type')),
                        to_primitive(row.get('confidence', 1.0)),
                        to_primitive(row.get('updated_at'))
                    ))
                    
                    if cursor.rowcount > 0:
                        inserted += 1
                        
                except sqlite3.IntegrityError:
                    # Duplicate entry, skip
                    continue
                except Exception as e:
                    logger.error(f"Error inserting transaction: {e}")
                    continue
            
            conn.commit()
            logger.info(f"Inserted {inserted} new transactions")
            return inserted
    
    def read_transactions(self, 
                         statement_id: str = None,
                         date_from: str = None,
                         date_to: str = None,
                         category: str = None) -> pd.DataFrame:
        """Read transactions with optional filters."""
        query = "SELECT * FROM transactions WHERE 1=1"
        params = []
        
        if statement_id:
            query += " AND statement_id = ?"
            params.append(statement_id)
        
        if date_from:
            query += " AND date >= ?"
            params.append(date_from)
        
        if date_to:
            query += " AND date <= ?"
            params.append(date_to)
        
        if category:
            query += " AND category = ?"
            params.append(category)
        
        query += " ORDER BY date ASC"
        
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(query, conn, params=params)
        
        return df
    
    def update_transaction(self, transaction_id: int, updates: Dict[str, Any]) -> bool:
        """Update a single transaction and log the edit."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Get current values for logging
            cursor.execute("SELECT * FROM transactions WHERE id = ?", (transaction_id,))
            current = cursor.fetchone()
            
            if not current:
                return False
            
            # Build update query
            set_clauses = []
            params = []
            for field, value in updates.items():
                if field not in ['id', 'created_at']:
                    set_clauses.append(f"{field} = ?")
                    params.append(value)
            
            if not set_clauses:
                return False
            
            # Add updated_at
            set_clauses.append("updated_at = ?")
            params.append(datetime.now())
            
            # Add transaction_id for WHERE clause
            params.append(transaction_id)
            
            # Execute update
            query = f"UPDATE transactions SET {', '.join(set_clauses)} WHERE id = ?"
            cursor.execute(query, params)
            
            # Log edits
            col_names = [desc[0] for desc in cursor.description]
            current_dict = dict(zip(col_names, current))
            
            for field, new_value in updates.items():
                if field in current_dict and current_dict[field] != new_value:
                    cursor.execute("""
                        INSERT INTO edits_log (transaction_id, field_name, old_value, new_value)
                        VALUES (?, ?, ?, ?)
                    """, (transaction_id, field, str(current_dict[field]), str(new_value)))
            
            conn.commit()
            return True
    
    def delete_transactions(self, statement_id: str = None) -> int:
        """Delete transactions, optionally by statement_id."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            if statement_id:
                cursor.execute("DELETE FROM transactions WHERE statement_id = ?", (statement_id,))
            else:
                cursor.execute("DELETE FROM transactions")
            
            deleted = cursor.rowcount
            conn.commit()
            logger.info(f"Deleted {deleted} transactions")
            return deleted
    
    def upsert_budget(self, month: str, budget_df: pd.DataFrame) -> int:
        """Insert or update budget for a month."""
        if budget_df.empty:
            return 0
        
        with sqlite3.connect(self.db_path) as conn:
            inserted = 0
            for _, row in budget_df.iterrows():
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT OR REPLACE INTO budgets (month, category, amount, updated_at)
                    VALUES (?, ?, ?, ?)
                """, (
                    month,
                    row.get('category'),
                    row.get('amount'),
                    datetime.now()
                ))
                
                if cursor.rowcount > 0:
                    inserted += 1
            
            conn.commit()
            logger.info(f"Updated {inserted} budget items for {month}")
            return inserted
    
    def read_budget(self, month: str) -> pd.DataFrame:
        """Read budget for a specific month."""
        query = "SELECT category, amount FROM budgets WHERE month = ?"
        
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(query, conn, params=[month])
        
        return df
    
    def save_correction(self, original_desc: str, original_amount: float,
                       category: str = None, is_transfer: bool = None,
                       is_refund: bool = None) -> bool:
        """Save user correction for future normalization improvement."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO corrections 
                (original_description, original_amount, corrected_category,
                 corrected_is_transfer, corrected_is_refund)
                VALUES (?, ?, ?, ?, ?)
            """, (
                original_desc,
                original_amount,
                category,
                is_transfer,
                is_refund
            ))
            conn.commit()
            return cursor.rowcount > 0
    
    def read_corrections(self) -> pd.DataFrame:
        """Read all user corrections."""
        query = "SELECT * FROM corrections"
        
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(query, conn)
        
        return df
    
    def get_statement_summary(self) -> pd.DataFrame:
        """Get summary of all statements in database."""
        query = """
            SELECT 
                statement_id,
                MIN(date) as start_date,
                MAX(date) as end_date,
                COUNT(*) as transaction_count,
                SUM(CASE WHEN sign = 1 THEN amount ELSE 0 END) as total_income,
                SUM(CASE WHEN sign = -1 THEN amount ELSE 0 END) as total_expenses,
                COUNT(DISTINCT source_file) as file_count
            FROM transactions
            GROUP BY statement_id
            ORDER BY start_date DESC
        """
        
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(query, conn)
        
        return df
    
    def get_category_summary(self, statement_id: str = None,
                            month: str = None) -> pd.DataFrame:
        """Get spending summary by category."""
        query = """
            SELECT 
                category,
                COUNT(*) as transaction_count,
                SUM(CASE WHEN sign = 1 THEN amount ELSE 0 END) as income,
                SUM(CASE WHEN sign = -1 THEN ABS(amount) ELSE 0 END) as expenses,
                SUM(amount * sign) as net
            FROM transactions
            WHERE 1=1
        """
        params = []
        
        if statement_id:
            query += " AND statement_id = ?"
            params.append(statement_id)
        
        if month:
            query += " AND strftime('%Y-%m', date) = ?"
            params.append(month)
        
        query += " GROUP BY category ORDER BY expenses DESC"
        
        with sqlite3.connect(self.db_path) as conn:
            df = pd.read_sql_query(query, conn, params=params)
        
        return df