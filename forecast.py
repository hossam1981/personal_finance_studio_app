
"""
Forecasting functions for the Personal Finance Studio app.
"""

import pandas as pd
from statsmodels.tsa.api import ExponentialSmoothing, SimpleExpSmoothing, Holt
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def generate_forecast(df: pd.DataFrame, months_to_forecast=6):
    """
    Generates a forecast for income and expenses using Holt-Winters.
    """
    if df.empty or 'date' not in df.columns:
        logger.warning("DataFrame is empty or missing 'date' column for forecasting.")
        return pd.DataFrame()

    # Ensure 'date' is a datetime object
    df['date'] = pd.to_datetime(df['date'])
    
    # Resample data to monthly frequency
    monthly_data = df.set_index('date').resample('M').sum(numeric_only=True)
    
    # Separate income and expenses
    income = monthly_data[monthly_data['amount'] > 0]['amount']
    expenses = monthly_data[monthly_data['amount'] < 0]['amount'].abs()

    # Placeholder for forecast if data is insufficient
    if len(income) < 2 or len(expenses) < 2:
        logger.warning("Insufficient data for a meaningful forecast.")
        # Create a placeholder forecast with the last known values
        last_income = income.iloc[-1] if not income.empty else 0
        last_expense = expenses.iloc[-1] if not expenses.empty else 0
        
        forecast_dates = pd.date_range(start=df['date'].max(), periods=months_to_forecast + 1, freq='M')[1:]
        
        forecast_df = pd.DataFrame({
            'date': forecast_dates,
            'income_forecast': [last_income] * months_to_forecast,
            'expense_forecast': [last_expense] * months_to_forecast
        })
        return forecast_df

    # Fit Holt-Winters model for income
    fit_income = Holt(income, initialization_method="estimated").fit()
    income_forecast = fit_income.forecast(months_to_forecast)

    # Fit Holt-Winters model for expenses
    fit_expenses = Holt(expenses, initialization_method="estimated").fit()
    expense_forecast = fit_expenses.forecast(months_to_forecast)

    # Create forecast DataFrame
    forecast_df = pd.DataFrame(
        {
            "date": income_forecast.index,
            "income_forecast": income_forecast.values,
            "expense_forecast": expense_forecast.values,
        }
    )

    return forecast_df
