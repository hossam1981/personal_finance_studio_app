"""
Azure Document Intelligence client helpers for bank statement extraction.
Supports prebuilt-bankStatement.us and prebuilt-layout models.
"""

import os
import logging
from typing import List, Dict, Any, Optional, Tuple
from azure.ai.formrecognizer import DocumentAnalysisClient
from azure.core.credentials import AzureKeyCredential
from azure.core.exceptions import HttpResponseError
import pandas as pd
from datetime import datetime

logger = logging.getLogger(__name__)

class AzureDocIntelClient:
    """Client for Azure Document Intelligence operations."""
    
    def __init__(self, endpoint: str = None, api_key: str = None):
        """Initialize Azure DI client with credentials from env or params."""
        self.endpoint = endpoint or os.getenv("AZURE_DI_ENDPOINT")
        self.api_key = api_key or os.getenv("AZURE_DI_API_KEY")
        
        if not self.endpoint or not self.api_key:
            raise ValueError("Azure DI endpoint and API key required. Set AZURE_DI_ENDPOINT and AZURE_DI_API_KEY.")
        
        self.client = DocumentAnalysisClient(
            endpoint=self.endpoint,
            credential=AzureKeyCredential(self.api_key)
        )
    
    def analyze_bank_statement(self, document_bytes: bytes) -> Optional[Dict[str, Any]]:
        """
        Analyze document using prebuilt-bankStatement.us model.
        Returns extracted transactions and metadata or None if failed.
        """
        try:
            logger.info("Attempting prebuilt-bankStatement.us extraction...")
            poller = self.client.begin_analyze_document(
                "prebuilt-bankStatement.us",
                document_bytes
            )
            result = poller.result()
            
            transactions = []
            statement_period = None
            account_info = {}
            
            for document in result.documents:
                # Extract statement period
                if hasattr(document.fields, 'statement_period'):
                    period = document.fields.statement_period
                    if period and hasattr(period, 'value'):
                        statement_period = {
                            'start': period.value.get('start'),
                            'end': period.value.get('end')
                        }
                
                # Extract account information
                if hasattr(document.fields, 'account_number'):
                    account_info['account_number'] = document.fields.account_number.value if document.fields.account_number else None
                
                # Extract transactions
                if hasattr(document.fields, 'transactions'):
                    trans_list = document.fields.transactions.value if document.fields.transactions else []
                    for trans in trans_list:
                        transaction = {}
                        if hasattr(trans, 'date'):
                            transaction['date'] = trans.date.value if trans.date else None
                        if hasattr(trans, 'description'):
                            transaction['description'] = trans.description.value if trans.description else None
                        if hasattr(trans, 'amount'):
                            transaction['amount'] = trans.amount.value if trans.amount else None
                        if hasattr(trans, 'type'):
                            transaction['type'] = trans.type.value if trans.type else None
                        
                        if transaction.get('date') or transaction.get('description') or transaction.get('amount'):
                            transactions.append(transaction)
            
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
        Analyze document using prebuilt-layout model as fallback.
        Returns tables, text, and structural information.
        """
        try:
            logger.info("Using prebuilt-layout extraction as fallback...")
            poller = self.client.begin_analyze_document(
                "prebuilt-layout",
                document_bytes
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
