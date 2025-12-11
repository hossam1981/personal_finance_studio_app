
"""
Database helper functions for the Personal Finance Studio app.
"""

import sqlite3
import pandas as pd
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_NAME = "finance_studio.db"


def get_db_connection():
    """
    Establishes a connection to the SQLite database.
    """
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_db():
    """
    Initializes the database by creating necessary tables.
    """
    conn = get_db_connection()
    try:
        with conn:
            # Create transactions table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    description TEXT,
                    amount REAL NOT NULL,
                    account TEXT,
                    sign TEXT,
                    category TEXT,
                    flags TEXT,
                    hash TEXT UNIQUE
                )
            """
            )
            # Create edits log table
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS edits_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    transaction_id INTEGER,
                    column TEXT,
                    old_value TEXT,
                    new_value TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(transaction_id) REFERENCES transactions(id)
                )
            """
            )
        logger.info("Database initialized successfully.")
    except sqlite3.Error as e:
        logger.error(f"Database initialization failed: {e}")
    finally:
        conn.close()


def upsert_transactions(df: pd.DataFrame):
    """
    Upserts a DataFrame of transactions into the database.
    Uses a hash to avoid duplicate entries.
    """
    conn = get_db_connection()
    try:
        with conn:
            df.to_sql("transactions", conn, if_exists="append", index=False)
        logger.info(f"Successfully upserted {len(df)} transactions.")
    except sqlite3.IntegrityError:
        logger.warning("Some transactions were duplicates and were not inserted.")
    except Exception as e:
        logger.error(f"Failed to upsert transactions: {e}")
    finally:
        conn.close()


def query_transactions(query="SELECT * FROM transactions"):
    """
    Queries transactions from the database.
    """
    conn = get_db_connection()
    try:
        df = pd.read_sql_query(query, conn)
        return df
    except Exception as e:
        logger.error(f"Failed to query transactions: {e}")
        return pd.DataFrame()
    finally:
        conn.close()


def log_edit(transaction_id, column, old_value, new_value):
    """
    Logs an edit made to a transaction.
    """
    conn = get_db_connection()
    try:
        with conn:
            conn.execute(
                """
                INSERT INTO edits_log (transaction_id, column, old_value, new_value)
                VALUES (?, ?, ?, ?)
            """,
                (transaction_id, column, old_value, new_value),
            )
        logger.info(f"Logged edit for transaction {transaction_id}.")
    except Exception as e:
        logger.error(f"Failed to log edit for transaction {transaction_id}: {e}")
    finally:
        conn.close()
