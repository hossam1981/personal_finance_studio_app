"""
Personal Finance Studio - Bank-agnostic financial statement analyzer
"""

import streamlit as st
import pandas as pd
import altair as alt
from datetime import datetime, timedelta
import os
from typing import List, Dict, Any
import logging
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Import modules
import etl  # Original ETL module with PDF processing
from azure_doc_intel import AzureDocIntelClient
from splitter import StatementSplitter
from normalizer import TransactionNormalizer, Transaction
from db import FinanceDB
import rules
from rules import CATEGORY_RULES
import forecast
from categorizer import SmartCategorizer, categorize_transactions_df

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Page config
st.set_page_config(
    page_title="Personal Finance Studio",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize session state
if 'data_confirmed' not in st.session_state:
    st.session_state.data_confirmed = False
if 'transactions' not in st.session_state:
    st.session_state.transactions = pd.DataFrame()
if 'statement_groups' not in st.session_state:
    st.session_state.statement_groups = []

# Initialize services
@st.cache_resource
def init_services():
    """Initialize all services with caching."""
    # TESTING MODE: Clean database on startup
    if os.getenv("TESTING_MODE", "true").lower() == "true":
        db_path = "finance_studio.db"
        if os.path.exists(db_path):
            try:
                os.remove(db_path)
                logger.info("Testing mode: Cleaned database on startup")
            except Exception as e:
                logger.warning(f"Could not clean database: {e}")
    
    try:
        doc_intel = AzureDocIntelClient()
    except ValueError as e:
        st.warning(f"Azure Document Intelligence not configured: {e}")
        doc_intel = None
    
    # Initialize normalizer with OpenAI or Azure OpenAI
    openai_key = os.getenv("OPENAI_API_KEY")
    use_azure = bool(os.getenv("AZURE_OPENAI_ENDPOINT"))
    
    if openai_key or use_azure:
        normalizer = TransactionNormalizer(openai_key=openai_key, use_azure=use_azure)
    else:
        st.info("OpenAI not configured. Using rule-based normalization.")
        normalizer = TransactionNormalizer()
    
    db = FinanceDB()
    splitter = StatementSplitter()
    
    # Initialize categorizer with AI support
    openai_key = os.getenv("OPENAI_API_KEY")
    use_azure = bool(os.getenv("AZURE_OPENAI_ENDPOINT"))
    categorizer = SmartCategorizer(openai_key=openai_key, use_azure=use_azure, db=db)
    
    return doc_intel, normalizer, db, splitter, categorizer

doc_intel, normalizer, db, splitter, categorizer = init_services()

# Helper function to process uploaded files
def process_files(uploaded_files: List, file_settings: Dict):
    """Process uploaded files through the ingestion pipeline using Azure DI + ChatGPT."""
    
    progress = st.progress(0, text="Processing files...")
    all_transactions = []
    
    for i, file in enumerate(uploaded_files):
        progress.progress((i + 1) / len(uploaded_files), text=f"Processing {file.name}...")
        
        # Initialize transactions for this file - prevents UnboundLocalError
        transactions = []
        
        try:
            settings = file_settings.get(file.name, {})
            
            # Read file content
            file_bytes = file.read()
            file.seek(0)  # Reset for potential re-reading
            
            # Process based on file type
            if file.name.lower().endswith(('.csv', '.xlsx')):
                # Direct processing for structured files
                st.info(f"📄 Processing {file.name}...")
                
                if file.name.lower().endswith('.csv'):
                    df = pd.read_csv(file)
                else:
                    df = pd.read_excel(file)
                
                # Generate statement ID
                statement_id = f"stmt_{file.name}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
                
                # Convert to transaction rows
                rows = df.to_dict('records')
                
                # Ensure ChatGPT is configured for normalization
                if not normalizer.is_ai_enabled:
                    st.error("❌ ChatGPT is required for transaction normalization")
                    st.info("Add OPENAI_API_KEY to your .env file")
                    continue
                
                # Use ChatGPT for intelligent normalization
                st.info("🤖 Using ChatGPT for intelligent normalization...")
                transactions = normalizer.agentic_normalize(
                    rows,
                    settings.get('statement_type', 'Debit'),
                    settings.get('amount_column_type', 'single'),
                    statement_id
                )
                
            elif file.name.lower().endswith('.pdf'):
                # PDF processing - Azure DI + ChatGPT only
                if not doc_intel:
                    st.error("❌ Azure Document Intelligence is required for PDF processing. Please configure it in your .env file.")
                    st.info("Add these to your .env file:\n- AZURE_DI_ENDPOINT=<your-endpoint>\n- AZURE_DI_API_KEY=<your-key>")
                    continue
                
                # Use Azure Document Intelligence
                st.info("🔍 Using Azure Document Intelligence for PDF extraction...")
                
                try:
                    # Try specialized bank statement model first
                    result = doc_intel.analyze_bank_statement(file_bytes)
                    
                    # If low confidence or failed, use layout model
                    if not result or result.get('confidence', 0) < 0.5:
                        st.info("Switching to Layout model for better extraction...")
                        result = doc_intel.analyze_layout(file_bytes)
                    
                    if result:
                        statement_id = f"stmt_{file.name}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
                        
                        # Extract rows based on model type
                        if result.get('model_used') == 'prebuilt-layout':
                            # For layout model, we need to extract rows from the layout
                            filtered_pages = doc_intel.page_filter(result)
                            rows = doc_intel.extract_rows_from_layout(result, filtered_pages)
                        else:
                            # For bank statement model, use normalizer's converter
                            rows = normalizer.to_rows(result, statement_id)
                        
                        if rows:
                            # Ensure ChatGPT is configured
                            if not normalizer.is_ai_enabled:
                                st.error("❌ ChatGPT is required for transaction normalization. Please configure OpenAI in your .env file.")
                                st.info("Add to your .env file:\n- OPENAI_API_KEY=<your-key>")
                                continue
                            
                            st.info("🤖 Using ChatGPT for intelligent normalization...")
                            transactions = normalizer.agentic_normalize(
                                rows,
                                settings.get('statement_type', 'Debit'),
                                settings.get('amount_column_type', 'single'),
                                statement_id
                            )
                        else:
                            st.warning(f"No transactions found in {file.name}")
                            transactions = []
                    else:
                        st.error(f"Azure DI couldn't process {file.name}")
                        transactions = []
                        
                except Exception as e:
                    st.error(f"Error processing PDF: {str(e)}")
                    logger.error(f"Azure DI error for {file.name}: {e}", exc_info=True)
                    transactions = []
            
            # Convert transactions to dict and add to list (sanitize dates/Decimals)
            if transactions:
                from normalizer import sanitize_txn
                trans_dicts = []
                for t in transactions:
                    if hasattr(t, 'model_dump'):
                        trans_dicts.append(sanitize_txn(t))
                    elif hasattr(t, 'dict'):
                        trans_dicts.append(sanitize_txn(t))
                    else:
                        trans_dicts.append(sanitize_txn(t))
                all_transactions.extend(trans_dicts)
                logger.info(f"Extracted {len(trans_dicts)} transactions from {file.name}")
            else:
                logger.warning(f"No transactions extracted from {file.name}")
            
        except Exception as e:
            st.error(f"Error processing {file.name}: {str(e)}")
            logger.error(f"Processing error for {file.name}: {e}", exc_info=True)
            # Continue processing other files
            continue
    
    progress.progress(0.9, text="Categorizing transactions...")
    
    # Save to database
    if all_transactions:
        df = pd.DataFrame(all_transactions)
        
        # Ensure required columns exist
        if 'statement_id' not in df.columns:
            df['statement_id'] = f"stmt_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        # Apply smart categorization
        if not df.empty:
            # Load historical transactions for pattern matching
            historical_df = db.read_transactions()
            historical_list = historical_df.to_dict('records') if not historical_df.empty else []
            
            # Categorize transactions
            df = categorize_transactions_df(df, categorizer=categorizer, use_historical=True)
            
            # Ensure category column exists with default
            if 'category' not in df.columns:
                df['category'] = 'Uncategorized'
            df['category'] = df['category'].fillna('Uncategorized')
        
        progress.progress(1.0, text="Saving to database...")
        
        # Save to database
        inserted = db.upsert_transactions(df, source_file=",".join([f.name for f in uploaded_files]))
        
        # Load all transactions
        st.session_state.transactions = db.read_transactions()
        
        # Get statement groups  
        st.session_state.statement_groups = db.get_statement_summary().to_dict('records')
        
        st.success(f"Processed {len(all_transactions)} transactions, {inserted} new")
    else:
        st.warning("No transactions extracted from files")
    
    progress.empty()

# Sidebar
with st.sidebar:
    st.title("📊 Personal Finance Studio")
    
    st.markdown("---")
    
    # File upload section
    st.header("📁 Upload Statements")
    
    # Check if services are ready for PDF processing
    can_process_pdf = doc_intel and normalizer.is_ai_enabled
    
    if can_process_pdf:
        file_types = ['csv', 'xlsx', 'pdf']
        upload_help = "Upload CSV, Excel, or PDF bank statements"
    else:
        file_types = ['csv', 'xlsx']
        upload_help = "⚠️ PDF processing disabled - Configure Azure DI and ChatGPT first. Only CSV/XLSX accepted."
    
    uploaded_files = st.file_uploader(
        "Select bank statements",
        type=file_types,
        accept_multiple_files=True,
        help=upload_help
    )
    
    if uploaded_files:
        st.markdown("### File Settings")
        
        file_settings = {}
        for file in uploaded_files:
            with st.expander(f"⚙️ {file.name}"):
                col1, col2 = st.columns(2)
                
                with col1:
                    statement_type = st.selectbox(
                        "Statement Type",
                        ["Debit", "Credit"],
                        key=f"type_{file.name}",
                        help="Debit: Checking/Savings | Credit: Credit Card"
                    )
                
                with col2:
                    amount_type = st.selectbox(
                        "Amount Format",
                        ["Single Amount", "Debit/Credit Split"],
                        key=f"amount_{file.name}",
                        help="How amounts appear in the statement"
                    )
                
                file_settings[file.name] = {
                    'statement_type': statement_type,
                    'amount_column_type': 'split' if amount_type == "Debit/Credit Split" else 'single'
                }
        
        # Process button
        if st.button("🚀 Process Files", type="primary", use_container_width=True):
            process_files(uploaded_files, file_settings)
    
    st.markdown("---")
    
    # Data confirmation
    if not st.session_state.transactions.empty:
        st.header("✅ Data Validation")
        
        # Show statement groups
        if st.session_state.statement_groups:
            st.info(f"Detected {len(st.session_state.statement_groups)} statement(s)")
            for group in st.session_state.statement_groups:
                st.text(f"• {group['statement_id']}")
        
        # Confirmation checkbox
        st.session_state.data_confirmed = st.checkbox(
            "✓ Data looks correct",
            value=st.session_state.data_confirmed,
            help="Enable calculations and analysis"
        )
        
        # Clear data button
        if st.button("🗑️ Clear All Data", use_container_width=True):
            st.session_state.transactions = pd.DataFrame()
            st.session_state.statement_groups = []
            st.session_state.data_confirmed = False
            db.delete_transactions()
            st.rerun()
    
    # Cost preview
    if doc_intel:
        st.markdown("---")
        st.header("💰 Cost Preview")
        if uploaded_files:
            total_pages = sum(1 for f in uploaded_files if f.name.endswith('.pdf'))
            st.text(f"PDF files: {total_pages}")
            st.text(f"Est. DI calls: {total_pages * 2}")
            st.text(f"Est. cost: ${total_pages * 0.01:.2f}")

# Main content area
tabs = st.tabs(["📋 Transactions", "📊 Dashboard", "💰 Budgets", "📈 Forecast", "💾 Export"])

# Transactions Tab
with tabs[0]:
    st.header("Transaction Data")
    
    if st.session_state.transactions.empty:
        st.info("Upload bank statements to begin")
    else:
        # Filters
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            selected_statements = st.multiselect(
                "Statement",
                options=st.session_state.transactions['statement_id'].unique(),
                default=st.session_state.transactions['statement_id'].unique()
            )
        
        with col2:
            date_range = st.date_input(
                "Date Range",
                value=(
                    pd.to_datetime(st.session_state.transactions['date'].min()),
                    pd.to_datetime(st.session_state.transactions['date'].max())
                ),
                format="YYYY-MM-DD"
            )
        
        with col3:
            selected_categories = st.multiselect(
                "Categories",
                options=st.session_state.transactions['category'].unique(),
                default=st.session_state.transactions['category'].unique()
            )
        
        with col4:
            show_transfers = st.checkbox("Show Transfers", value=True)
            show_refunds = st.checkbox("Show Refunds", value=True)
        
        # Apply filters
        filtered_df = st.session_state.transactions.copy()
        
        if selected_statements:
            filtered_df = filtered_df[filtered_df['statement_id'].isin(selected_statements)]
        
        if len(date_range) == 2:
            filtered_df = filtered_df[
                (pd.to_datetime(filtered_df['date']) >= pd.to_datetime(date_range[0])) &
                (pd.to_datetime(filtered_df['date']) <= pd.to_datetime(date_range[1]))
            ]
        
        if selected_categories:
            filtered_df = filtered_df[filtered_df['category'].isin(selected_categories)]
        
        if not show_transfers:
            filtered_df = filtered_df[~filtered_df['is_transfer']]
        
        if not show_refunds:
            filtered_df = filtered_df[~filtered_df['is_refund']]
        
        # Category management section
        col1, col2 = st.columns([3, 1])
        with col1:
            st.subheader("Transactions")
        with col2:
            if st.button("🔄 Recategorize All", use_container_width=True):
                with st.spinner("Recategorizing transactions..."):
                    # Reload all transactions
                    all_df = db.read_transactions()
                    if not all_df.empty:
                        # Recategorize
                        recategorized = categorize_transactions_df(
                            all_df, categorizer=categorizer, use_historical=True
                        )
                        # Update database
                        db.upsert_transactions(recategorized)
                        st.session_state.transactions = db.read_transactions()
                        st.success("Transactions recategorized!")
                        st.rerun()
        
        # Display table with editable categories
        # Ensure we have id column for updates
        display_cols = ['date', 'description', 'amount', 'category', 'sign', 
                        'is_transfer', 'is_refund', 'statement_id']
        if 'id' in filtered_df.columns:
            display_cols.insert(0, 'id')
        
        display_df = filtered_df[display_cols].copy()
        
        # Editable category column
        edited_df = st.data_editor(
            display_df,
            use_container_width=True,
            height=600,
            column_config={
                "date": st.column_config.DateColumn("Date", disabled=True),
                "description": st.column_config.TextColumn("Description", disabled=True),
                "amount": st.column_config.NumberColumn("Amount", format="$%.2f", disabled=True),
                "category": st.column_config.SelectboxColumn(
                    "Category",
                    options=sorted(list(CATEGORY_RULES.keys()) + ['Income', 'Uncategorized']),
                    required=True
                ),
                "sign": st.column_config.NumberColumn("Sign", disabled=True),
                "is_transfer": st.column_config.CheckboxColumn("Transfer", disabled=True),
                "is_refund": st.column_config.CheckboxColumn("Refund", disabled=True),
                "statement_id": st.column_config.TextColumn("Statement ID", disabled=True)
            },
            key="transaction_editor",
            hide_index=True
        )
        
        # Save category changes
        if 'id' in display_df.columns and not edited_df.equals(display_df):
            # Find changed categories
            merged = display_df[['id', 'category']].merge(
                edited_df[['id', 'category']], on='id', suffixes=('_old', '_new')
            )
            changes = merged[merged['category_old'] != merged['category_new']]
            
            if not changes.empty and st.button("💾 Save Category Changes"):
                for _, row in changes.iterrows():
                    trans_id = int(row['id'])
                    new_category = row['category_new']
                    # Get original transaction
                    original = filtered_df[filtered_df['id'] == trans_id].iloc[0]
                    # Update in database
                    db.update_transaction(trans_id, {'category': new_category})
                    # Learn from correction
                    categorizer.learn_from_correction(
                        original['description'],
                        original['amount'],
                        new_category
                    )
                st.success(f"Updated {len(changes)} categories!")
                st.session_state.transactions = db.read_transactions()
                st.rerun()
        
        # Summary stats
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total Transactions", len(filtered_df))
        with col2:
            income = filtered_df[filtered_df['sign'] == 1]['amount'].sum()
            st.metric("Total Income", f"${income:,.2f}")
        with col3:
            expenses = abs(filtered_df[filtered_df['sign'] == -1]['amount'].sum())
            st.metric("Total Expenses", f"${expenses:,.2f}")

# Dashboard Tab
with tabs[1]:
    if st.session_state.data_confirmed and not st.session_state.transactions.empty:
        st.header("Financial Dashboard")
        
        df = st.session_state.transactions.copy()
        
        # Exclude transfers and refunds from metrics
        metrics_df = df[(~df['is_transfer']) & (~df['is_refund'])]
        
        # KPI Cards
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            income = metrics_df[metrics_df['sign'] == 1]['amount'].sum()
            st.metric("💵 Income", f"${income:,.2f}")
        
        with col2:
            expenses = abs(metrics_df[metrics_df['sign'] == -1]['amount'].sum())
            st.metric("💳 Expenses", f"${expenses:,.2f}")
        
        with col3:
            net = income - expenses
            st.metric("💰 Net", f"${net:,.2f}", delta=f"{net/income*100:.1f}%" if income > 0 else "0%")
        
        with col4:
            savings_rate = (net / income * 100) if income > 0 else 0
            st.metric("📊 Savings Rate", f"{savings_rate:.1f}%")
        
        st.markdown("---")
        
        # Charts
        col1, col2 = st.columns(2)
        
        with col1:
            # Category breakdown
            st.subheader("Spending by Category")
            
            category_df = metrics_df[metrics_df['sign'] == -1].groupby('category')['amount'].sum().abs().reset_index()
            category_df = category_df.sort_values('amount', ascending=False).head(10)
            
            if not category_df.empty:
                chart = alt.Chart(category_df).mark_arc().encode(
                    theta=alt.Theta('amount:Q', title='Amount'),
                    color=alt.Color('category:N', title='Category'),
                    tooltip=['category', alt.Tooltip('amount:Q', format='$,.2f')]
                ).properties(width=400, height=400)
                
                st.altair_chart(chart, use_container_width=True)
            else:
                st.info("No expense data to display")
        
        with col2:
            # Monthly trend
            st.subheader("Monthly Trend")
            
            df['month'] = pd.to_datetime(df['date']).dt.to_period('M').astype(str)
            monthly_df = df.groupby(['month', 'sign'])['amount'].sum().reset_index()
            monthly_df['type'] = monthly_df['sign'].map({1: 'Income', -1: 'Expenses'})
            monthly_df['amount'] = monthly_df['amount'].abs()
            
            if not monthly_df.empty:
                chart = alt.Chart(monthly_df).mark_line(point=True).encode(
                    x=alt.X('month:T', title='Month'),
                    y=alt.Y('amount:Q', title='Amount ($)'),
                    color=alt.Color('type:N', title='Type'),
                    tooltip=['month', 'type', alt.Tooltip('amount:Q', format='$,.2f')]
                ).properties(width=400, height=400)
                
                st.altair_chart(chart, use_container_width=True)
            else:
                st.info("No monthly data to display")
        
        # Transaction table
        st.markdown("---")
        st.subheader("Recent Transactions")
        
        recent_df = df.sort_values('date', ascending=False).head(20)
        st.dataframe(
            recent_df[['date', 'description', 'amount', 'category', 'sign']],
            use_container_width=True
        )
        
    else:
        st.info("Please confirm data in the sidebar to view dashboard")

# Budgets Tab
with tabs[2]:
    if st.session_state.data_confirmed:
        st.header("Budget Management")
        
        current_month = datetime.now().strftime('%Y-%m')
        selected_month = st.selectbox(
            "Select Month",
            options=[current_month],
            format_func=lambda x: datetime.strptime(x, '%Y-%m').strftime('%B %Y')
        )
        
        # Load or create budget
        budget_df = db.read_budget(selected_month)
        
        if budget_df.empty:
            # Create default budget from categories
            categories = st.session_state.transactions['category'].unique()
            budget_df = pd.DataFrame({
                'category': categories,
                'amount': [500.0] * len(categories)
            })
        
        # Edit budget
        st.subheader("Set Budget Amounts")
        edited_budget = st.data_editor(
            budget_df,
            num_rows="dynamic",
            use_container_width=True,
            column_config={
                "amount": st.column_config.NumberColumn(
                    "Budget Amount",
                    format="$%.2f",
                    min_value=0
                )
            }
        )
        
        # Save budget
        if st.button("💾 Save Budget"):
            db.upsert_budget(selected_month, edited_budget)
            st.success("Budget saved!")
        
        # Show variance
        if not st.session_state.transactions.empty:
            st.markdown("---")
            st.subheader("Budget vs Actual")
            
            variance = forecast.calculate_budget_variance(
                st.session_state.transactions,
                edited_budget,
                selected_month
            )
            
            # Display variance table
            variance_df = pd.DataFrame(variance['details'])
            
            st.dataframe(
                variance_df,
                use_container_width=True,
                column_config={
                    "budget": st.column_config.NumberColumn("Budget", format="$%.2f"),
                    "actual": st.column_config.NumberColumn("Actual", format="$%.2f"),
                    "variance": st.column_config.NumberColumn("Variance", format="$%.2f"),
                    "variance_pct": st.column_config.NumberColumn("Variance %", format="%.1f%%"),
                    "status": st.column_config.TextColumn("Status")
                }
            )
            
            # Summary metrics
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Total Budget", f"${variance['summary']['total_budget']:,.2f}")
            with col2:
                st.metric("Total Spent", f"${variance['summary']['total_actual']:,.2f}")
            with col3:
                st.metric("Left to Spend", f"${variance['summary']['left_to_spend']:,.2f}")
    else:
        st.info("Please confirm data to manage budgets")

# Forecast Tab
with tabs[3]:
    if st.session_state.data_confirmed and not st.session_state.transactions.empty:
        st.header("Financial Forecast")
        
        # Forecast settings
        col1, col2 = st.columns([3, 1])
        with col2:
            periods = st.slider("Forecast Months", 1, 12, 6)
            exclude_transfers = st.checkbox("Exclude Transfers", value=True)
            exclude_refunds = st.checkbox("Exclude Refunds", value=True)
        
        # Generate forecast
        forecast_data = forecast.generate_forecast(
            st.session_state.transactions,
            periods=periods,
            exclude_transfers=exclude_transfers,
            exclude_refunds=exclude_refunds
        )
        
        with col1:
            # Prepare data for visualization
            historical_dates = list(forecast_data['historical']['income'].keys())
            historical_income = list(forecast_data['historical']['income'].values())
            historical_expenses = list(forecast_data['historical']['expenses'].values())
            
            forecast_dates = list(forecast_data['forecast']['income'].keys())
            forecast_income = list(forecast_data['forecast']['income'].values())
            forecast_expenses = list(forecast_data['forecast']['expenses'].values())
            
            # Combine for chart
            chart_data = pd.DataFrame({
                'date': historical_dates + forecast_dates,
                'income': historical_income + forecast_income,
                'expenses': historical_expenses + forecast_expenses,
                'type': ['Historical'] * len(historical_dates) + ['Forecast'] * len(forecast_dates)
            })
            
            # Melt for Altair
            chart_data = pd.melt(
                chart_data,
                id_vars=['date', 'type'],
                value_vars=['income', 'expenses'],
                var_name='metric',
                value_name='amount'
            )
            
            # Create chart
            chart = alt.Chart(chart_data).mark_line(point=True).encode(
                x=alt.X('date:T', title='Date'),
                y=alt.Y('amount:Q', title='Amount ($)'),
                color=alt.Color('metric:N', title='Metric'),
                strokeDash=alt.StrokeDash('type:N', title='Type'),
                tooltip=['date:T', 'metric', 'amount:Q', 'type']
            ).properties(width=600, height=400, title="Income & Expense Forecast")
            
            st.altair_chart(chart, use_container_width=True)
        
        # Forecast summary
        st.markdown("---")
        st.subheader("Forecast Summary")
        
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric(
                "Avg Monthly Income",
                f"${forecast_data['summary']['avg_monthly_income']:,.2f}"
            )
        with col2:
            st.metric(
                "Avg Monthly Expenses",
                f"${forecast_data['summary']['avg_monthly_expenses']:,.2f}"
            )
        with col3:
            st.metric(
                f"Projected Savings ({periods} months)",
                f"${forecast_data['summary']['forecast_net_savings']:,.2f}"
            )
    else:
        st.info("Please confirm data to view forecast")

# Export Tab
with tabs[4]:
    st.header("Export Data")
    
    if not st.session_state.transactions.empty:
        # Export options
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("Export Transactions")
            
            # CSV download
            csv = st.session_state.transactions.to_csv(index=False)
            st.download_button(
                label="📥 Download CSV",
                data=csv,
                file_name=f"transactions_{datetime.now().strftime('%Y%m%d')}.csv",
                mime="text/csv",
                use_container_width=True
            )
            
            # Excel download
            import io
            buffer = io.BytesIO()
            with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
                st.session_state.transactions.to_excel(writer, index=False, sheet_name='Transactions')
            
            st.download_button(
                label="📥 Download Excel",
                data=buffer.getvalue(),
                file_name=f"transactions_{datetime.now().strftime('%Y%m%d')}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True
            )
        
        with col2:
            st.subheader("Export Summary")
            
            # Generate summary
            summary = db.get_category_summary()
            
            if not summary.empty:
                csv_summary = summary.to_csv(index=False)
                st.download_button(
                    label="📥 Download Category Summary",
                    data=csv_summary,
                    file_name=f"category_summary_{datetime.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                    use_container_width=True
                )
            
            # Statement summary
            stmt_summary = db.get_statement_summary()
            if not stmt_summary.empty:
                csv_stmt = stmt_summary.to_csv(index=False)
                st.download_button(
                    label="📥 Download Statement Summary",
                    data=csv_stmt,
                    file_name=f"statement_summary_{datetime.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                    use_container_width=True
                )
    else:
        st.info("No data to export")


# Function moved to before sidebar


if __name__ == "__main__":
    # Check for required environment variables
    required_vars = []
    
    if os.getenv("AZURE_DI_ENDPOINT"):
        required_vars.append("AZURE_DI_ENDPOINT")
    if os.getenv("AZURE_DI_API_KEY"):
        required_vars.append("AZURE_DI_API_KEY")
    
    missing = [v for v in required_vars if not os.getenv(v)]
    
    if missing:
        st.warning(f"Missing environment variables: {', '.join(missing)}. Some features may be limited.")
    