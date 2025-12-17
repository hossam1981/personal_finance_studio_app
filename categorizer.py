"""
Smart, dynamic categorization system with AI support and learning capabilities.
"""

import os
import json
import logging
import re
from typing import Dict, List, Optional, Tuple
from difflib import SequenceMatcher
import pandas as pd
from openai import OpenAI, AzureOpenAI

from rules import CATEGORY_RULES, categorize_transaction as rule_based_categorize

logger = logging.getLogger(__name__)


class SmartCategorizer:
    """
    Intelligent transaction categorizer with:
    - AI-powered categorization (when available)
    - Enhanced rule-based fallback with fuzzy matching
    - Learning from user corrections
    - Pattern recognition from historical data
    """
    
    def __init__(self, openai_key: str = None, use_azure: bool = False, db=None):
        """Initialize categorizer with optional AI support."""
        # Initialize AI client if available
        openai_key = openai_key or os.getenv("OPENAI_API_KEY")
        azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        azure_key = os.getenv("AZURE_OPENAI_API_KEY")
        
        if use_azure and azure_endpoint and azure_key:
            self.deployment_name = os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4")
            self.client = AzureOpenAI(
                azure_endpoint=azure_endpoint,
                api_key=azure_key,
                api_version="2024-02-01"
            )
            self.model_name = self.deployment_name
            self.ai_enabled = True
            logger.info("Using Azure OpenAI for categorization")
        elif openai_key:
            self.client = OpenAI(api_key=openai_key)
            self.model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            self.ai_enabled = True
            logger.info(f"Using OpenAI ({self.model_name}) for categorization")
        else:
            self.client = None
            self.model_name = None
            self.ai_enabled = False
            logger.info("AI categorization disabled. Using rule-based categorization.")
        
        # Database for learning from corrections
        self.db = db
        
        # Cache for learned patterns
        self._pattern_cache = None
        self._corrections_cache = None
        
        # Track AI connection failures to disable AI temporarily
        self._ai_failure_count = 0
        self._ai_disabled_until = None
        self._max_ai_failures = 3  # Disable AI after 3 consecutive failures
    
    def _should_use_ai(self) -> bool:
        """Check if AI should be used (not disabled due to failures)."""
        if not self.ai_enabled:
            return False
        
        # Check if AI is temporarily disabled due to failures
        if self._ai_disabled_until:
            from datetime import datetime, timedelta
            if datetime.now() < self._ai_disabled_until:
                return False
            else:
                # Re-enable after timeout
                self._ai_disabled_until = None
                self._ai_failure_count = 0
        
        return True
    
    def categorize(self, description: str, amount: float = None, 
                  sign: int = None, historical_transactions: List[Dict] = None) -> Tuple[str, float]:
        """
        Categorize a transaction using the best available method.
        
        Returns:
            Tuple of (category, confidence_score)
        """
        # Try AI categorization first if available and not disabled
        if self._should_use_ai():
            try:
                category, confidence = self._ai_categorize(description, amount, sign)
                if confidence > 0.7:  # High confidence threshold
                    self._ai_failure_count = 0  # Reset on success
                    return category, confidence
            except Exception as e:
                self._ai_failure_count += 1
                if self._ai_failure_count >= self._max_ai_failures:
                    from datetime import datetime, timedelta
                    self._ai_disabled_until = datetime.now() + timedelta(minutes=5)
                    logger.warning(f"AI disabled temporarily after {self._ai_failure_count} failures. Will retry in 5 minutes.")
                else:
                    logger.debug(f"AI categorization failed: {e}. Using fallback.")
        
        # Try learning from historical patterns
        if historical_transactions:
            category, confidence = self._pattern_match(description, amount, historical_transactions)
            if confidence > 0.6:
                return category, confidence
        
        # Try learned corrections
        if self.db:
            category, confidence = self._apply_learned_corrections(description, amount)
            if confidence > 0.8:
                return category, confidence
        
        # Enhanced rule-based categorization with fuzzy matching
        category, confidence = self._enhanced_rule_categorize(description, amount, sign)
        return category, confidence
    
    def _ai_categorize(self, description: str, amount: float = None, 
                      sign: int = None) -> Tuple[str, float]:
        """Use AI to categorize transaction."""
        system_prompt = """You are a financial transaction categorizer. 
        Categorize transactions into one of these categories:
        - Income
        - Groceries
        - Restaurants
        - Transportation
        - Utilities
        - Entertainment
        - Shopping
        - Healthcare
        - Insurance
        - Rent/Mortgage
        - Education
        - Fitness
        - Subscriptions
        - Travel
        - Personal Care
        - Charity
        - Taxes
        - Fees
        - Investment
        - Savings
        - Uncategorized (only if truly cannot determine)

        Consider the transaction description, amount, and whether it's income (positive) or expense (negative).
        Return JSON with "category" and "confidence" (0.0-1.0).
        """
        
        user_prompt = f"Categorize this transaction:\n"
        user_prompt += f"Description: {description}\n"
        if amount:
            user_prompt += f"Amount: ${amount:.2f}\n"
        if sign:
            user_prompt += f"Type: {'Income' if sign == 1 else 'Expense'}\n"
        
        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,  # Low temperature for consistency
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            category = result.get('category', 'Uncategorized')
            confidence = float(result.get('confidence', 0.7))
            
            # Validate category
            valid_categories = list(CATEGORY_RULES.keys()) + ['Income', 'Uncategorized']
            if category not in valid_categories:
                category = 'Uncategorized'
                confidence = 0.5
            
            return category, confidence
            
        except Exception as e:
            logger.error(f"AI categorization error: {e}")
            raise
    
    def _enhanced_rule_categorize(self, description: str, amount: float = None,
                                  sign: int = None) -> Tuple[str, float]:
        """Enhanced rule-based categorization with fuzzy matching."""
        description_lower = description.lower()
        
        # First, try exact keyword matching (fastest)
        best_category = "Uncategorized"
        best_score = 0
        
        for category, keywords in CATEGORY_RULES.items():
            # Count exact matches
            exact_matches = sum(1 for keyword in keywords if keyword in description_lower)
            
            # Also try fuzzy matching for partial words
            fuzzy_matches = 0
            for keyword in keywords:
                # Check if keyword appears as a word (not just substring)
                pattern = r'\b' + re.escape(keyword) + r'\b'
                if re.search(pattern, description_lower):
                    fuzzy_matches += 1
                # Check similarity for longer keywords
                elif len(keyword) > 5:
                    similarity = SequenceMatcher(None, keyword, description_lower).ratio()
                    if similarity > 0.7:  # 70% similarity threshold
                        fuzzy_matches += 0.5
            
            total_score = exact_matches + (fuzzy_matches * 0.5)
            
            if total_score > best_score:
                best_score = total_score
                best_category = category
        
        # Special handling for income - check for common income patterns
        if sign == 1:
            income_keywords = ['payroll', 'salary', 'deposit', 'direct deposit', 'employer', 
                             'paycheck', 'bonus', 'commission', 'ach deposit', 'dirdep',
                             'public partnersh', 'cvs payroll']
            # Check for income patterns even for smaller amounts
            if any(kw in description_lower for kw in income_keywords):
                best_category = "Income"
                best_score = 2.5
            # Large positive amounts are likely income
            elif amount and amount > 1000:
                best_category = "Income"
                best_score = 1.5
        
        # Special handling for Zelle/Venmo transfers
        if 'zelle' in description_lower or 'venmo' in description_lower:
            if 'received' in description_lower or 'cashout' in description_lower:
                if sign == 1:
                    best_category = "Income"
                    best_score = 2.0
                else:
                    # Could be a refund or transfer
                    best_score = max(best_score, 1.0)
            elif 'sent' in description_lower:
                # Likely a transfer, but check if it matches any category
                if best_score < 1.0:
                    best_category = "Uncategorized"
                    best_score = 0.5
        
        # Calculate confidence based on score
        if best_score >= 2:
            confidence = 0.9
        elif best_score >= 1:
            confidence = 0.75
        elif best_score > 0:
            confidence = 0.6
        else:
            confidence = 0.3
        
        return best_category, confidence
    
    def _pattern_match(self, description: str, amount: float,
                      historical_transactions: List[Dict]) -> Tuple[str, float]:
        """Match transaction to similar historical transactions."""
        if not historical_transactions:
            return "Uncategorized", 0.0
        
        description_lower = description.lower()
        best_match = None
        best_similarity = 0.0
        
        # Extract key words from description
        desc_words = set(re.findall(r'\b\w+\b', description_lower))
        
        for trans in historical_transactions:
            if trans.get('category') == 'Uncategorized':
                continue
            
            hist_desc = trans.get('description', '').lower()
            hist_words = set(re.findall(r'\b\w+\b', hist_desc))
            
            # Calculate word overlap
            common_words = desc_words.intersection(hist_words)
            if len(common_words) > 0:
                # Jaccard similarity
                union_words = desc_words.union(hist_words)
                similarity = len(common_words) / len(union_words) if union_words else 0
                
                # Boost similarity if amounts are similar (within 20%)
                if amount and trans.get('amount'):
                    amount_similarity = 1 - abs(amount - trans['amount']) / max(amount, trans['amount'], 1)
                    if amount_similarity > 0.8:
                        similarity *= 1.2
                
                if similarity > best_similarity:
                    best_similarity = similarity
                    best_match = trans
        
        if best_match and best_similarity > 0.4:
            confidence = min(0.8, best_similarity)
            return best_match.get('category', 'Uncategorized'), confidence
        
        return "Uncategorized", 0.0
    
    def _apply_learned_corrections(self, description: str, amount: float) -> Tuple[str, float]:
        """Apply learned patterns from user corrections."""
        if not self.db:
            return "Uncategorized", 0.0
        
        # Load corrections cache if not loaded
        if self._corrections_cache is None:
            try:
                corrections_df = self.db.read_corrections()
                self._corrections_cache = corrections_df
            except Exception as e:
                logger.warning(f"Could not load corrections: {e}")
                self._corrections_cache = pd.DataFrame()
        
        if self._corrections_cache.empty:
            return "Uncategorized", 0.0
        
        description_lower = description.lower()
        
        # Find exact matches first
        exact_match = self._corrections_cache[
            (self._corrections_cache['original_description'].str.lower() == description_lower) &
            (self._corrections_cache['original_amount'] == amount)
        ]
        
        if not exact_match.empty:
            category = exact_match.iloc[0].get('corrected_category')
            if category and pd.notna(category):
                return category, 0.95
        
        # Find fuzzy matches
        for _, row in self._corrections_cache.iterrows():
            orig_desc = str(row.get('original_description', '')).lower()
            similarity = SequenceMatcher(None, description_lower, orig_desc).ratio()
            
            if similarity > 0.8:  # 80% similarity
                category = row.get('corrected_category')
                if category and pd.notna(category):
                    confidence = 0.85 * similarity
                    return category, confidence
        
        return "Uncategorized", 0.0
    
    def batch_categorize(self, transactions: List[Dict], 
                        use_historical: bool = True,
                        batch_ai: bool = True) -> List[Dict]:
        """
        Categorize multiple transactions efficiently.
        Uses historical data for pattern matching when available.
        Optionally batches AI calls for better performance.
        """
        if not transactions:
            return []
        
        categorized = []
        historical = transactions if use_historical else []
        
        # Try batch AI categorization first if enabled and available
        if batch_ai and self._should_use_ai() and len(transactions) > 1:
            try:
                ai_results = self._batch_ai_categorize(transactions)
                if ai_results and len(ai_results) == len(transactions):
                    # Use AI results for all transactions
                    for i, trans in enumerate(transactions):
                        category, confidence = ai_results[i]
                        trans['category'] = category
                        trans['confidence'] = confidence
                        categorized.append(trans)
                    return categorized
            except Exception as e:
                logger.debug(f"Batch AI categorization failed: {e}. Using individual categorization.")
                # Fall through to individual categorization
        
        # Individual categorization (with fallbacks)
        for trans in transactions:
            description = trans.get('description', '')
            amount = trans.get('amount')
            sign = trans.get('sign')
            
            category, confidence = self.categorize(
                description, amount, sign, historical
            )
            
            trans['category'] = category
            trans['confidence'] = confidence
            categorized.append(trans)
        
        return categorized
    
    def _batch_ai_categorize(self, transactions: List[Dict]) -> List[Tuple[str, float]]:
        """Categorize multiple transactions in a single AI call."""
        system_prompt = """You are a financial transaction categorizer. 
        Categorize each transaction into one of these categories:
        - Income
        - Groceries
        - Restaurants
        - Transportation
        - Utilities
        - Entertainment
        - Shopping
        - Healthcare
        - Insurance
        - Rent/Mortgage
        - Education
        - Fitness
        - Subscriptions
        - Travel
        - Personal Care
        - Charity
        - Taxes
        - Fees
        - Investment
        - Savings
        - Uncategorized (only if truly cannot determine)

        Return a JSON object with a "results" array. Each result should have:
        - "category": the category name
        - "confidence": a number between 0.0 and 1.0
        """
        
        # Build user prompt with all transactions
        user_prompt = "Categorize these transactions:\n\n"
        for i, trans in enumerate(transactions):
            user_prompt += f"{i+1}. Description: {trans.get('description', '')}\n"
            if trans.get('amount'):
                user_prompt += f"   Amount: ${trans.get('amount'):.2f}\n"
            if trans.get('sign'):
                user_prompt += f"   Type: {'Income' if trans.get('sign') == 1 else 'Expense'}\n"
            user_prompt += "\n"
        
        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            result = json.loads(response.choices[0].message.content)
            results = result.get('results', [])
            
            # Validate and return results
            valid_categories = list(CATEGORY_RULES.keys()) + ['Income', 'Uncategorized']
            validated_results = []
            
            for res in results:
                category = res.get('category', 'Uncategorized')
                if category not in valid_categories:
                    category = 'Uncategorized'
                confidence = float(res.get('confidence', 0.7))
                validated_results.append((category, confidence))
            
            self._ai_failure_count = 0  # Reset on success
            return validated_results
            
        except Exception as e:
            logger.error(f"Batch AI categorization error: {e}")
            raise
    
    def learn_from_correction(self, original_desc: str, original_amount: float,
                             corrected_category: str):
        """Learn from a user correction for future categorization."""
        if not self.db:
            return
        
        try:
            self.db.save_correction(
                original_desc, original_amount, 
                category=corrected_category
            )
            # Invalidate cache
            self._corrections_cache = None
            logger.info(f"Learned correction: {original_desc} -> {corrected_category}")
        except Exception as e:
            logger.error(f"Failed to save correction: {e}")


def categorize_transactions_df(df: pd.DataFrame, categorizer: SmartCategorizer = None,
                              use_historical: bool = True) -> pd.DataFrame:
    """
    Convenience function to categorize a DataFrame of transactions.
    """
    if df.empty:
        return df
    
    if categorizer is None:
        categorizer = SmartCategorizer()
    
    # Convert DataFrame to list of dicts
    transactions = df.to_dict('records')
    
    # Categorize
    categorized = categorizer.batch_categorize(transactions, use_historical=use_historical)
    
    # Convert back to DataFrame
    result_df = pd.DataFrame(categorized)
    
    # Ensure category column exists
    if 'category' not in result_df.columns:
        result_df['category'] = 'Uncategorized'
    
    return result_df

