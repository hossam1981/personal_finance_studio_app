# 📋 TODO List - Personal Finance Studio

This document tracks all identified improvements and enhancements for the Personal Finance Studio application.

---

## 🔴 High Priority (Critical Bugs & Core Features)

### 1. Differentiate Credit Card vs Bank Statements
- **File**: `etl.py` and `app.py`
- **Issue**: Credit card statements are treated the same as bank statements
  - **Credit card statements have TWO sections:**
    - **"Payments, Credits and Adjustments"**: Negative amounts (e.g., -$900.00) = debt reduction (should be positive/income)
    - **"Standard Purchases"**: Positive amounts (e.g., $20.00) = debt increase/spending (should be negative/expense)
  - **OCR is not detecting these sections properly**
  - **Dates, descriptions, and amounts are being extracted incorrectly**
  - Balance represents debt, not available funds
  - **Logic is completely inverted from bank statements**
- **Fix**: 
  - **Detect credit card statement format** (look for "Payments, Credits" and "Standard Purchases" sections)
  - **Parse each section differently:**
    - Payments section: Negative amounts → convert to positive (debt reduction = income)
    - Purchases section: Positive amounts → convert to negative (spending = expense)
  - **Improve OCR patterns to handle credit card statement layout:**
    - Detect section headers ("Payments, Credits and Adjustments", "Standard Purchases")
    - Parse "Trans. date" and "Post date" columns
    - Handle multi-line descriptions
    - Better date format recognition (MM/DD/YY vs MM/DD/YYYY)
  - Add account type detection (credit card vs bank account)
  - Update KPI calculations to handle credit card debt separately
  - Add "Account Type" field to transactions table
  - Show credit card balance as "Debt" instead of "Balance"
- **Impact**: Currently misinterprets credit card transactions, showing incorrect financial picture. OCR extraction is failing for credit card statements.
- **Status**: ⏳ Pending

### 2. Fix Expense Calculation Bug
- **File**: `app.py` (Line 103)
- **Issue**: `left_to_spend = income + expenses` is incorrect
- **Fix**: Should be `left_to_spend = income - abs(expenses)` 
- **Impact**: KPI card showing wrong "Left to Spend" value
- **Status**: ✅ Completed

### 3. Implement True Upsert in Database
- **File**: `db.py` (Line 78)
- **Issue**: `upsert_transactions` uses `append` instead of true upsert
- **Fix**: Implement proper INSERT OR REPLACE/UPDATE logic using hash
- **Impact**: Duplicate transactions can be inserted
- **Status**: ⏳ Pending

### 4. Save Transaction Edits to Database
- **File**: `app.py` (Line 154)
- **Issue**: `st.data_editor` changes are not persisted
- **Fix**: Add callback to save edits using `db.log_edit()` and update database
- **Impact**: User edits are lost on page refresh
- **Status**: ⏳ Pending

### 5. Make Filters Functional
- **File**: `app.py` (Line 87)
- **Issue**: Filters are placeholders with hardcoded "default"
- **Fix**: 
  - Get actual accounts from database
  - Add date range filter
  - Apply filters to dashboard data
- **Impact**: Users cannot filter transactions
- **Status**: ⏳ Pending

### 6. Remove Hardcoded Poppler Path
- **File**: `etl.py` (Line 23)
- **Issue**: User-specific path hardcoded: `C:\Users\A854031\...`
- **Fix**: Use environment variable or config file
- **Impact**: Won't work for other users
- **Status**: ⏳ Pending

---

## 🟡 Medium Priority (User Experience & Features)

### 6. Add Search/Filter to Transaction Table
- **File**: `app.py`
- **Issue**: No way to search transactions
- **Fix**: 
  - Add search input box
  - Filter by description, category, amount
  - Add date range picker
- **Impact**: Difficult to find specific transactions
- **Status**: ⏳ Pending

### 7. Improve OCR Pattern Matching for Credit Card Statements
- **File**: `etl.py` (Lines 108-114)
- **Issue**: 
  - Only 3 regex patterns, may miss transaction formats
  - **Critical**: Not handling credit card statement format with two sections
  - Dates are being parsed incorrectly (11/18/25 vs 12/31/202)
  - Descriptions are truncated or incomplete
  - Amounts don't match statement values
