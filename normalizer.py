"""
Agentic normalizer for transaction schema enforcement using OpenAI.
"""

import os
import json
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime, date
from decimal import Decimal
import pandas as pd
from pydantic import BaseModel, Field, validator
from openai import OpenAI, AzureOpenAI
import re

logger = logging.getLogger(__name__)

def to_primitive(x):
    """Convert date, datetime, Decimal to JSON-serializable types."""
    if isinstance(x, (date, datetime)):
        return x.isoformat()  # e.g., "2025-12-03"
    if isinstance(x, Decimal):
        return float(x)  # Convert Decimal to float
    return x

def sanitize_txn(tx):
    """Convert transaction (Pydantic model or dict) to primitive dict."""
    if hasattr(tx, "model_dump"):
        obj = tx.model_dump()
    elif hasattr(tx, "dict"):
        obj = tx.dict()
    elif isinstance(tx, dict):
        obj = tx
    else:
        obj = dict(tx)
    
    return {k: to_primitive(v) for k, v in obj.items()}

class Transaction(BaseModel):
    """Strict schema for normalized transactions."""
    date: str = Field(..., description="Date in YYYY-MM-DD format")
    description: str = Field(..., description="Transaction description")
    amount: float = Field(..., description="Transaction amount (positive or negative)")
    currency: str = Field(default="USD", description="Currency code")
    sign: int = Field(..., description="1 for income/credit, -1 for expense/debit")
    is_transfer: bool = Field(default=False, description="True if this is a transfer between accounts")
    is_refund: bool = Field(default=False, description="True if this is a refund")
    statement_id: str = Field(..., description="Statement identifier")
    confidence: float = Field(default=1.0, description="Extraction confidence score")
    
    @validator('date')
    def validate_date(cls, v):
        """Ensure date is in correct format."""
        try:
            datetime.strptime(v, '%Y-%m-%d')
            return v
        except ValueError:
            raise ValueError(f"Date must be in YYYY-MM-DD format, got {v}")
    
    @validator('sign')
    def validate_sign(cls, v):
        """Ensure sign is 1 or -1."""
        if v not in [1, -1]:
            raise ValueError(f"Sign must be 1 or -1, got {v}")
        return v

