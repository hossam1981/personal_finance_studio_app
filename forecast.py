"""
Financial forecasting using Holt-Winters and moving average methods.
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Any, Optional
from statsmodels.tsa.holtwinters import ExponentialSmoothing
import logging

logger = logging.getLogger(__name__)

def holt_winters(series: pd.Series, periods: int = 6, 
                 seasonal_periods: int = 12) -> pd.Series:
    """
    Apply Holt-Winters exponential smoothing for forecasting.
    Falls back to moving average if data insufficient.
    
    Args:
        series: Time series data (should have datetime index)
        periods: Number of periods to forecast
        seasonal_periods: Number of periods in a season
    
    Returns:
        Forecasted values as pandas Series
    """
    
    # Need at least 2 complete seasons for Holt-Winters
    min_required = seasonal_periods * 2
    
    if len(series) < min_required:
        logger.info(f"Insufficient data for Holt-Winters ({len(series)} < {min_required}). Using moving average.")
        return moving_average_forecast(series, periods)
    
    try:
        # Fit Holt-Winters model
        model = ExponentialSmoothing(
            series,
            seasonal_periods=seasonal_periods,
            trend='add',
            seasonal='add',
            initialization_method='estimated'
        )
        
        fitted_model = model.fit(optimized=True)
        
        # Generate forecast
        forecast = fitted_model.forecast(periods)
        
        logger.info(f"Holt-Winters forecast generated for {periods} periods")
        return forecast
        
    except Exception as e:
        logger.warning(f"Holt-Winters failed: {e}. Using moving average fallback.")
        return moving_average_forecast(series, periods)


def moving_average_forecast(series: pd.Series, periods: int = 6,
                           window: int = 3) -> pd.Series:
    """
    Simple moving average forecast as fallback.
    
    Args:
        series: Time series data
        periods: Number of periods to forecast
        window: Window size for moving average
    
    Returns:
        Forecasted values as pandas Series
    """
    
    if len(series) < window:
        # If not enough data, use mean of available data
        avg_value = series.mean()
        logger.info(f"Using mean value {avg_value:.2f} for forecast")
    else:
        # Calculate moving average of last 'window' periods
        avg_value = series.iloc[-window:].mean()
        logger.info(f"Using {window}-period moving average {avg_value:.2f} for forecast")
    
    # Generate forecast index
    last_date = series.index[-1] if hasattr(series.index, 'freq') else pd.Timestamp.now()
    
    # Try to infer frequency
    if len(series) > 1:
        freq = pd.infer_freq(series.index)
        if not freq:
            freq = 'MS'  # Monthly start as default
    else:
        freq = 'MS'
    
    forecast_index = pd.date_range(
        start=last_date + pd.DateOffset(months=1),
        periods=periods,
        freq=freq
    )
    
    # Create forecast series
    forecast = pd.Series([avg_value] * periods, index=forecast_index)
    
    return forecast


def prepare_monthly_series(df: pd.DataFrame, 
                          amount_column: str = 'amount',
                          sign_column: str = 'sign') -> Dict[str, pd.Series]:
    """
    Prepare monthly aggregated series for income and expenses.
    
    Args:
        df: Transaction DataFrame with date, amount, and sign columns
        amount_column: Name of amount column
        sign_column: Name of sign column (1 for income, -1 for expense)
    
    Returns:
        Dictionary with 'income' and 'expenses' monthly series
    """
    
    # Ensure date column is datetime
    if 'date' not in df.columns:
        raise ValueError("DataFrame must have 'date' column")
    
    df = df.copy()
    df['date'] = pd.to_datetime(df['date'])
    df.set_index('date', inplace=True)
    
    # Separate income and expenses
    income_df = df[df[sign_column] == 1].copy()
    expense_df = df[df[sign_column] == -1].copy()
    
    # Aggregate by month
    income_monthly = income_df.groupby(pd.Grouper(freq='MS'))[amount_column].sum()
    expense_monthly = expense_df.groupby(pd.Grouper(freq='MS'))[amount_column].sum().abs()
    
    # Fill missing months with 0
    if not income_monthly.empty and not expense_monthly.empty:
        all_months = pd.date_range(
            start=min(income_monthly.index.min(), expense_monthly.index.min()),
            end=max(income_monthly.index.max(), expense_monthly.index.max()),
            freq='MS'
        )
        income_monthly = income_monthly.reindex(all_months, fill_value=0)
        expense_monthly = expense_monthly.reindex(all_months, fill_value=0)
    
    return {
        'income': income_monthly,
        'expenses': expense_monthly
    }


def generate_forecast(df: pd.DataFrame, 
                     periods: int = 6,
                     exclude_transfers: bool = True,
                     exclude_refunds: bool = True) -> Dict[str, Any]:
    """
    Generate comprehensive forecast for transactions.
    
    Args:
        df: Transaction DataFrame
        periods: Number of months to forecast
        exclude_transfers: Whether to exclude transfers from forecast
        exclude_refunds: Whether to exclude refunds from forecast
    
    Returns:
        Dictionary with forecast results
    """
    
    # Filter transactions
    forecast_df = df.copy()
    
    if exclude_transfers and 'is_transfer' in df.columns:
        forecast_df = forecast_df[~forecast_df['is_transfer']]
    
    if exclude_refunds and 'is_refund' in df.columns:
        forecast_df = forecast_df[~forecast_df['is_refund']]
    
    # Prepare monthly series
    monthly_data = prepare_monthly_series(forecast_df)
    
    # Generate forecasts
    income_forecast = holt_winters(monthly_data['income'], periods)
    expense_forecast = holt_winters(monthly_data['expenses'], periods)
    
    # Calculate net forecast
    net_forecast = income_forecast - expense_forecast
    
    # Prepare result
    result = {
        'historical': {
            'income': monthly_data['income'].to_dict(),
            'expenses': monthly_data['expenses'].to_dict(),
            'net': (monthly_data['income'] - monthly_data['expenses']).to_dict()
        },
        'forecast': {
            'income': income_forecast.to_dict(),
            'expenses': expense_forecast.to_dict(),
            'net': net_forecast.to_dict()
        },
        'summary': {
            'avg_monthly_income': monthly_data['income'].mean(),
            'avg_monthly_expenses': monthly_data['expenses'].mean(),
            'forecast_total_income': income_forecast.sum(),
            'forecast_total_expenses': expense_forecast.sum(),
            'forecast_net_savings': income_forecast.sum() - expense_forecast.sum()
        }
    }
    
    return result


def calculate_budget_variance(actual_df: pd.DataFrame,
                             budget_df: pd.DataFrame,
                             current_month: str = None) -> Dict[str, Any]:
    """
    Calculate variance between actual spending and budget.
    
    Args:
        actual_df: DataFrame with actual transactions
        budget_df: DataFrame with budget by category
        current_month: Month to analyze (YYYY-MM format)
    
    Returns:
        Dictionary with variance analysis
    """
    
    if current_month is None:
        current_month = pd.Timestamp.now().strftime('%Y-%m')
    
    # Filter actual transactions for the month
    actual_df = actual_df.copy()
    actual_df['date'] = pd.to_datetime(actual_df['date'])
    actual_df['month'] = actual_df['date'].dt.strftime('%Y-%m')
    month_actual = actual_df[actual_df['month'] == current_month]
    
    # Aggregate by category
    actual_by_category = month_actual.groupby('category')['amount'].sum().abs()
    
    # Compare with budget
    variance_data = []
    for category in budget_df['category'].unique():
        budget_amount = budget_df[budget_df['category'] == category]['amount'].iloc[0]
        actual_amount = actual_by_category.get(category, 0)
        variance = budget_amount - actual_amount
        variance_pct = (variance / budget_amount * 100) if budget_amount > 0 else 0
        
        variance_data.append({
            'category': category,
            'budget': budget_amount,
            'actual': actual_amount,
            'variance': variance,
            'variance_pct': variance_pct,
            'status': 'Under' if variance >= 0 else 'Over'
        })
    
    # Calculate totals
    total_budget = budget_df['amount'].sum()
    total_actual = actual_by_category.sum()
    total_variance = total_budget - total_actual
    
    return {
        'details': variance_data,
        'summary': {
            'total_budget': total_budget,
            'total_actual': total_actual,
            'total_variance': total_variance,
            'variance_pct': (total_variance / total_budget * 100) if total_budget > 0 else 0,
            'left_to_spend': max(0, total_variance)
        }
    }