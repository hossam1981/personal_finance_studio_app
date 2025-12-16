# 💰 Personal Finance Studio

A comprehensive Streamlit-based personal finance management application that helps you track, analyze, and forecast your financial transactions from bank statements.

![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
![Streamlit](https://img.shields.io/badge/streamlit-latest-red.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Version](https://img.shields.io/badge/version-1.0.0-blue.svg)


PDF Upload
    ↓
Azure DI (Layout Model)
    ↓
Extract tables & text
    ↓
Filter transaction pages
    ↓
Extract rows from tables
    ↓
ChatGPT normalizes
    ↓
Save to Database
## 📋 Table of Contents

- [Features](#-features)
- [Installation](#-installation)
- [Setup Instructions](#-setup-instructions)
- [Usage Guide](#-usage-guide)
- [Project Structure](#-project-structure)
- [Requirements](#-requirements)
- [Troubleshooting](#-troubleshooting)
- [Version History](#-version-history)
- [Contributing](#-contributing)

## ✨ Features

### Core Functionality
- **Multi-format Support**: Upload bank statements in CSV, XLSX, or PDF formats
- **OCR Processing**: Automatic text extraction from scanned PDF statements using Tesseract
- **Smart Data Normalization**: Automatically detects and maps transaction columns (date, description, amount)
- **Transaction Categorization**: Intelligent categorization with customizable rules
- **Transfer & Refund Detection**: Automatically flags transfers and refunds

### Dashboard & Analytics
- **Real-time KPIs**: Income, Expenses, and Left to Spend metrics
- **Interactive Charts**: 
  - Allocation Summary (Donut Chart)
  - Cash Flow by Category (Pie Chart)
  - Monthly Income vs Expenses Forecast (Line Chart)
- **Editable Transaction Grid**: Inline editing of categories and transaction details
- **Data Export**: Export cleaned data as CSV or XLSX

### User Experience
- **Bilingual Support**: English and Arabic language support
- **Responsive Design**: Clean, modern UI with pastel color scheme
- **Error Handling**: Graceful error handling with helpful messages
- **SQLite Database**: Persistent storage with transaction history

## 🚀 Installation

### Prerequisites

- Python 3.11 or higher
- pip (Python package manager)
- Tesseract OCR (for PDF processing)
- Poppler (for PDF to image conversion)

### Step 1: Clone or Download the Project

```bash
# If using git
git clone <repository-url>
cd Personal_Finance_Studio

# Or simply download and extract the project folder
```

### Step 2: Install Python Dependencies

```bash
pip install -r requirements.txt
```

This will install:
- `streamlit` - Web framework
- `pandas` - Data manipulation
- `altair` - Charting library
- `statsmodels` - Forecasting
- `openpyxl` - Excel file support
- `xlsxwriter` - Excel export
- `pdfplumber` - PDF text extraction
- `pytesseract` - OCR integration
- `pdf2image` - PDF to image conversion

### Step 3: Install Tesseract OCR

#### Windows:
1. Download Tesseract installer from: [https://github.com/UB-Mannheim/tesseract/wiki](https://github.com/UB-Mannheim/tesseract/wiki)
2. Run the installer
3. **Important**: Check the box "Add Tesseract to system PATH" during installation
4. Default installation path: `C:\Program Files\Tesseract-OCR\`

#### macOS:
```bash
brew install tesseract
```

#### Linux (Ubuntu/Debian):
```bash
sudo apt-get install tesseract-ocr
```

### Step 4: Install Poppler

#### Windows:
1. Download Poppler from: [https://github.com/oschwartz10612/poppler-windows/releases/](https://github.com/oschwartz10612/poppler-windows/releases/)
2. Extract the ZIP file to a permanent location (e.g., `C:\poppler`)
3. Add the `bin` folder to your system PATH:
   - Example: `C:\poppler-25.12.0\Library\bin`
   - See [PATH Setup](#path-setup) section below

#### macOS:
```bash
brew install poppler
```

#### Linux (Ubuntu/Debian):
```bash
sudo apt-get install poppler-utils
```

### Step 5: Configure Paths (Optional)

If Tesseract or Poppler are installed in non-standard locations, update the paths in `etl.py`:

```python
# In etl.py, line 23-26
POPPLER_PATH = r"C:\Users\YourUsername\Downloads\Release-25.12.0-0\poppler-25.12.0\Library\bin"
TESSERACT_PATH = None  # Set to specific path if needed, e.g., r"C:\Program Files\Tesseract-OCR\tesseract.exe"
```

## 🔧 Setup Instructions

### PATH Setup (Windows)

If you need to manually add Tesseract or Poppler to your PATH:

1. Press `Windows Key` and type "env"
2. Click "Edit the system environment variables"
3. Click "Environment Variables..."
4. Under "User variables" or "System variables", find and select "Path"
5. Click "Edit..."
6. Click "New" and add the path to the `bin` folder:
   - For Tesseract: `C:\Program Files\Tesseract-OCR`
   - For Poppler: `C:\poppler-25.12.0\Library\bin` (or your installation path)
7. Click "OK" on all windows
8. **Restart your terminal/command prompt** for changes to take effect

### Verify Installation

Test if Tesseract is accessible:
```bash
tesseract --version
```

Test if Poppler is accessible:
```bash
pdftoppm -h
```

## 📖 Usage Guide

### Starting the Application

1. Open a terminal/command prompt in the project directory
2. Run the Streamlit app:
   ```bash
   streamlit run app.py
   ```
3. The app will open in your default browser at `http://localhost:8501`

### Uploading Bank Statements

1. **In the Sidebar**:
   - Click "Upload Bank Statements (CSV, XLSX, PDF)"
   - Select one or more files
   - Wait for processing to complete

2. **Review Raw Data** (Optional):
   - Expand "View Raw Extracted Data" to see what was extracted
   - Verify the data looks correct

3. **Check Processing Status**:
   - Green success message = Data processed successfully
   - Yellow warning = Data processed but no transactions found
   - Red error = Processing failed (check error message)

### Using the Dashboard

#### KPI Cards
- **Income**: Sum of all positive transactions
- **Expenses**: Sum of all negative transactions
- **Left to Spend**: Income minus expenses

#### Charts
- **Allocation Summary**: Visual breakdown of expenses vs available funds
- **Cash Flow Summary**: Expenses grouped by category
- **Forecast**: Projected income and expenses for the next 6 months

#### Transaction Table
- **Edit Categories**: Click on any category cell to change it
- **Edit Descriptions**: Modify transaction descriptions as needed
- **Add/Delete Rows**: Use the "+" and "-" buttons to manage transactions

### Exporting Data

1. Make any edits to transactions in the table
2. Scroll to the bottom of the page
3. Click either:
   - **"Export as CSV"** - Downloads as `transactions.csv`
   - **"Export as XLSX"** - Downloads as `transactions.xlsx`

### Language Support

- Click the language dropdown in the sidebar
- Select "en" for English or "ar" for Arabic
- The entire interface will update immediately

## 📁 Project Structure

```
Personal_Finance_Studio/
│
├── app.py                 # Main Streamlit application
├── etl.py                 # Data extraction, transformation, and loading
├── db.py                  # SQLite database operations
├── forecast.py            # Financial forecasting functions
├── utils.py               # Utility functions (localization, validation)
├── requirements.txt        # Python dependencies
├── README.md              # This file
└── finance_studio.db      # SQLite database (created automatically)
```

### File Descriptions

- **`app.py`**: Main application entry point. Handles UI, user interactions, and dashboard rendering.
- **`etl.py`**: Core data processing logic:
  - File ingestion (CSV, XLSX, PDF)
  - OCR processing for PDFs
  - Data normalization and column mapping
  - Transaction categorization
  - Transfer/refund detection
- **`db.py`**: Database operations:
  - SQLite connection management
  - Transaction upsert operations
  - Query functions
  - Edit logging
- **`forecast.py`**: Time-series forecasting using Holt-Winters method
- **`utils.py`**: Helper functions:
  - Localization (English/Arabic)
  - File validation
  - CSS styling

## 📦 Requirements

### Python Packages
All dependencies are listed in `requirements.txt`:
- streamlit
- pandas
- altair
- statsmodels
- openpyxl
- xlsxwriter
- pdfplumber
- pytesseract
- pdf2image

### System Dependencies
- **Tesseract OCR**: Required for PDF text extraction
- **Poppler**: Required for converting PDF pages to images

## 🔍 Troubleshooting

### Issue: "Tesseract is not installed or not in your PATH"

**Solution:**
1. Verify Tesseract is installed: `tesseract --version`
2. If not found, reinstall Tesseract and ensure "Add to PATH" is checked
3. Restart your terminal/command prompt
4. Alternatively, set `TESSERACT_PATH` in `etl.py` to the full path of `tesseract.exe`

### Issue: "Poppler is not installed or not in your PATH"

**Solution:**
1. Verify Poppler is installed: `pdftoppm -h`
2. If not found, download and extract Poppler
3. Add the `bin` folder to your system PATH (see PATH Setup section)
4. Restart your terminal
5. Alternatively, update `POPPLER_PATH` in `etl.py` to your Poppler installation path

### Issue: "Could not extract any transaction data"

**Possible Causes:**
- PDF format is not recognized
- OCR patterns don't match your statement format
- Statement is too blurry or low quality

**Solutions:**
1. Check the "View Raw Extracted Data" expander to see what was extracted
2. Try converting PDF to CSV/XLSX manually first
3. Ensure PDF is clear and readable
4. Check terminal logs for detailed error messages

### Issue: "No tables found in PDF"

**Solution:**
- The app will automatically fall back to OCR
- Ensure Tesseract and Poppler are properly installed
- Check that the PDF contains readable text (not just images)

### Issue: Charts not displaying

**Possible Causes:**
- No transaction data
- All amounts are zero
- Date parsing failed

**Solutions:**
1. Verify transactions were imported successfully
2. Check that amounts are numeric
3. Ensure dates are in a recognizable format

### Issue: Database errors

**Solution:**
1. Delete `finance_studio.db` and restart the app (database will be recreated)
2. Check file permissions in the project directory
3. Ensure SQLite is working: `python -c "import sqlite3; print(sqlite3.sqlite_version)"`

## 🎨 Customization

### Adding New Categories

Edit the `categorize_transactions` function in `etl.py`:

```python
def apply_category(description):
    description_lower = description.lower()
    if "supermarket" in description_lower or "grocery" in description_lower:
        return "Groceries"
    if "restaurant" in description_lower or "cafe" in description_lower:
        return "Dining Out"
    # Add your custom rules here
    return "uncategorized"
```

### Changing Color Scheme

Edit the color values in `app.py` chart sections:

```python
colors = ['#E1BEE7', '#BBDEFB', '#C5E1A5', ...]  # Pastel colors
```

### Adding New Languages

Edit `LOCALIZATION` dictionary in `utils.py`:

```python
LOCALIZATION = {
    "en": {...},
    "ar": {...},
    "fr": {  # Add French
        "title": "Studio de Finance Personnelle",
        ...
    }
}
```

## 📜 Version History

### Version 1.0.0 (Current)
- ✅ Initial stable release
- ✅ Multi-format file support (CSV, XLSX, PDF)
- ✅ OCR processing with Tesseract
- ✅ Interactive dashboard with charts
- ✅ Transaction categorization
- ✅ Bilingual support (English/Arabic)
- ✅ Data export functionality
- ✅ SQLite database integration

### Upcoming Features (v1.1.0)
- 🔄 Enhanced OCR pattern matching
- 🔄 Advanced filtering and search
- 🔄 Monthly trends visualization
- 🔄 Improved chart styling
- 🔄 Better transaction table formatting

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🙏 Acknowledgments

- Streamlit team for the amazing framework
- Tesseract OCR for text recognition
- Poppler for PDF processing
- All open-source contributors

## 📧 Support

For issues, questions, or suggestions:
- Open an issue on GitHub
- Check the Troubleshooting section above
- Review terminal logs for detailed error messages

---

**Made with ❤️ for better personal finance management**

 Completed Modules
1-azure_doc_intel.py - Azure Document Intelligence integration
- Prebuilt bank statement model (primary)
- Layout model (fallback)
- Page filtering and row extraction
- splitter.py - Multi-statement document detection
- Boundary detection for grouped statements
- Statement ID generation
- Metadata extraction
- normalizer.py - Intelligent transaction normalization
- Azure OpenAI structured output (optional)
Rule-based fallback
Pydantic schema enforcement
rules.py - Portable categorization rules
Category mapping
Transfer/refund detection
Income/expense classification
forecast.py - Financial forecasting
Holt-Winters exponential smoothing
Moving average fallback
Budget variance analysis
db.py - SQLite database operations
Transaction storage with statement_id
Budget management
Edit logging for learning
app.py - Streamlit application
Phase 1: Ingestion and validation
Phase 2: Calculations after confirmation
Multi-tab interface
Cost preview panel
requirements.txt - All dependencies
env.template - Environment variable template
🚀 To Run the Application
Install dependencies:
   pip install -r requirements.txt
Set up Azure credentials:
Copy env.template to .env
Add your Azure Document Intelligence credentials
(Optional) Add Azure OpenAI credentials for AI normalization
Run the app:
   streamlit run app.py


📋 Key Features
Bank-agnostic: Works with ANY bank statement format
Multi-format support: CSV, XLSX, PDF, Images
Azure AI integration: Intelligent document extraction
Phased approach: Validate data before calculations
Smart detection: Transfers, refunds, categories
Financial analytics: Dashboard, budgets, forecasts
Local storage: SQLite database
Cost control: Page filtering, caching, free tier support

🔧 Configuration
The app works with or without Azure services:

With Azure DI: Full PDF/image extraction
Without Azure DI: CSV/Excel only
With Azure OpenAI: AI-powered normalization
Without Azure OpenAI: Rule-based normalization
The application is fully modular and ready to use. It provides a comprehensive solution for personal finance management that works with any bank's statement format.