class TransactionNormalizer:
    """Normalizes raw transaction data to strict schema."""
    
    def __init__(self, openai_key: str = None, use_azure: bool = False):
        """Initialize with OpenAI or Azure OpenAI credentials."""
        # Check for standard OpenAI first
        openai_key = openai_key or os.getenv("OPENAI_API_KEY")
        
        # Check if we should use Azure
        azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        azure_key = os.getenv("AZURE_OPENAI_API_KEY")
        
        if use_azure and azure_endpoint and azure_key:
            # Use Azure OpenAI
            self.deployment_name = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4")
            self.client = AzureOpenAI(
                azure_endpoint=azure_endpoint,
                api_key=azure_key,
                api_version="2024-02-01"
            )
            self.model_name = self.deployment_name
            logger.info("Using Azure OpenAI for normalization")
        elif openai_key:
            # Use standard OpenAI
            self.client = OpenAI(api_key=openai_key)
            self.model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            logger.info(f"Using OpenAI ({self.model_name}) for normalization")
        else:
            logger.warning("No OpenAI credentials provided. Using rule-based normalization only.")
            self.client = None
            self.model_name = None
    
    @property
    def is_ai_enabled(self) -> bool:
        """Check if AI normalization is available."""
        return self.client is not None
    
    def to_rows(self, di_output: Dict[str, Any], statement_id: str) -> List[Dict[str, Any]]:
        """Convert Document Intelligence output to raw transaction rows."""
        rows = []
        
        # Handle prebuilt-bankStatement output
        if di_output.get('model_used') == 'prebuilt-bankStatement.us':
            transactions = di_output.get('transactions', [])
            for trans in transactions:
                row = {
                    'date': trans.get('date'),
                    'description': trans.get('description'),
                    'amount': trans.get('amount'),
                    'type': trans.get('type'),
                    'statement_id': statement_id
                }
                rows.append(row)
        
        # Handle layout model output
        elif di_output.get('model_used') == 'prebuilt-layout':
            # This would be populated by extract_rows_from_layout
            pass
        
        return rows
    
    def agentic_normalize(self, rows: List[Dict[str, Any]], 
                         statement_type: str,
                         amount_column_type: str,
                         statement_id: str) -> List[Transaction]:
        """
        Normalize transactions using Azure OpenAI for structured output.
        Falls back to rule-based normalization if OpenAI unavailable.
        """
        if not rows:
            return []
        
        # Use OpenAI if available
        if self.client:
            try:
                return self._openai_normalize(rows, statement_type, amount_column_type, statement_id)
            except Exception as e:
                logger.warning(f"OpenAI normalization failed: {e}. Using rule-based fallback.")
        
        # Fallback to rule-based normalization
        return self._rule_based_normalize(rows, statement_type, amount_column_type, statement_id)
    
    def _openai_normalize(self, rows: List[Dict[str, Any]], 
                         statement_type: str,
                         amount_column_type: str,
                         statement_id: str) -> List[Transaction]:
        """Use Azure OpenAI to normalize transactions with structured output."""
        
        system_prompt = f"""You are a financial data normalizer. Convert raw transaction data to strict JSON schema.
        
        Statement Type: {statement_type}
        Amount Column Type: {amount_column_type}
        
        Rules:
        1. For DEBIT statements (checking/savings):
           - Single amount: positive = income (sign=1), negative = expense (sign=-1)
           - Split columns: amount = credit - debit, then apply sign rule
        
        2. For CREDIT statements (credit card):
           - Purchases/fees = expense (sign=-1)
           - Payments/credits = transfer (is_transfer=True, sign=1)
        
        3. Detect transfers: "transfer", "payment", "autopay" keywords
        4. Detect refunds: "refund", "reversal", "credit" keywords
        5. Parse dates to YYYY-MM-DD format
        6. Clean amounts: remove $, commas; (123.45) means -123.45
        
        Output strict JSON array of transactions matching this schema:
        {{
            "date": "YYYY-MM-DD",
            "description": "string",
            "amount": number,
            "currency": "USD",
            "sign": 1 or -1,
            "is_transfer": boolean,
            "is_refund": boolean,
            "statement_id": "{statement_id}",
            "confidence": 0.0-1.0
        }}
        """
        
        # Sanitize rows before JSON serialization (convert dates/Decimals)
        sanitized_rows = [sanitize_txn(row) for row in rows]
        user_prompt = f"Normalize these transactions:\n{json.dumps(sanitized_rows, indent=2)}"
        
        response = self.client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0,
            response_format={"type": "json_object"}
        )
        
        result = json.loads(response.choices[0].message.content)
        transactions = result.get('transactions', [])
        
        # Validate with Pydantic
        validated = []
        for trans_data in transactions:
            try:
                trans = Transaction(**trans_data)
                validated.append(trans)
            except Exception as e:
                logger.warning(f"Invalid transaction skipped: {e}")
        
        return validated
    
    def _rule_based_normalize(self, rows: List[Dict[str, Any]], 
                             statement_type: str,
                             amount_column_type: str,
                             statement_id: str) -> List[Transaction]:
        """Rule-based normalization without AI."""
        transactions = []
        
        logger.info(f"Rule-based normalization: Processing {len(rows)} rows")
        if rows and len(rows) > 0:
            logger.debug(f"Sample row keys: {list(rows[0].keys())}")
        
        for row in rows:
            try:
                # Parse date - try multiple field names
                date_str = None
                date_fields = ['date', 'Date', 'DATE', 'transaction_date', 'trans_date', 
                             'posting_date', 'posted_date']
                for field in date_fields:
                    if field in row and row[field]:
                        date_str = self._parse_date(row[field])
                        if date_str:
                            break
                
                if not date_str:
                    logger.debug(f"No date found in row with keys: {list(row.keys())}")
                    continue
                
                # Parse amount
                amount = self._parse_amount(row, amount_column_type)
                if amount is None:
                    logger.debug(f"No amount found in row with keys: {list(row.keys())}")
                    continue
                
                # Get description - try multiple field names
                description = None
                desc_fields = ['description', 'Description', 'DESC', 'merchant', 'Merchant', 
                              'details', 'Details', 'memo', 'text']
                for field in desc_fields:
                    if field in row and row[field]:
                        description = str(row[field]).strip()
                        if description:
                            break
                
                if not description:
                    description = "Transaction"
                
                # Determine sign based on statement type
                if statement_type.lower() == 'credit':
                    # Credit card logic
                    if self._is_payment(description):
                        sign = 1
                        is_transfer = True
                    else:
                        sign = -1
                        is_transfer = False
                else:
                    # Debit/checking logic
                    sign = 1 if amount >= 0 else -1
                    is_transfer = self._is_transfer(description)
                
                # Check for refund
                is_refund = self._is_refund(description)
                
                # Create transaction
                trans = Transaction(
                    date=date_str,
                    description=description,
                    amount=abs(amount),
                    currency="USD",
                    sign=sign,
                    is_transfer=is_transfer,
                    is_refund=is_refund,
                    statement_id=statement_id,
                    confidence=0.8
                )
                
                transactions.append(trans)
                
            except Exception as e:
                logger.debug(f"Failed to normalize row: {row}. Error: {e}")
                continue
        
        return transactions
    
    def _parse_date(self, date_value: Any) -> Optional[str]:
        """Parse date to YYYY-MM-DD format."""
        if not date_value:
            return None
        
        date_str = str(date_value).strip()
        
        # Try various date formats
        formats = [
            '%m/%d/%Y', '%m-%d-%Y', '%Y-%m-%d',
            '%m/%d/%y', '%d/%m/%Y', '%Y/%m/%d',
            '%b %d, %Y', '%B %d, %Y'
        ]
        
        for fmt in formats:
            try:
                dt = datetime.strptime(date_str, fmt)
                return dt.strftime('%Y-%m-%d')
            except:
                continue
        
        # Try pandas parser as fallback
        try:
            dt = pd.to_datetime(date_str)
            return dt.strftime('%Y-%m-%d')
        except:
            return None
    
    def _parse_amount(self, row: Dict[str, Any], amount_column_type: str) -> Optional[float]:
        """Parse amount from row based on column type."""
        
        if amount_column_type == 'split':
            # Handle debit/credit columns
            debit = self._clean_amount(row.get('debit', 0))
            credit = self._clean_amount(row.get('credit', 0))
            return credit - debit
        else:
            # Try common amount field names
            amount_fields = ['amount', 'Amount', 'AMOUNT', 'value', 'Value', 
                           'transaction_amount', 'trans_amount']
            for field in amount_fields:
                if field in row and row[field]:
                    return self._clean_amount(row[field])
            
            # If no amount field found, log and return None
            logger.debug(f"No amount field found in row: {list(row.keys())}")
            return None
    
    def _clean_amount(self, value: Any) -> Optional[float]:
        """Clean and parse amount string."""
        if value is None or value == '':
            return None
        
        # Convert to string and clean
        amount_str = str(value).strip()
        
        # Remove currency symbols, spaces, and commas
        amount_str = re.sub(r'[$£€¥₹\s,]', '', amount_str)
        
        # Handle parentheses as negative
        if amount_str.startswith('(') and amount_str.endswith(')'):
            amount_str = '-' + amount_str[1:-1]
        
        # Handle CR/DR notation
        if amount_str.upper().endswith('CR'):
            amount_str = amount_str[:-2].strip()
        elif amount_str.upper().endswith('DR'):
            amount_str = '-' + amount_str[:-2].strip()
        
        # Handle negative sign at the end
        if amount_str.endswith('-'):
            amount_str = '-' + amount_str[:-1]
        
        # Parse to float
        try:
            return float(amount_str)
        except (ValueError, TypeError):
            logger.debug(f"Could not parse amount: {value}")
            return None
    
    def _is_transfer(self, description: str) -> bool:
        """Check if transaction is a transfer."""
        transfer_keywords = [
            'transfer', 'xfer', 'trnsfr', 'payment to', 
            'payment from', 'autopay', 'auto pay'
        ]
        desc_lower = description.lower()
        return any(keyword in desc_lower for keyword in transfer_keywords)
    
    def _is_payment(self, description: str) -> bool:
        """Check if transaction is a credit card payment."""
        payment_keywords = [
            'payment', 'thank you', 'autopay', 'statement credit',
            'payment received', 'online payment'
        ]
        desc_lower = description.lower()
        return any(keyword in desc_lower for keyword in payment_keywords)
    
    def _is_refund(self, description: str) -> bool:
        """Check if transaction is a refund."""
        refund_keywords = [
            'refund', 'reversal', 'credit', 'return',
            'chargeback', 'adjustment', 'correction'
        ]
        desc_lower = description.lower()
        return any(keyword in desc_lower for keyword in refund_keywords)
    
    def apply_corrections(self, transactions: List[Transaction], 
                         corrections: pd.DataFrame) -> List[Transaction]:
        """Apply user corrections from database to improve normalization."""
        if corrections.empty:
            return transactions
        
        # Build correction map
        correction_map = {}
        for _, row in corrections.iterrows():
            key = (row['original_description'], row['original_amount'])
            correction_map[key] = {
                'category': row.get('corrected_category'),
                'is_transfer': row.get('corrected_is_transfer'),
                'is_refund': row.get('corrected_is_refund')
            }
        
        # Apply corrections
        for trans in transactions:
            key = (trans.description, trans.amount)
            if key in correction_map:
                corr = correction_map[key]
                if corr.get('is_transfer') is not None:
                    trans.is_transfer = corr['is_transfer']
                if corr.get('is_refund') is not None:
                    trans.is_refund = corr['is_refund']
        
        return transactions
