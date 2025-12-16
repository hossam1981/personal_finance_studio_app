"""
Azure Document Intelligence client helpers for bank statement extraction.
Supports prebuilt-bankStatement.us and prebuilt-layout models.
"""

import os
import logging
from typing import List, Dict, Any, Optional, Tuple
from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError
import pandas as pd
from datetime import datetime

logger = logging.getLogger(__name__)

class AzureDocIntelClient:
    """Client for Azure Document Intelligence operations."""
    
    def __init__(self, endpoint: str = None, api_key: str = None):
        """Initialize Azure DI client v4.0 with credentials from env or params."""
        self.endpoint = endpoint or os.getenv("AZURE_DI_ENDPOINT")
        self.api_key = api_key or os.getenv("AZURE_DI_API_KEY")
        
        if not self.endpoint or not self.api_key:
            raise ValueError("Azure DI endpoint and API key required. Set AZURE_DI_ENDPOINT and AZURE_DI_API_KEY.")
        
        # Use v4.0 DocumentIntelligenceClient
        self.client = DocumentIntelligenceClient(
            endpoint=self.endpoint,
            credential=AzureKeyCredential(self.api_key),
            api_version="2024-11-30"  # v4.0 GA version for bank statement support
        )
    
    def analyze_bank_statement(self, document_bytes: bytes) -> Optional[Dict[str, Any]]:
        """
        Analyze document using prebuilt-bankStatement.us model (v4.0).
        Returns extracted transactions and metadata or None if failed.
        """
        try:
            logger.info("Attempting prebuilt-bankStatement.us extraction with v4.0...")
            
            # v4.0 API - send raw bytes with octet-stream content type
            poller = self.client.begin_analyze_document(
                model_id="prebuilt-bankStatement.us",
                body=document_bytes,  # Raw bytes, not JSON
                content_type="application/octet-stream"
            )
            result = poller.result()
            
            transactions = []
            statement_period = None
            account_info = {}
            
            # v4.0 structure: documents[].fields['Accounts'] → Accounts[i]['Transactions']
            if not result.documents:
                logger.warning("No documents found in bank statement result")
                return None
            
            # Debug: log available attributes
            if result.documents:
                doc = result.documents[0]
                logger.debug(f"Document attributes: {dir(doc)}")
                if hasattr(doc, 'fields'):
                    logger.debug(f"Fields keys: {list(doc.fields.keys()) if isinstance(doc.fields, dict) else 'Not a dict'}")
            
            for document in result.documents:
                fields = document.fields if hasattr(document, 'fields') else {}
                if not isinstance(fields, dict):
                    # Try to convert to dict if it's an object
                    fields = {k: getattr(fields, k) for k in dir(fields) if not k.startswith('_')} if fields else {}
                
                # Extract statement period if available
                if 'StatementPeriodStartDate' in fields:
                    start_field = fields['StatementPeriodStartDate']
                    start = getattr(start_field, 'value_date', None) or getattr(start_field, 'value_string', None)
                    end_field = fields.get('StatementPeriodEndDate')
                    end = None
                    if end_field:
                        end = getattr(end_field, 'value_date', None) or getattr(end_field, 'value_string', None)
                    statement_period = {'start': start, 'end': end}
                
                # v4.0: Accounts is an array field containing transactions
                accounts_field = fields.get('Accounts')
                if not accounts_field:
                    logger.warning(f"No 'Accounts' field found. Available fields: {list(fields.keys())}")
                    continue
                
                # Get the value array from Accounts field (try both snake_case and camelCase)
                accounts_array = None
                for attr_name in ['value_array', 'valueArray', 'value', 'items']:
                    if hasattr(accounts_field, attr_name):
                        accounts_array = getattr(accounts_field, attr_name)
                        if accounts_array:
                            break
                
                if not accounts_array:
                    logger.warning(f"Accounts field has no array. Type: {type(accounts_field)}, Attributes: {dir(accounts_field)}")
                    continue
                
                logger.info(f"Found {len(accounts_array)} account(s) in bank statement")
                
                # Process each account
                for acc_idx, account in enumerate(accounts_array):
                    # Get account object fields (try both snake_case and camelCase)
                    acc_obj = None
                    for attr_name in ['value_object', 'valueObject', 'value', 'fields']:
                        if hasattr(account, attr_name):
                            acc_obj = getattr(account, attr_name)
                            if acc_obj:
                                break
                    
                    if not acc_obj:
                        logger.warning(f"Account {acc_idx} has no value object")
                        continue
                    
                    # Convert to dict if it's an object
                    if not isinstance(acc_obj, dict):
                        if hasattr(acc_obj, 'get'):
                            pass  # Already dict-like
                        else:
                            # Try to convert object to dict
                            acc_obj = {k: getattr(acc_obj, k) for k in dir(acc_obj) if not k.startswith('_') and not callable(getattr(acc_obj, k))}
                    
                    # Extract account number
                    acc_num_field = acc_obj.get('AccountNumber') if isinstance(acc_obj, dict) else None
                    if acc_num_field:
                        for attr_name in ['value_string', 'valueString', 'value']:
                            if hasattr(acc_num_field, attr_name):
                                account_num = getattr(acc_num_field, attr_name)
                                if account_num:
                                    account_info['account_number'] = str(account_num)
                                    break
                    
                    # Extract transactions from this account
                    trans_field = acc_obj.get('Transactions') if isinstance(acc_obj, dict) else None
                    if not trans_field:
                        logger.debug(f"No 'Transactions' field in account {acc_idx}")
                        continue
                    
                    # Get transactions array (try both attribute styles)
                    trans_array = None
                    for attr_name in ['value_array', 'valueArray', 'value', 'items']:
                        if hasattr(trans_field, attr_name):
                            trans_array = getattr(trans_field, attr_name)
                            if trans_array:
                                break
                    
                    if not trans_array:
                        logger.debug(f"Transactions array is empty for account {acc_idx}")
                        continue
                    
                    logger.info(f"Found {len(trans_array)} transaction(s) in account {acc_idx}")
                    
                    # Process each transaction
                    for tx_idx, trans in enumerate(trans_array):
                        # Get transaction object (try both attribute styles)
                        tx_obj = None
                        for attr_name in ['value_object', 'valueObject', 'value', 'fields']:
                            if hasattr(trans, attr_name):
                                tx_obj = getattr(trans, attr_name)
                                if tx_obj:
                                    break
                        
                        if not tx_obj:
                            logger.debug(f"Transaction {tx_idx} has no value object")
                            continue
                        
                        # Convert to dict if needed
                        if not isinstance(tx_obj, dict):
                            if hasattr(tx_obj, 'get'):
                                pass  # Already dict-like
                            else:
                                tx_obj = {k: getattr(tx_obj, k) for k in dir(tx_obj) if not k.startswith('_') and not callable(getattr(tx_obj, k))}
                        
                        # Helper to extract field value (try both snake_case and camelCase)
                        def get_field_value(field_name):
                            if not isinstance(tx_obj, dict):
                                return None
                            field = tx_obj.get(field_name)
                            if not field:
                                return None
                            
                            # Try different value types (both styles)
                            for attr_name in ['valueString', 'value_string', 'valueDate', 'value_date', 
                                            'valueNumber', 'value_number', 'value']:
                                if hasattr(field, attr_name):
                                    val = getattr(field, attr_name)
                                    if val is not None:
                                        return val
                            return None
                        
                        transaction = {
                            'date': get_field_value('Date'),
                            'description': get_field_value('Description'),
                            'deposit_amount': get_field_value('DepositAmount'),
                            'withdrawal_amount': get_field_value('WithdrawalAmount'),
                            'check_number': get_field_value('CheckNumber'),
                            'balance': get_field_value('Balance')
                        }
                        
                        # Calculate net amount (positive for deposits, negative for withdrawals)
                        deposit = transaction.get('deposit_amount') or 0
                        withdrawal = transaction.get('withdrawal_amount') or 0
                        if deposit or withdrawal:
                            try:
                                transaction['amount'] = float(deposit) - float(withdrawal)
                            except (ValueError, TypeError):
                                transaction['amount'] = None
                        
                        # Only add if we have meaningful data
                        if transaction.get('date') or transaction.get('description') or transaction.get('amount'):
                            transactions.append(transaction)
                        else:
                            logger.debug(f"Transaction {tx_idx} skipped - no meaningful data: {transaction}")
            
            logger.info(f"Extracted {len(transactions)} transactions from bank statement model")
            return {
                'transactions': transactions,
                'statement_period': statement_period,
                'account_info': account_info,
                'model_used': 'prebuilt-bankStatement.us',
                'confidence': 0.9 if transactions else 0.3
            }
            
        except HttpResponseError as e:
            logger.warning(f"Bank statement model failed: {e.message}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error in bank statement analysis: {str(e)}")
            return None
    
    def analyze_layout(self, document_bytes: bytes) -> Optional[Dict[str, Any]]:
        """
        Analyze document using prebuilt-layout model as fallback (v4.0).
        Returns tables, text, and structural information.
        """
        try:
            logger.info("Using prebuilt-layout extraction as fallback with v4.0...")
            
            # v4.0 API - send raw bytes with octet-stream content type
            poller = self.client.begin_analyze_document(
                model_id="prebuilt-layout",
                body=document_bytes,  # Raw bytes, not JSON
                content_type="application/octet-stream"
            )
            result = poller.result()
            
            pages_data = []
            for page in result.pages:
                page_info = {
                    'page_number': page.page_number,
                    'width': page.width,
                    'height': page.height,
                    'lines': [],
                    'tables': []
                }
                
                # Extract text lines
                if hasattr(page, 'lines'):
                    for line in page.lines:
                        page_info['lines'].append({
                            'text': line.content,
                            'bbox': line.polygon if hasattr(line, 'polygon') else None
                        })
                
                # Extract tables
                if result.tables:
                    for table in result.tables:
                        if table.bounding_regions and table.bounding_regions[0].page_number == page.page_number:
                            table_data = {
                                'row_count': table.row_count,
                                'column_count': table.column_count,
                                'cells': []
                            }
                            for cell in table.cells:
                                table_data['cells'].append({
                                    'row_index': cell.row_index,
                                    'column_index': cell.column_index,
                                    'text': cell.content,
                                    'row_span': cell.row_span,
                                    'column_span': cell.column_span
                                })
                            page_info['tables'].append(table_data)
                
                pages_data.append(page_info)
            
            logger.info(f"Layout extraction complete: {len(pages_data)} pages")
            return {
                'pages': pages_data,
                'model_used': 'prebuilt-layout',
                'confidence': 0.7
            }
            
        except Exception as e:
            logger.error(f"Layout analysis failed: {str(e)}")
            return None
    
    def page_filter(self, layout_output: Dict[str, Any], 
                   include_headings: List[str] = None,
                   skip_headings: List[str] = None) -> List[int]:
        """
        Filter pages based on heading content.
        Returns list of page numbers to process.
        """
        if not layout_output or 'pages' not in layout_output:
            return []
        
        include_headings = include_headings or [
            "Transactions", "Account Activity", "Purchases",
            "Debits and Subtractions", "Payments & Credits"
        ]
        skip_headings = skip_headings or [
            "Balance Summary", "Rewards", "Interest Charge Calculation",
            "Important Information", "Subtotal"
        ]
        
        pages_to_process = []
        
        for page in layout_output['pages']:
            page_text = " ".join([line['text'] for line in page.get('lines', [])])
            page_text_lower = page_text.lower()
            
            # Check for skip patterns
            should_skip = False
            for skip_pattern in skip_headings:
                if skip_pattern.lower() in page_text_lower:
                    should_skip = True
                    logger.debug(f"Skipping page {page['page_number']} - contains '{skip_pattern}'")
                    break
            
            if should_skip:
                continue
            
            # Check for include patterns
            for include_pattern in include_headings:
                if include_pattern.lower() in page_text_lower:
                    pages_to_process.append(page['page_number'])
                    logger.debug(f"Including page {page['page_number']} - contains '{include_pattern}'")
                    break
        
        return pages_to_process
    
    def extract_rows_from_layout(self, layout_output: Dict[str, Any],
                                 page_numbers: List[int] = None) -> List[Dict[str, Any]]:
        """
        Extract transaction rows from layout output.
        Uses tables first, then falls back to line parsing.
        """
        if not layout_output or 'pages' not in layout_output:
            return []
        
        rows = []
        pages = layout_output['pages']
        
        if page_numbers:
            pages = [p for p in pages if p['page_number'] in page_numbers]
        
        for page in pages:
            # Try extracting from tables first
            for table in page.get('tables', []):
                table_rows = self._parse_table(table)
                rows.extend(table_rows)
            
            # If no tables, try line-based extraction
            if not page.get('tables'):
                line_rows = self._parse_lines(page.get('lines', []))
                rows.extend(line_rows)
        
        return rows
    
    def _parse_table(self, table: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Parse a table structure into transaction rows."""
        rows = []
        
        # Organize cells by row
        row_cells = {}
        for cell in table.get('cells', []):
            row_idx = cell['row_index']
            if row_idx not in row_cells:
                row_cells[row_idx] = []
            row_cells[row_idx].append(cell)
        
        # Skip header row (usually row 0)
        for row_idx in sorted(row_cells.keys())[1:]:
            cells = sorted(row_cells[row_idx], key=lambda x: x['column_index'])
            
            # Try to identify date, description, and amount columns
            row_data = {}
            for i, cell in enumerate(cells):
                text = cell['text'].strip()
                
                # Date detection (first column usually)
                if i == 0 and self._looks_like_date(text):
                    row_data['date'] = text
                # Amount detection (rightmost numeric)
                elif self._looks_like_amount(text):
                    row_data['amount'] = text
                # Description (everything else)
                elif text and 'description' not in row_data:
                    row_data['description'] = text
                elif text and 'description' in row_data:
                    row_data['description'] += " " + text
            
            if row_data:
                rows.append(row_data)
        
        return rows
    
    def _parse_lines(self, lines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Parse text lines into transaction rows using patterns."""
        import re
        rows = []
        
        for line in lines:
            text = line.get('text', '').strip()
            if not text:
                continue
            
            # Pattern: Date at start, amount at end, description in middle
            date_pattern = r'^(\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?)'
            amount_pattern = r'([-]?\$?[\d,]+\.?\d{0,2})$'
            
            date_match = re.search(date_pattern, text)
            amount_match = re.search(amount_pattern, text)
            
            if date_match and amount_match:
                date_str = date_match.group(1)
                amount_str = amount_match.group(1)
                
                # Extract description (between date and amount)
                desc_start = date_match.end()
                desc_end = amount_match.start()
                description = text[desc_start:desc_end].strip()
                
                if description:
                    rows.append({
                        'date': date_str,
                        'description': description,
                        'amount': amount_str
                    })
        
        return rows
    
    def _looks_like_date(self, text: str) -> bool:
        """Check if text looks like a date."""
        import re
        date_patterns = [
            r'^\d{1,2}[/-]\d{1,2}[/-]\d{2,4}$',
            r'^\d{4}[/-]\d{1,2}[/-]\d{1,2}$',
            r'^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{2,4}$'
        ]
        text = text.strip()
        return any(re.match(pattern, text, re.IGNORECASE) for pattern in date_patterns)
    
    def _looks_like_amount(self, text: str) -> bool:
        """Check if text looks like a monetary amount."""
        import re
        amount_pattern = r'^[-]?\$?[\d,]+\.?\d{0,2}$'
        text = text.strip()
        return bool(re.match(amount_pattern, text))