- **Fix**: 
  - **Add section detection** (look for "Payments, Credits" and "Standard Purchases" headers)
  - **Parse credit card format**: "Trans. date | Post date | Description | Amount"
  - Add more date format patterns (MM/DD/YY, MM/DD/YYYY, etc.)
  - Better handling of negative amounts (parentheses, minus signs)
  - Handle multi-line descriptions (e.g., "LOWES #01035* HOLMDEL NJ" with sub-description)
  - Improve amount extraction (handle $ signs, commas, decimals)
  - Better handling of empty/missing transaction dates
- **Impact**: Credit card statements are not being extracted correctly - dates, descriptions, and amounts are wrong
- **Status**: ⏳ Pending

### 8. Add Monthly Trends Chart
- **File**: `app.py`
- **Issue**: No visualization of monthly income vs expenses over time
- **Fix**: 
  - Group transactions by month
  - Create bar chart showing income and expenses side-by-side
  - Add to dashboard
- **Impact**: Users can't see spending trends
- **Status**: ⏳ Pending

### 9. Improve Chart Styling
- **File**: `app.py` (Lines 117-132)
- **Issue**: Charts lack tooltips, use default colors
- **Fix**: 
  - Add pastel color scheme
  - Add interactive tooltips
  - Better chart titles and labels
  - Handle empty data gracefully
- **Impact**: Charts are basic and not user-friendly
- **Status**: ⏳ Pending

### 10. Add Progress Indicators for OCR
- **File**: `etl.py` (Line 99-104)
- **Issue**: No feedback during OCR processing (can be slow)
- **Fix**: 
  - Add progress bar using `st.progress()`
  - Show "Processing page X of Y"
  - Estimate time remaining
- **Impact**: Users don't know if app is working
- **Status**: ⏳ Pending

### 11. Enhance Transaction Table Display
- **File**: `app.py` (Line 154)
- **Issue**: Table shows raw data, not formatted
- **Fix**: 
  - Format dates consistently
  - Format amounts as currency ($X,XXX.XX)
  - Better column ordering
  - Category dropdown in editor
- **Impact**: Table is hard to read
- **Status**: ⏳ Pending

### 12. Add Savings Progress Visualization
- **File**: `app.py`
- **Issue**: Monthly savings goal not visualized
- **Fix**: 
  - Create progress bar/chart
  - Show current vs goal
  - Add to dashboard
- **Impact**: Users can't track savings progress
- **Status**: ⏳ Pending

---

## 🟢 Low Priority (Nice to Have)

### 13. Enhanced Categorization Rules
- **File**: `etl.py` (Lines 196-202)
- **Issue**: Only 2 basic rules (supermarket, restaurant)
- **Fix**: 
  - Add more categories (Bills, Transportation, Entertainment, etc.)
  - Use keyword matching
  - Allow user-defined rules
- **Impact**: Most transactions stay "uncategorized"
- **Status**: ⏳ Pending

### 14. Better Forecast Error Handling
- **File**: `forecast.py` (Line 34)
- **Issue**: Fails silently with insufficient data
- **Fix**: 
  - Better error messages
  - Try alternative forecasting methods
  - Show confidence intervals
- **Impact**: Forecast may not work with limited data
- **Status**: ⏳ Pending

### 15. Database Query Filtering
- **File**: `db.py` (Line 88)
- **Issue**: `query_transactions` only accepts raw SQL
- **Fix**: 
  - Add helper functions for common queries
  - Filter by date range, category, account
  - Add pagination support
- **Impact**: Hard to query specific data
- **Status**: ⏳ Pending

### 16. More Validation Functions
- **File**: `utils.py` (Line 93)
- **Issue**: `validate_uploaded_file` defined but not used
- **Fix**: 
  - Use validation in file upload
  - Add date validation
  - Add amount validation
- **Impact**: Less robust error handling
- **Status**: ⏳ Pending

