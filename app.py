
"""
Main Streamlit application for Personal Finance Studio.
"""

import streamlit as st
import pandas as pd
import altair as alt

# Import project modules
import etl
import db
import forecast
import utils

# --- App Configuration ---
st.set_page_config(
    page_title="Personal Finance Studio",
    page_icon="💰",
    layout="wide",
)

# --- Initialize Session State ---
if "language" not in st.session_state:
    st.session_state.language = "en"
if "transactions" not in st.session_state:
    st.session_state.transactions = pd.DataFrame()

# --- Localization ---
T = utils.get_localizer(st.session_state.language)

# --- Styling ---
utils.load_css()

# --- Database Initialization ---
db.initialize_db()


# --- Main App UI ---
st.title(T("title"))

# --- Sidebar ---
with st.sidebar:
    st.header(T("sidebar_title"))

    # Language Selector
    st.selectbox(
        T("language"),
        options=["en", "ar"],
        key="language",
    )

    # File Uploader
    uploaded_files = st.file_uploader(
        label=T("upload_label"),
        help=T("upload_help"),
        type=["csv", "xlsx", "pdf"],
        accept_multiple_files=True,
    )

    if uploaded_files:
        with st.spinner(T("processing")):
            raw_data = etl.ingest_files(uploaded_files)

            if not raw_data.empty:
                with st.expander("View Raw Extracted Data"):
                    st.dataframe(raw_data)

                normalized_data = etl.normalize_transactions(raw_data)
                categorized_data = etl.categorize_transactions(normalized_data)
                final_data = etl.detect_transfers_and_refunds(categorized_data)
                db.upsert_transactions(final_data)
                st.session_state.transactions = db.query_transactions()
                if not st.session_state.transactions.empty:
                    st.success("Files processed successfully!")
                else:
                    st.warning("Data was processed, but no new transactions were found in the database.")
            else:
                st.warning("Could not extract any transaction data from the uploaded file(s). Please check the file format or try a different file.")

    st.header(T("budget_settings"))
    # Placeholder for budget settings
    st.number_input("Monthly Savings Goal", value=500)

    st.header(T("filters"))
    # Placeholder for filters
    st.multiselect("Filter by Account", options=["default"])


# --- Main Dashboard ---
if not st.session_state.transactions.empty:
    df = st.session_state.transactions

    # KPI Cards
    col1, col2, col3 = st.columns(3)
    with col1:
        income = df[df["amount"] > 0]["amount"].sum()
        st.metric(label=T("income"), value=f"${income:,.2f}")
    with col2:
        expenses = df[df["amount"] < 0]["amount"].sum()
        st.metric(label=T("expenses"), value=f"${expenses:,.2f}")
    with col3:
        left_to_spend = income + expenses
        st.metric(label=T("left_to_spend"), value=f"${left_to_spend:,.2f}")

    st.divider()

    # Charts
    col1, col2 = st.columns(2)
    with col1:
        st.subheader(T("allocation_summary"))
        # Donut Chart for Left to Spend (placeholder)
        chart_data = pd.DataFrame({
            'category': [T('expenses'), T('left_to_spend')],
            'amount': [abs(expenses), left_to_spend]
        })
        donut_chart = alt.Chart(chart_data).mark_arc(innerRadius=50).encode(
            theta=alt.Theta(field="amount", type="quantitative"),
            color=alt.Color(field="category", type="nominal")
        ).properties(width=300, height=300)
        st.altair_chart(donut_chart, use_container_width=True)


    with col2:
        st.subheader(T("cash_flow_summary"))
        # Pie Chart for Allocation (placeholder)
        allocation_data = df[df['amount'] < 0].groupby('category')['amount'].sum().abs().reset_index()
        pie_chart = alt.Chart(allocation_data).mark_arc().encode(
            theta='amount',
            color='category'
        ).properties(width=300, height=300)
        st.altair_chart(pie_chart, use_container_width=True)

    st.divider()

    # Forecast Chart
    st.subheader(T("forecast"))
    forecast_df = forecast.generate_forecast(df)
    if not forecast_df.empty:
        forecast_df_melted = forecast_df.melt('date', var_name='type', value_name='amount')
        line_chart = alt.Chart(forecast_df_melted).mark_line().encode(
            x='date:T',
            y='amount:Q',
            color='type:N'
        ).properties(
            title='Monthly Income vs. Expense Forecast'
        )
        st.altair_chart(line_chart, use_container_width=True)

    st.divider()
    
    # Editable Transaction Grid
    st.subheader(T("transactions"))
    edited_df = st.data_editor(df, num_rows="dynamic")

    # --- Footer and Export ---
    st.divider()
    col1, col2 = st.columns(2)
    with col1:
        csv_data = etl.export_to_csv(edited_df)
        st.download_button(
            label=T("export_csv"),
            data=csv_data,
            file_name="transactions.csv",
            mime="text/csv",
        )
    with col2:
        xlsx_data = etl.export_to_xlsx(edited_df)
        st.download_button(
            label=T("export_xlsx"),
            data=xlsx_data,
            file_name="transactions.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

else:
    st.info("Upload your bank statements to get started.")
