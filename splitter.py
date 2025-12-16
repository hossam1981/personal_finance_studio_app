"""
Multi-statement document splitter for detecting and grouping statement boundaries.
"""

import re
import logging
from typing import List, Dict, Any, Tuple, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

class StatementSplitter:
    """Detects and splits multi-statement PDFs into logical groups."""
    
    def __init__(self):
        self.boundary_patterns = [
            r'statement\s+of\s+account',
            r'statement\s+period',
            r'account\s+statement',
            r'page\s+\d+\s+of\s+\d+',
            r'account\s+number.*\d{4,}',
            r'member\s+fdic',
            r'equal\s+housing\s+lender'
        ]
        
    def detect_boundaries(self, layout_output: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Detect statement boundaries and group pages.
        Returns list of groups with page ranges and metadata.
        """
        if not layout_output or 'pages' not in layout_output:
            return []
        
        pages = layout_output['pages']
        groups = []
        current_group = None
        
        for page in pages:
            page_num = page['page_number']
            page_text = " ".join([line.get('text', '') for line in page.get('lines', [])])
            page_text_lower = page_text.lower()
            
            # Check for statement boundary markers
            is_boundary = self._is_statement_boundary(page_text_lower, page_num)
            
            # Extract metadata
            period = self._extract_statement_period(page_text)
            account = self._extract_account_number(page_text)
            
            if is_boundary:
                # Start new group
                if current_group and current_group['pages']:
                    groups.append(current_group)
                
                current_group = {
                    'pages': [page_num],
                    'start_page': page_num,
                    'end_page': page_num,
                    'statement_period': period,
                    'account_number': account,
                    'metadata': {}
                }
            elif current_group:
                # Add to current group
                current_group['pages'].append(page_num)
                current_group['end_page'] = page_num
                
                # Update metadata if found
                if period and not current_group['statement_period']:
                    current_group['statement_period'] = period
                if account and not current_group['account_number']:
                    current_group['account_number'] = account
            else:
                # First page, start initial group
                current_group = {
                    'pages': [page_num],
                    'start_page': page_num,
                    'end_page': page_num,
                    'statement_period': period,
                    'account_number': account,
                    'metadata': {}
                }
        
        # Add final group
        if current_group and current_group['pages']:
            groups.append(current_group)
        
        # Assign statement IDs
        groups = self.assign_statement_ids(groups)
        
        logger.info(f"Detected {len(groups)} statement groups")
        return groups
    
    def _is_statement_boundary(self, text: str, page_num: int) -> bool:
        """Check if page represents a statement boundary."""
        # First page is always a boundary
        if page_num == 1:
            return True
        
        # Check for strong boundary indicators
        strong_indicators = [
            'statement of account',
            'statement period',
            'account statement'
        ]
        
        for indicator in strong_indicators:
            if indicator in text:
                # Check if it's near the top of the page (first 20% of text)
                text_position = text.find(indicator)
                if text_position < len(text) * 0.2:
                    return True
        
        # Check for page reset pattern (e.g., "Page 1 of X")
        if re.search(r'page\s+1\s+of\s+\d+', text):
            return True
        
        return False
    
    def _extract_statement_period(self, text: str) -> Optional[Dict[str, str]]:
        """Extract statement period from text."""
        # Patterns for statement period
        patterns = [
            r'statement\s+period[:\s]+(\w+\s+\d{1,2},?\s+\d{4})\s+(?:to|-)\s+(\w+\s+\d{1,2},?\s+\d{4})',
            r'(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s+(?:to|-|through)\s+(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
            r'for\s+the\s+period\s+(\w+\s+\d{1,2},?\s+\d{4})\s+(?:to|-)\s+(\w+\s+\d{1,2},?\s+\d{4})'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    start_str = match.group(1)
                    end_str = match.group(2)
                    
                    # Try to parse dates
                    start_date = self._parse_date(start_str)
                    end_date = self._parse_date(end_str)
                    
                    if start_date and end_date:
                        return {
                            'start': start_date.strftime('%Y-%m-%d'),
                            'end': end_date.strftime('%Y-%m-%d'),
                            'raw': f"{start_str} to {end_str}"
                        }
                except:
                    continue
        
        return None
    
    def _extract_account_number(self, text: str) -> Optional[str]:
        """Extract account number from text."""
        # Patterns for account number
        patterns = [
            r'account\s+(?:number|#)[:\s]+(?:[\*X]+)?(\d{4,})',
            r'account\s+ending\s+in[:\s]+(\d{4})',
            r'(?:checking|savings|credit\s+card)\s+(?:[\*X]+)?(\d{4,})'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1)
        
        return None
    
    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse date string into datetime object."""
        from dateutil import parser
        
        try:
            # Try dateutil parser first (handles many formats)
            return parser.parse(date_str)
        except:
            pass
        
        # Try specific formats
        formats = [
            '%m/%d/%Y',
            '%m-%d-%Y',
            '%Y-%m-%d',
            '%B %d, %Y',
            '%b %d, %Y',
            '%m/%d/%y',
            '%d/%m/%Y'
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except:
                continue
        
        return None
    
    def assign_statement_ids(self, groups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Assign stable statement IDs to each group."""
        for i, group in enumerate(groups):
            # Build ID from available metadata
            parts = []
            
            # Add account number if available
            if group.get('account_number'):
                parts.append(f"acct{group['account_number'][-4:]}")
            else:
                parts.append(f"stmt{i+1}")
            
            # Add period if available
            if group.get('statement_period'):
                period = group['statement_period']
                if isinstance(period, dict) and 'start' in period:
                    # Use start date for ID
                    date_str = period['start'].replace('-', '')[:6]  # YYYYMM
                    parts.append(date_str)
                else:
                    parts.append(f"period{i+1}")
            
            group['statement_id'] = "-".join(parts)
        
        return groups
    
    def slice_document(self, document_bytes: bytes, groups: List[Dict[str, Any]]) -> List[Tuple[bytes, Dict[str, Any]]]:
        """
        Slice document into separate statement groups.
        Returns list of (document_slice, group_metadata) tuples.
        
        Note: This is a placeholder. Actual PDF slicing would require PyPDF2 or similar.
        For now, returns the full document with group metadata.
        """
        # In production, would use PyPDF2 to extract page ranges
        # For now, return full document with metadata for each group
        result = []
        
        for group in groups:
            # In real implementation, would extract pages group['start_page'] to group['end_page']
            # document_slice = extract_pages(document_bytes, group['start_page'], group['end_page'])
            
            result.append((document_bytes, group))
        
        return result
