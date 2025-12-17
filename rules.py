"""
Portable categorization and detection rules for transactions.
"""

from typing import Dict, List, Set, Tuple

# Category rules mapping keywords to categories
CATEGORY_RULES: Dict[str, List[str]] = {
    "Groceries": [
        "grocery", "supermarket", "whole foods", "trader joe", "kroger",
        "safeway", "albertsons", "walmart", "target", "costco", "sam's club",
        "fresh market", "food lion", "publix", "wegmans", "aldi", "lidl"
    ],
    "Restaurants": [
        "restaurant", "cafe", "coffee", "starbucks", "dunkin", "mcdonald",
        "burger", "pizza", "sushi", "thai", "chinese", "mexican", "italian",
        "bar", "grill", "diner", "bistro", "kitchen", "food", "eat"
    ],
    "Transportation": [
        "uber", "lyft", "taxi", "gas", "fuel", "shell", "exxon", "chevron",
        "bp", "citgo", "parking", "toll", "transit", "metro", "bus", "train",
        "airline", "flight", "car rental", "hertz", "enterprise", "avis"
    ],
    "Utilities": [
        "electric", "gas company", "water", "sewer", "trash", "internet",
        "comcast", "verizon", "at&t", "t-mobile", "sprint", "utility",
        "power company", "energy", "pge", "con edison", "duke energy"
    ],
    "Entertainment": [
        "netflix", "spotify", "hulu", "disney", "hbo", "amazon prime",
        "youtube", "movie", "theater", "cinema", "concert", "ticket",
        "game", "playstation", "xbox", "nintendo", "steam", "app store"
    ],
    "Shopping": [
        "amazon", "ebay", "etsy", "online", "store", "shop", "mall",
        "clothing", "shoes", "electronics", "best buy", "home depot",
        "lowe's", "ikea", "furniture", "decor", "fashion"
    ],
    "Healthcare": [
        "doctor", "hospital", "clinic", "pharmacy", "cvs", "walgreens",
        "rite aid", "medical", "dental", "vision", "insurance", "health",
        "prescription", "medicine", "lab", "radiology", "urgent care"
    ],
    "Insurance": [
        "insurance", "geico", "state farm", "allstate", "progressive",
        "liberty mutual", "farmers", "usaa", "premium", "policy"
    ],
    "Rent/Mortgage": [
        "rent", "mortgage", "lease", "apartment", "housing", "property",
        "real estate", "landlord", "property management"
    ],
    "Education": [
        "university", "college", "school", "tuition", "education",
        "course", "training", "books", "supplies", "student"
    ],
    "Fitness": [
        "gym", "fitness", "yoga", "pilates", "crossfit", "planet fitness",
        "la fitness", "equinox", "orange theory", "peloton", "workout"
    ],
    "Subscriptions": [
        "subscription", "membership", "monthly", "annual", "recurring",
        "auto renewal", "premium", "plus", "pro"
    ],
    "Travel": [
        "hotel", "airbnb", "booking", "expedia", "travel", "vacation",
        "resort", "motel", "lodge", "hostel", "trip"
    ],
    "Personal Care": [
        "salon", "barber", "spa", "massage", "nail", "beauty", "cosmetic",
        "skincare", "haircut", "grooming"
    ],
    "Charity": [
        "donation", "charity", "nonprofit", "foundation", "contribution",
        "fundraiser", "giving", "red cross", "united way"
    ],
    "Taxes": [
        "tax", "irs", "state tax", "federal tax", "property tax",
        "income tax", "sales tax", "tax payment"
    ],
    "Fees": [
        "fee", "charge", "penalty", "overdraft", "late fee", "service fee",
        "atm fee", "maintenance fee", "annual fee"
    ],
    "Income": [
        "payroll", "salary", "wage", "paycheck", "direct deposit",
        "employer", "bonus", "commission", "overtime", "reimbursement",
        "ach deposit", "deposit", "dir dep", "dirdep", "payroll deposit",
        "public partnersh", "cvs payroll"
    ],
    "Investment": [
        "investment", "stock", "bond", "mutual fund", "etf", "dividend",
        "brokerage", "vanguard", "fidelity", "schwab", "robinhood"
    ],
    "Savings": [
        "savings", "save", "deposit to savings", "emergency fund",
        "retirement", "401k", "ira", "roth"
    ]
}

# Transfer detection keywords
TRANSFER_KEYWORDS: Set[str] = {
    "transfer", "xfer", "trnsfr", "trnfr",
    "transfer to", "transfer from",
    "payment to", "payment from",
    "autopay", "auto pay", "automatic payment",
    "online transfer", "mobile transfer",
    "zelle", "venmo", "paypal", "cash app",
    "wire transfer", "ach transfer",
    "move money", "send money",
    "zelle sent", "zelle received", "venmo cashout"
}