### 17. Optimize OCR Configuration
- **File**: `etl.py` (Line 103)
- **Issue**: Using default OCR config
- **Fix**: 
  - Use custom config for financial documents
  - Optimize for table recognition
  - Pre-process images (contrast, noise reduction)
- **Impact**: OCR may be slower/less accurate
- **Status**: ⏳ Pending

### 18. Add Database Migration/Versioning
- **File**: `db.py`
- **Issue**: No way to update schema if needed
- **Fix**: 
  - Add version tracking
  - Migration scripts
  - Backward compatibility
- **Impact**: Hard to update database structure
- **Status**: ⏳ Pending

### 19. Add Export Filters
- **File**: `app.py` (Lines 160-174)
- **Issue**: Exports all data, no filtering
- **Fix**: 
  - Export only filtered/visible transactions
  - Add date range to export
  - Export selected categories only
- **Impact**: Exports may be too large
- **Status**: ⏳ Pending

### 20. Improve Forecast Model
- **File**: `forecast.py`
- **Issue**: Fixed 6-month forecast, no seasonal adjustment
- **Fix**: 
  - Make forecast period configurable
  - Add seasonal decomposition
  - Show confidence intervals
  - Multiple model options
- **Impact**: Forecast may not be accurate
- **Status**: ⏳ Pending

### 21. Add Transaction Duplicate Detection UI
- **File**: `app.py`
- **Issue**: No way to see/remove duplicates
- **Fix**: 
  - Highlight duplicate transactions
  - Add "Remove Duplicates" button
  - Show duplicate count
- **Impact**: Duplicates clutter the data
- **Status**: ⏳ Pending

### 22. Add Budget Tracking
- **File**: `app.py` (Line 83)
- **Issue**: Budget settings placeholder
- **Fix**: 
  - Save budget per category
  - Show budget vs actual
  - Alerts when over budget
- **Impact**: No budget tracking functionality
- **Status**: ⏳ Pending

### 23. Add Data Backup/Restore
- **File**: `db.py`
- **Issue**: No backup functionality
- **Fix**: 
  - Export database to file
  - Import from backup
  - Scheduled backups
- **Impact**: Risk of data loss
- **Status**: ⏳ Pending

### 24. Improve Error Messages
- **File**: Multiple files
- **Issue**: Generic error messages
- **Fix**: 
  - More specific error messages
  - User-friendly explanations
  - Suggested solutions
- **Impact**: Users don't know how to fix errors
- **Status**: ⏳ Pending

### 25. Add Unit Tests
- **File**: New file `tests/`
- **Issue**: No tests exist
- **Fix**: 
  - Add pytest tests
  - Test ETL functions
  - Test database operations
  - Test forecast functions
- **Impact**: No way to verify code works
- **Status**: ⏳ Pending

---

## 📊 Progress Tracking

### Completed ✅
- None yet

### In Progress 🚧
- None yet

### Pending ⏳
- All items listed above

---

## 🎯 Sprint Planning

### Sprint 1 (Critical Fixes)
- [ ] Differentiate credit card vs bank statements
- [ ] Fix expense calculation bug
- [ ] Implement true upsert
- [ ] Save transaction edits
- [ ] Make filters functional
- [ ] Remove hardcoded paths

### Sprint 2 (User Experience)
- [ ] Add search/filter
- [ ] Improve OCR patterns
- [ ] Add monthly trends
- [ ] Better chart styling
- [ ] Progress indicators

### Sprint 3 (Polish & Features)
- [ ] Enhanced categorization
- [ ] Better forecast handling
- [ ] Database query helpers
- [ ] Export filters
- [ ] Budget tracking

---

## 📝 Notes

- **Last Updated**: 2025-01-XX
- **Current Version**: v1.0.0
- **Target Version for Next Release**: v1.1.0

---

## 🔗 Related Files

- `app.py` - Main UI (178 lines)
- `etl.py` - Data processing (489 lines)
- `db.py` - Database operations (122 lines)
- `forecast.py` - Forecasting (67 lines)
- `utils.py` - Utilities (139 lines)

---

**Legend:**
- 🔴 High Priority - Critical bugs or missing core features
- 🟡 Medium Priority - Important UX improvements
- 🟢 Low Priority - Nice to have enhancements

