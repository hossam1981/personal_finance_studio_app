
"""
Utility functions for the Personal Finance Studio app.
"""

import streamlit as st

# --- Localization ---

LOCALIZATION = {
    "en": {
        "title": "Personal Finance Studio",
        "language": "Language",
        "upload_label": "Upload Bank Statements (CSV, XLSX, PDF)",
        "upload_help": "Upload one or more files in CSV, XLSX, or PDF format.",
        "processing": "Processing...",
        "error_file_format": "Unsupported file format: {format}",
        "error_processing": "An error occurred during file processing: {error}",
        "income": "Income",
        "expenses": "Expenses",
        "left_to_spend": "Left to Spend",
        "this_month": "This Month",
        "allocation_summary": "Allocation Summary",
        "cash_flow_summary": "Cash Flow Summary",
        "planned": "Planned",
        "actual": "Actual",
        "savings_progress": "Savings Progress",
        "forecast": "Forecast",
        "transactions": "Transactions",
        "export_csv": "Export as CSV",
        "export_xlsx": "Export as XLSX",
        "budget_settings": "Budget Settings",
        "filters": "Filters",
        "date": "Date",
        "description": "Description",
        "amount": "Amount",
        "account": "Account",
        "category": "Category",
        "flags": "Flags",
        "sidebar_title": "Settings",
    },
    "ar": {
        "title": "استوديو التمويل الشخصي",
        "language": "لغة",
        "upload_label": "تحميل كشوفات الحساب البنكي (CSV, XLSX, PDF)",
        "upload_help": "قم بتحميل ملف واحد أو أكثر بتنسيق CSV أو XLSX أو PDF.",
        "processing": "يعالج...",
        "error_file_format": "تنسيق ملف غير مدعوم: {format}",
        "error_processing": "حدث خطأ أثناء معالجة الملف: {error}",
        "income": "دخل",
        "expenses": "نفقات",
        "left_to_spend": "المتبقي للإنفاق",
        "this_month": "هذا الشهر",
        "allocation_summary": "ملخص التخصيص",
        "cash_flow_summary": "ملخص التدفقات النقدية",
        "planned": "مخطط له",
        "actual": "فعلي",
        "savings_progress": "تقدم الادخار",
        "forecast": "تنبؤ بالمناخ",
        "transactions": "المعاملات",
        "export_csv": "تصدير كملف CSV",
        "export_xlsx": "تصدير كملف XLSX",
        "budget_settings": "إعدادات الميزانية",
        "filters": "المرشحات",
        "date": "تاريخ",
        "description": "وصف",
        "amount": "كمية",
        "account": "حساب",
        "category": "فئة",
        "flags": "أعلام",
        "sidebar_title": "إعدادات",
    },
}


def get_localizer(language="en"):
    """
    Returns a function that fetches a localized string for a given key.
    """

    def T(key, **kwargs):
        """
        Fetches a localized string for a given key and formats it with kwargs.
        """
        return LOCALIZATION.get(language, {}).get(key, key).format(**kwargs)

    return T


# --- Validation ---


def validate_uploaded_file(file):
    """
    Validates an uploaded file's extension.
    """
    if not file.name.lower().endswith((".csv", ".xlsx", ".pdf")):
        return False, "Invalid file type. Please upload a CSV, XLSX, or PDF file."
    return True, ""


# --- Styling ---


def load_css():
    """
    Loads custom CSS for styling the Streamlit app.
    """
    st.markdown(
        """
        <style>
            /* Main app styling */
            .main {
                background-color: #F8F9FA;
            }
            /* Card styling */
            .st-emotion-cache-183lzff {
                border: 1px solid #E0E0E0;
                border-radius: 10px;
                padding: 20px;
                background-color: white;
            }
            /* Chart styling */
            .st-vega-lite-container {
                border-radius: 10px;
                padding: 10px;
                background-color: white;
                border: 1px solid #E0E0E0;
            }
            /* Data editor styling */
            .stDataFrame {
                border-radius: 10px;
                border: 1px solid #E0E0E0;
            }
        </style>
    """,
        unsafe_allow_html=True,
    )