# Refund detection keywords
REFUND_KEYWORDS: Set[str] = {
    "refund", "return", "reversal", "credit",
    "chargeback", "dispute credit",
    "adjustment", "correction",
    "reimbursement", "cashback",
    "price adjustment", "overpayment credit"
}

# Income detection keywords (for debit accounts)
INCOME_KEYWORDS: Set[str] = {
    "payroll", "salary", "wage", "pay",
    "direct deposit", "dd", "employer",
    "bonus", "commission", "overtime",
    "tax refund", "interest earned",
    "dividend", "distribution",
    "social security", "pension",
    "unemployment", "disability"
}

# Credit card payment keywords
PAYMENT_KEYWORDS: Set[str] = {
    "payment", "thank you", "payment received",
    "online payment", "mobile payment",
    "autopay", "automatic payment",
    "statement credit", "credit balance",
    "payment - thank you"
}

# Bill payment keywords
BILL_KEYWORDS: Set[str] = {
    "bill pay", "bill payment",
    "utility payment", "rent payment",
    "mortgage payment", "loan payment",
    "insurance payment", "subscription payment",
    "recurring payment", "scheduled payment"
}


def categorize_transaction(description: str, amount: float = None) -> str:
    """
    Categorize a transaction based on its description.
    Returns the most likely category or 'Uncategorized'.
    """
    description_lower = description.lower()
    
    # Check each category's keywords
    best_category = "Uncategorized"
    best_score = 0
    
    for category, keywords in CATEGORY_RULES.items():
        score = sum(1 for keyword in keywords if keyword in description_lower)
        if score > best_score:
            best_score = score
            best_category = category
    
    return best_category


def is_transfer(description: str) -> bool:
    """Check if transaction is likely a transfer."""
    description_lower = description.lower()
    return any(keyword in description_lower for keyword in TRANSFER_KEYWORDS)


def is_refund(description: str) -> bool:
    """Check if transaction is likely a refund."""
    description_lower = description.lower()
    return any(keyword in description_lower for keyword in REFUND_KEYWORDS)


def is_income(description: str, amount: float = None) -> bool:
    """Check if transaction is likely income."""
    description_lower = description.lower()
    
    # Check income keywords
    if any(keyword in description_lower for keyword in INCOME_KEYWORDS):
        return True
    
    # Large positive amounts might be income
    if amount and amount > 1000:
        return True
    
    return False


def is_payment(description: str) -> bool:
    """Check if transaction is likely a credit card payment."""
    description_lower = description.lower()
    return any(keyword in description_lower for keyword in PAYMENT_KEYWORDS)


def is_bill_payment(description: str) -> bool:
    """Check if transaction is likely a bill payment."""
    description_lower = description.lower()
    return any(keyword in description_lower for keyword in BILL_KEYWORDS)


def detect_transfer_pairs(transactions: List[Dict], window_days: int = 2) -> List[Tuple[int, int]]:
    """
    Detect likely transfer pairs in transactions.
    Returns list of (index1, index2) tuples for matching transfers.
    """
    from datetime import datetime, timedelta
    
    pairs = []
    used_indices = set()
    
    for i, trans1 in enumerate(transactions):
        if i in used_indices:
            continue
            
        # Look for matching opposite transaction
        for j, trans2 in enumerate(transactions[i+1:], start=i+1):
            if j in used_indices:
                continue
            
            # Check if amounts match (opposite signs)
            if abs(trans1['amount'] + trans2['amount']) < 0.01:
                # Check if dates are within window
                date1 = datetime.strptime(trans1['date'], '%Y-%m-%d')
                date2 = datetime.strptime(trans2['date'], '%Y-%m-%d')
                
                if abs((date2 - date1).days) <= window_days:
                    # Check if descriptions suggest transfer
                    if (is_transfer(trans1['description']) or 
                        is_transfer(trans2['description'])):
                        pairs.append((i, j))
                        used_indices.add(i)
                        used_indices.add(j)
                        break
    
    return pairs


def detect_refund_pairs(transactions: List[Dict], window_days: int = 14) -> List[Tuple[int, int]]:
    """
    Detect likely refund pairs in transactions.
    Returns list of (original_index, refund_index) tuples.
    """
    from datetime import datetime, timedelta
    
    pairs = []
    
    for i, trans in enumerate(transactions):
        if is_refund(trans['description']) and trans['amount'] > 0:
            # Look for original transaction
            refund_date = datetime.strptime(trans['date'], '%Y-%m-%d')
            
            for j in range(max(0, i - 30), i):  # Look back up to 30 transactions
                orig = transactions[j]
                
                # Check if amounts match (opposite signs)
                if abs(orig['amount'] + trans['amount']) < 0.01:
                    orig_date = datetime.strptime(orig['date'], '%Y-%m-%d')
                    
                    if (refund_date - orig_date).days <= window_days:
                        # Similar description or merchant
                        if any(word in trans['description'].lower() 
                              for word in orig['description'].lower().split()):
                            pairs.append((j, i))
                            break
    
    return pairs
