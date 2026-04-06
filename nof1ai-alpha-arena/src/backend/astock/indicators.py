"""A-Stock Technical Indicators Module.

This module provides technical indicator calculations for A-share market analysis.
It uses pandas-ta for standard indicators and implements A-stock specific indicators.

Standard Indicators (pandas-ta):
- Trend: EMA, SMA, MA
- Momentum: MACD, RSI, KDJ
- Volatility: BOLL, ATR
- Volume: OBV

A-Stock Specific Indicators:
- Volume Ratio (量比): Current volume / average volume
- Turnover Rate (换手率): Volume / total shares
- Limit-up streak counter (连板天数)
- Golden Cross / Death Cross detection
- RSI Divergence detection
- Volume-Price Divergence detection

Author: Agent-Indicators
"""

import pandas as pd
import numpy as np
import pandas_ta as ta
from typing import Optional, Dict, Any, List
import warnings


def validate_dataframe(df: pd.DataFrame, required_columns: List[str] = None) -> pd.DataFrame:
    """Validate and prepare DataFrame for indicator calculations.

    Args:
        df: Input DataFrame with OHLCV data
        required_columns: List of required column names

    Returns:
        Validated DataFrame copy

    Raises:
        ValueError: If DataFrame is empty or missing required columns
    """
    if df is None or len(df) == 0:
        raise ValueError("DataFrame is empty. Cannot calculate indicators.")

    if required_columns is None:
        required_columns = ['close']

    missing_cols = [col for col in required_columns if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")

    # Return a copy to avoid modifying original data
    return df.copy()


def calculate_ema(df: pd.DataFrame, period: int = 20, column: str = 'close') -> pd.DataFrame:
    """Calculate Exponential Moving Average (EMA).

    EMA gives more weight to recent prices, making it more responsive
    to new information compared to SMA.

    Args:
        df: DataFrame with OHLCV data (must have 'close' column)
        period: EMA period (default: 20)
        column: Column to calculate EMA on (default: 'close')

    Returns:
        DataFrame with added 'EMA{period}' column
    """
    df = validate_dataframe(df, ['close'])

    # Suppress pandas-ta warnings for edge cases
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        # pandas-ta ema returns a Series
        ema_series = ta.ema(df[column], length=period)

        # Handle edge case: if data is shorter than period, fill with NaN
        if len(df) < period:
            ema_series = pd.Series([np.nan] * len(df), index=df.index)

        df[f'EMA{period}'] = ema_series

    return df


def calculate_sma(df: pd.DataFrame, period: int = 20, column: str = 'close') -> pd.DataFrame:
    """Calculate Simple Moving Average (SMA).

    SMA is the unweighted mean of the previous n data points.

    Args:
        df: DataFrame with OHLCV data (must have 'close' column)
        period: SMA period (default: 20)
        column: Column to calculate SMA on (default: 'close')

    Returns:
        DataFrame with added 'SMA{period}' column
    """
    df = validate_dataframe(df, ['close'])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        sma_series = ta.sma(df[column], length=period)

        # Handle edge case
        if len(df) < period:
            sma_series = pd.Series([np.nan] * len(df), index=df.index)

        df[f'SMA{period}'] = sma_series

    return df


def calculate_ma(df: pd.DataFrame, period: int = 5, column: str = 'close') -> pd.DataFrame:
    """Calculate Moving Average (MA) - alias for SMA.

    Args:
        df: DataFrame with OHLCV data (must have 'close' column)
        period: MA period (default: 5)
        column: Column to calculate MA on (default: 'close')

    Returns:
        DataFrame with added 'MA{period}' column
    """
    df = validate_dataframe(df, ['close'])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        ma_series = ta.sma(df[column], length=period)

        if len(df) < period:
            ma_series = pd.Series([np.nan] * len(df), index=df.index)

        df[f'MA{period}'] = ma_series

    return df


def calculate_macd(df: pd.DataFrame,
                   fast_period: int = 12,
                   slow_period: int = 26,
                   signal_period: int = 9,
                   column: str = 'close') -> pd.DataFrame:
    """Calculate MACD (Moving Average Convergence Divergence).

    MACD consists of:
    - DIF (MACD Line): Difference between fast and slow EMA
    - DEA (Signal Line): EMA of MACD Line
    - MACD Histogram: DIF - DEA

    Args:
        df: DataFrame with OHLCV data (must have 'close' column)
        fast_period: Fast EMA period (default: 12)
        slow_period: Slow EMA period (default: 26)
        signal_period: Signal line period (default: 9)
        column: Column to calculate MACD on (default: 'close')

    Returns:
        DataFrame with added columns:
        - MACD_DIF (DIF)
        - MACD_DEA (DEA)
        - MACD_hist (MACD Histogram)
    """
    df = validate_dataframe(df, ['close'])

    # Need at least slow_period + signal_period data points for full MACD
    min_required = slow_period + signal_period

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        # pandas-ta macd returns a DataFrame with columns
        macd_result = ta.macd(df[column], fast=fast_period, slow=slow_period, signal=signal_period)

        if len(df) < min_required or macd_result is None or len(macd_result) == 0:
            # Edge case: insufficient data
            df['MACD_DIF'] = np.nan
            df['MACD_DEA'] = np.nan
            df['MACD_hist'] = np.nan
        else:
            # pandas-ta returns columns like MACD_12_26_9, MACDs_12_26_9, MACDh_12_26_9
            # Map to Chinese naming convention
            col_names = macd_result.columns
            if len(col_names) >= 3:
                df['MACD_DIF'] = macd_result.iloc[:, 0]  # MACD line (DIF)
                df['MACD_DEA'] = macd_result.iloc[:, 1]  # Signal line (DEA)
                df['MACD_hist'] = macd_result.iloc[:, 2]  # Histogram

    return df


def calculate_rsi(df: pd.DataFrame, period: int = 14, column: str = 'close') -> pd.DataFrame:
    """Calculate RSI (Relative Strength Index).

    RSI measures the magnitude of recent price changes to evaluate
    overbought or oversold conditions.
    - RSI > 70: Overbought condition
    - RSI < 30: Oversold condition

    Args:
        df: DataFrame with OHLCV data (must have 'close' column)
        period: RSI period (default: 14)
        column: Column to calculate RSI on (default: 'close')

    Returns:
        DataFrame with added 'RSI{period}' column
    """
    df = validate_dataframe(df, ['close'])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        rsi_series = ta.rsi(df[column], length=period)

        # Handle edge case: need at least period + 1 data points
        if len(df) < period + 1:
            rsi_series = pd.Series([np.nan] * len(df), index=df.index)

        df[f'RSI{period}'] = rsi_series

    return df


def calculate_kdj(df: pd.DataFrame,
                  n: int = 9,
                  m1: int = 3,
                  m2: int = 3) -> pd.DataFrame:
    """Calculate KDJ Indicator (Stochastic Indicator variant).

    KDJ is widely used in Chinese A-share market analysis.
    - K: Fast stochastic line
    - D: Slow stochastic line (smoothed K)
    - J: 3K - 2D (more volatile line)

    Args:
        df: DataFrame with OHLCV data (must have 'high', 'low', 'close' columns)
        n: Stochastic period (default: 9)
        m1: K smoothing period (default: 3)
        m2: D smoothing period (default: 3)

    Returns:
        DataFrame with added columns: K, D, J
    """
    df = validate_dataframe(df, ['high', 'low', 'close'])

    # Need at least n data points
    min_required = n

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        # pandas-ta stoch returns DataFrame with STOCH_K and STOCH_D
        try:
            stoch_result = ta.stoch(df['high'], df['low'], df['close'],
                                     k=n, d=m2, smooth_k=m1)

            if len(df) < min_required or stoch_result is None or len(stoch_result) == 0:
                df['K'] = np.nan
                df['D'] = np.nan
                df['J'] = np.nan
            else:
                # Extract K and D values
                col_names = stoch_result.columns
                # Find K and D columns
                k_col = next((c for c in col_names if 'K' in c and 'D' not in c), col_names[0])
                d_col = next((c for c in col_names if 'D' in c), col_names[1] if len(col_names) > 1 else col_names[0])

                df['K'] = stoch_result[k_col]
                df['D'] = stoch_result[d_col]
                # J = 3K - 2D
                df['J'] = 3 * df['K'] - 2 * df['D']

        except Exception:
            # Fallback: manual calculation
            df['K'] = np.nan
            df['D'] = np.nan
            df['J'] = np.nan

            if len(df) >= min_required:
                # Calculate RSV (Raw Stochastic Value)
                low_n = df['low'].rolling(n).min()
                high_n = df['high'].rolling(n).max()
                rsv = (df['close'] - low_n) / (high_n - low_n) * 100

                # K = SMA of RSV
                df['K'] = rsv.rolling(m1).mean()
                # D = SMA of K
                df['D'] = df['K'].rolling(m2).mean()
                # J = 3K - 2D
                df['J'] = 3 * df['K'] - 2 * df['D']

    return df


def calculate_boll(df: pd.DataFrame,
                   period: int = 20,
                   std_dev: float = 2.0,
                   column: str = 'close') -> pd.DataFrame:
    """Calculate Bollinger Bands (BOLL).

    Bollinger Bands consist of:
    - Upper Band: Middle Band + (StdDev * Standard Deviation)
    - Middle Band: SMA(period)
    - Lower Band: Middle Band - (StdDev * Standard Deviation)

    Args:
        df: DataFrame with OHLCV data (must have 'close' column)
        period: SMA period for middle band (default: 20)
        std_dev: Number of standard deviations (default: 2.0)
        column: Column to calculate BOLL on (default: 'close')

    Returns:
        DataFrame with added columns:
        - BOLL_UPPER
        - BOLL_MIDDLE
        - BOLL_LOWER
    """
    df = validate_dataframe(df, ['close'])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        # pandas-ta bbands returns DataFrame
        bbands_result = ta.bbands(df[column], length=period, std=std_dev)

        if len(df) < period or bbands_result is None or len(bbands_result) == 0:
            df['BOLL_UPPER'] = np.nan
            df['BOLL_MIDDLE'] = np.nan
            df['BOLL_LOWER'] = np.nan
        else:
            # pandas-ta returns columns like BBU_20_2.0, BBM_20_2.0, BBL_20_2.0
            col_names = bbands_result.columns
            upper_col = next((c for c in col_names if 'BBU' in c or 'BBL' not in c and 'BBM' not in c), None)
            middle_col = next((c for c in col_names if 'BBM' in c), None)
            lower_col = next((c for c in col_names if 'BBL' in c and 'BBU' not in c), None)

            if upper_col:
                df['BOLL_UPPER'] = bbands_result[upper_col]
            else:
                df['BOLL_UPPER'] = bbands_result.iloc[:, 0]

            if middle_col:
                df['BOLL_MIDDLE'] = bbands_result[middle_col]
            else:
                df['BOLL_MIDDLE'] = bbands_result.iloc[:, 1]

            if lower_col:
                df['BOLL_LOWER'] = bbands_result[lower_col]
            else:
                df['BOLL_LOWER'] = bbands_result.iloc[:, 2]

    return df


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Calculate ATR (Average True Range).

    ATR measures market volatility by decomposing the entire range
    of an asset price for that period.

    True Range = max(high-low, abs(high-prev_close), abs(low-prev_close))

    Args:
        df: DataFrame with OHLCV data (must have 'high', 'low', 'close' columns)
        period: ATR period (default: 14)

    Returns:
        DataFrame with added 'ATR{period}' column
    """
    df = validate_dataframe(df, ['high', 'low', 'close'])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        atr_series = ta.atr(df['high'], df['low'], df['close'], length=period)

        # Need at least period data points
        if len(df) < period:
            atr_series = pd.Series([np.nan] * len(df), index=df.index)

        df[f'ATR{period}'] = atr_series

    return df


def calculate_obv(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate OBV (On Balance Volume).

    OBV is a cumulative indicator that measures buying and selling pressure.
    - If close > prev_close: add volume to OBV
    - If close < prev_close: subtract volume from OBV
    - If close == prev_close: OBV unchanged

    Args:
        df: DataFrame with OHLCV data (must have 'close' and 'volume' columns)

    Returns:
        DataFrame with added 'OBV' column
    """
    df = validate_dataframe(df, ['close', 'volume'])

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        obv_series = ta.obv(df['close'], df['volume'])

        # OBV can be calculated with single data point (starts at 0)
        if obv_series is None or len(obv_series) == 0:
            # Manual calculation fallback
            obv = [0]
            for i in range(1, len(df)):
                if df['close'].iloc[i] > df['close'].iloc[i-1]:
                    obv.append(obv[-1] + df['volume'].iloc[i])
                elif df['close'].iloc[i] < df['close'].iloc[i-1]:
                    obv.append(obv[-1] - df['volume'].iloc[i])
                else:
                    obv.append(obv[-1])
            df['OBV'] = obv
        else:
            df['OBV'] = obv_series

    return df


# ============================================================
# A-Stock Specific Indicators
# ============================================================

def calculate_volume_ratio(df: pd.DataFrame, period: int = 20) -> pd.DataFrame:
    """Calculate Volume Ratio (量比).

    Volume Ratio = Current Volume / Average Volume (over period)

    Interpretation:
    - VR = 1: Volume equals average (normal trading)
    - VR > 1: Higher than average volume (active trading)
    - VR > 3: Significantly high volume (unusual activity)
    - VR < 1: Lower than average volume (inactive trading)

    Args:
        df: DataFrame with OHLCV data (must have 'volume' column)
        period: Period for average volume calculation (default: 20)

    Returns:
        DataFrame with added 'volume_ratio' column
    """
    df = validate_dataframe(df, ['volume'])

    # Calculate rolling average volume
    avg_volume = df['volume'].rolling(period).mean()

    # Calculate volume ratio
    df['volume_ratio'] = df['volume'] / avg_volume

    # Handle edge cases
    if len(df) < period:
        # For insufficient data, use available data mean
        if len(df) > 1:
            avg = df['volume'].iloc[:-1].mean()
            df['volume_ratio'] = df['volume'] / avg if avg > 0 else np.nan
        else:
            df['volume_ratio'] = np.nan

    return df


def calculate_turnover_rate(df: pd.DataFrame,
                           total_shares: Optional[float] = None) -> pd.DataFrame:
    """Calculate Turnover Rate (换手率).

    Turnover Rate = Volume / Total Shares Outstanding * 100%

    Interpretation:
    - Low turnover (<1%): Low investor interest
    - Medium turnover (1-3%): Normal trading activity
    - High turnover (3-10%): Active trading
    - Very high turnover (>10%): Significant interest or large transactions

    Args:
        df: DataFrame with OHLCV data
            If 'total_shares' column exists, uses it for calculation
        total_shares: Total shares outstanding (optional, overrides column)

    Returns:
        DataFrame with added 'turnover_rate' column
    """
    df = validate_dataframe(df, ['volume'])

    # Determine total shares to use
    if total_shares is not None:
        ts = total_shares
    elif 'total_shares' in df.columns:
        ts = df['total_shares'].iloc[0] if len(df) > 0 else None
    elif 'amount' in df.columns and 'close' in df.columns:
        # Estimate from amount if total shares not available
        # This is a rough approximation
        ts = None
    else:
        ts = None

    if ts is not None and ts > 0:
        df['turnover_rate'] = (df['volume'] / ts) * 100
    else:
        # Cannot calculate without total shares
        df['turnover_rate'] = np.nan

    return df


def get_limit_up_streak(df: pd.DataFrame,
                        threshold: float = 0.095,
                        lookback: int = 30) -> int:
    """Calculate consecutive limit-up days (连板天数).

    A "limit-up" in A-share market occurs when a stock rises by the maximum
    allowed percentage for that stock type:
    - Main board: 10%
    - GEM/STAR board: 20%
    - ST stocks: 5%

    Args:
        df: DataFrame with OHLCV data (must have 'pct_change' or 'close' column)
        threshold: Percentage threshold for limit-up detection (default: 0.095 = 9.5%)
        lookback: Number of recent days to check (default: 30)

    Returns:
        Number of consecutive limit-up days ending at the last data point
    """
    if df is None or len(df) == 0:
        return 0

    # Get pct_change column
    if 'pct_change' not in df.columns:
        if 'close' in df.columns and len(df) > 1:
            # Calculate pct_change from close prices
            pct_change = df['close'].pct_change()
        else:
            return 0
    else:
        pct_change = df['pct_change']

    # Look at recent data
    recent_pct = pct_change.iloc[-lookback:] if len(pct_change) >= lookback else pct_change

    # Detect limit-up days
    is_limit_up = recent_pct >= threshold

    # Count consecutive limit-up days from the end
    streak = 0
    for val in reversed(is_limit_up.values):
        if val:
            streak += 1
        else:
            break

    return streak


# ============================================================
# Pattern Detection Functions
# ============================================================

def detect_golden_cross(df: pd.DataFrame,
                        fast_period: int = 20,
                        slow_period: int = 50) -> Dict[str, Any]:
    """Detect Golden Cross pattern.

    Golden Cross occurs when a faster-moving average crosses above
    a slower-moving average, typically signaling a bullish trend.

    Args:
        df: DataFrame with OHLCV data
        fast_period: Fast EMA period (default: 20)
        slow_period: Slow EMA period (default: 50)

    Returns:
        Dictionary with detection results:
        {
            'golden_cross': bool,
            'fast_ema': float,
            'slow_ema': float,
            'position': str ('above', 'below', 'crossing')
        }
    """
    if df is None or len(df) < slow_period:
        return {
            'golden_cross': False,
            'fast_ema': None,
            'slow_ema': None,
            'position': 'unknown',
            'reason': 'Insufficient data'
        }

    # Calculate EMAs
    df_temp = calculate_ema(df.copy(), period=fast_period)
    df_temp = calculate_ema(df_temp, period=slow_period)

    fast_col = f'EMA{fast_period}'
    slow_col = f'EMA{slow_period}'

    if fast_col not in df_temp.columns or slow_col not in df_temp.columns:
        return {
            'golden_cross': False,
            'fast_ema': None,
            'slow_ema': None,
            'position': 'unknown'
        }

    # Get latest values
    fast_ema = df_temp[fast_col].iloc[-1]
    slow_ema = df_temp[slow_col].iloc[-1]

    # Check previous values for crossing detection
    if len(df_temp) >= 2:
        prev_fast = df_temp[fast_col].iloc[-2]
        prev_slow = df_temp[slow_col].iloc[-2]

        # Golden cross: fast crosses above slow
        is_crossing = prev_fast <= prev_slow and fast_ema > slow_ema
    else:
        is_crossing = False

    # Determine position
    if fast_ema > slow_ema:
        position = 'above'
    elif fast_ema < slow_ema:
        position = 'below'
    else:
        position = 'equal'

    return {
        'golden_cross': is_crossing,
        'detected': is_crossing,
        'fast_ema': round(fast_ema, 4) if not pd.isna(fast_ema) else None,
        'slow_ema': round(slow_ema, 4) if not pd.isna(slow_ema) else None,
        'position': position
    }


def detect_death_cross(df: pd.DataFrame,
                       fast_period: int = 20,
                       slow_period: int = 50) -> Dict[str, Any]:
    """Detect Death Cross pattern.

    Death Cross occurs when a faster-moving average crosses below
    a slower-moving average, typically signaling a bearish trend.

    Args:
        df: DataFrame with OHLCV data
        fast_period: Fast EMA period (default: 20)
        slow_period: Slow EMA period (default: 50)

    Returns:
        Dictionary with detection results
    """
    if df is None or len(df) < slow_period:
        return {
            'death_cross': False,
            'fast_ema': None,
            'slow_ema': None,
            'position': 'unknown',
            'reason': 'Insufficient data'
        }

    # Calculate EMAs
    df_temp = calculate_ema(df.copy(), period=fast_period)
    df_temp = calculate_ema(df_temp, period=slow_period)

    fast_col = f'EMA{fast_period}'
    slow_col = f'EMA{slow_period}'

    if fast_col not in df_temp.columns or slow_col not in df_temp.columns:
        return {
            'death_cross': False,
            'fast_ema': None,
            'slow_ema': None,
            'position': 'unknown'
        }

    # Get latest values
    fast_ema = df_temp[fast_col].iloc[-1]
    slow_ema = df_temp[slow_col].iloc[-1]

    # Check previous values for crossing detection
    if len(df_temp) >= 2:
        prev_fast = df_temp[fast_col].iloc[-2]
        prev_slow = df_temp[slow_col].iloc[-2]

        # Death cross: fast crosses below slow
        is_crossing = prev_fast >= prev_slow and fast_ema < slow_ema
    else:
        is_crossing = False

    # Determine position
    if fast_ema > slow_ema:
        position = 'above'
    elif fast_ema < slow_ema:
        position = 'below'
    else:
        position = 'equal'

    return {
        'death_cross': is_crossing,
        'detected': is_crossing,
        'fast_ema': round(fast_ema, 4) if not pd.isna(fast_ema) else None,
        'slow_ema': round(slow_ema, 4) if not pd.isna(slow_ema) else None,
        'position': position
    }


def detect_rsi_divergence(df: pd.DataFrame,
                          period: int = 14,
                          lookback: int = 20) -> Dict[str, Any]:
    """Detect RSI Divergence pattern.

    Bullish Divergence: Price makes lower low, but RSI makes higher low
    Bearish Divergence: Price makes higher high, but RSI makes lower high

    Args:
        df: DataFrame with OHLCV data
        period: RSI period (default: 14)
        lookback: Number of periods to look back for divergence (default: 20)

    Returns:
        Dictionary with divergence detection results:
        {
            'bullish_divergence': bool,
            'bearish_divergence': bool,
            'divergence': str ('bullish', 'bearish', 'none')
        }
    """
    if df is None or len(df) < period + lookback:
        return {
            'bullish_divergence': False,
            'bearish_divergence': False,
            'divergence': 'none',
            'reason': 'Insufficient data'
        }

    # Calculate RSI
    df_temp = calculate_rsi(df.copy(), period=period)
    rsi_col = f'RSI{period}'

    if rsi_col not in df_temp.columns:
        return {
            'bullish_divergence': False,
            'bearish_divergence': False,
            'divergence': 'none'
        }

    # Get recent data
    recent_close = df_temp['close'].iloc[-lookback:]
    recent_rsi = df_temp[rsi_col].iloc[-lookback:]

    # Drop NaN values
    valid_idx = recent_rsi.notna()
    if valid_idx.sum() < 5:
        return {
            'bullish_divergence': False,
            'bearish_divergence': False,
            'divergence': 'none'
        }

    recent_close = recent_close[valid_idx]
    recent_rsi = recent_rsi[valid_idx]

    if len(recent_close) < 5:
        return {
            'bullish_divergence': False,
            'bearish_divergence': False,
            'divergence': 'none'
        }

    # Find local extremes
    bullish_div = False
    bearish_div = False

    # Check for bullish divergence (price lower low, RSI higher low)
    # Find lows in the lookback period
    try:
        # Simple divergence check: compare last two significant lows
        lows_idx = []
        for i in range(1, len(recent_close) - 1):
            if recent_close.iloc[i] < recent_close.iloc[i-1] and \
               recent_close.iloc[i] < recent_close.iloc[i+1]:
                lows_idx.append(i)

        if len(lows_idx) >= 2:
            # Check if price made lower low but RSI made higher low
            price_low1 = recent_close.iloc[lows_idx[-2]]
            price_low2 = recent_close.iloc[lows_idx[-1]]
            rsi_low1 = recent_rsi.iloc[lows_idx[-2]]
            rsi_low2 = recent_rsi.iloc[lows_idx[-1]]

            if price_low2 < price_low1 and rsi_low2 > rsi_low1:
                bullish_div = True

        # Check for bearish divergence (price higher high, RSI lower high)
        highs_idx = []
        for i in range(1, len(recent_close) - 1):
            if recent_close.iloc[i] > recent_close.iloc[i-1] and \
               recent_close.iloc[i] > recent_close.iloc[i+1]:
                highs_idx.append(i)

        if len(highs_idx) >= 2:
            price_high1 = recent_close.iloc[highs_idx[-2]]
            price_high2 = recent_close.iloc[highs_idx[-1]]
            rsi_high1 = recent_rsi.iloc[highs_idx[-2]]
            rsi_high2 = recent_rsi.iloc[highs_idx[-1]]

            if price_high2 > price_high1 and rsi_high2 < rsi_high1:
                bearish_div = True

    except Exception:
        pass

    # Determine overall divergence type
    if bullish_div:
        divergence = 'bullish'
    elif bearish_div:
        divergence = 'bearish'
    else:
        divergence = 'none'

    return {
        'bullish_divergence': bullish_div,
        'bearish_divergence': bearish_div,
        'divergence': divergence,
        'rsi_value': round(recent_rsi.iloc[-1], 2) if not pd.isna(recent_rsi.iloc[-1]) else None
    }


def volume_price_divergence(df: pd.DataFrame,
                            lookback: int = 10) -> Dict[str, Any]:
    """Detect Volume-Price Divergence.

    Volume-Price Divergence occurs when:
    - Price rises but volume decreases (weak uptrend, potential reversal)
    - Price falls but volume decreases (weak downtrend)

    Args:
        df: DataFrame with OHLCV data
        lookback: Number of periods to analyze (default: 10)

    Returns:
        Dictionary with divergence detection results:
        {
            'divergence': bool,
            'detected': bool,
            'type': str ('weak_uptrend', 'weak_downtrend', 'none'),
            'price_trend': str ('up', 'down', 'flat'),
            'volume_trend': str ('up', 'down', 'flat')
        }
    """
    if df is None or len(df) < lookback:
        return {
            'divergence': False,
            'detected': False,
            'type': 'none',
            'reason': 'Insufficient data'
        }

    # Get recent data
    recent_close = df['close'].iloc[-lookback:]
    recent_volume = df['volume'].iloc[-lookback:]

    # Calculate trends
    price_start = recent_close.iloc[0]
    price_end = recent_close.iloc[-1]
    price_trend = 'up' if price_end > price_start else ('down' if price_end < price_start else 'flat')

    vol_start = recent_volume.iloc[0]
    vol_end = recent_volume.iloc[-1]
    volume_trend = 'up' if vol_end > vol_start else ('down' if vol_end < vol_start else 'flat')

    # Detect divergence
    divergence_detected = False
    divergence_type = 'none'

    if price_trend == 'up' and volume_trend == 'down':
        divergence_detected = True
        divergence_type = 'weak_uptrend'  # Price up, volume down = weak buying
    elif price_trend == 'down' and volume_trend == 'down':
        divergence_detected = True
        divergence_type = 'weak_downtrend'  # Price down, volume down = weak selling

    return {
        'divergence': divergence_detected,
        'detected': divergence_detected,
        'type': divergence_type,
        'price_trend': price_trend,
        'volume_trend': volume_trend,
        'price_change_pct': round((price_end - price_start) / price_start * 100, 2) if price_start > 0 else None,
        'volume_change_pct': round((vol_end - vol_start) / vol_start * 100, 2) if vol_start > 0 else None
    }


# ============================================================
# Indicator Summary Generator
# ============================================================

def generate_indicator_summary(df: pd.DataFrame) -> Dict[str, Any]:
    """Generate a consolidated indicator summary for LLM consumption.

    This function calculates all key indicators and produces a structured
    summary that can be easily consumed by LLM for analysis.

    Args:
        df: DataFrame with OHLCV data

    Returns:
        Dictionary containing:
        - trend_indicators: EMA, SMA analysis
        - momentum_indicators: MACD, RSI, KDJ analysis
        - volatility_indicators: BOLL, ATR analysis
        - volume_indicators: OBV, volume ratio analysis
        - pattern_signals: Detected patterns
        - overall_signal: Aggregated signal (bullish/bearish/neutral)
    """
    if df is None or len(df) < 5:
        return {
            'trend_indicators': {},
            'momentum_indicators': {},
            'volatility_indicators': {},
            'volume_indicators': {},
            'pattern_signals': {},
            'overall_signal': 'neutral',
            'error': 'Insufficient data'
        }

    # Calculate all indicators
    df_ind = calculate_ema(df.copy(), period=20)
    df_ind = calculate_ema(df_ind, period=50)
    df_ind = calculate_sma(df_ind, period=20)
    df_ind = calculate_macd(df_ind)
    df_ind = calculate_rsi(df_ind, period=14)
    df_ind = calculate_kdj(df_ind)
    df_ind = calculate_boll(df_ind)
    df_ind = calculate_atr(df_ind)
    df_ind = calculate_obv(df_ind)
    df_ind = calculate_volume_ratio(df_ind)

    # Extract latest values
    summary = {
        'trend_indicators': {},
        'momentum_indicators': {},
        'volatility_indicators': {},
        'volume_indicators': {},
        'pattern_signals': {},
        'overall_signal': 'neutral'
    }

    # Trend indicators
    if 'EMA20' in df_ind.columns:
        ema20 = df_ind['EMA20'].iloc[-1]
        if not pd.isna(ema20):
            summary['trend_indicators']['EMA20'] = round(ema20, 4)
            # Signal based on price vs EMA20
            close = df_ind['close'].iloc[-1]
            if close > ema20:
                summary['trend_indicators']['EMA20_signal'] = 'bullish'
            elif close < ema20:
                summary['trend_indicators']['EMA20_signal'] = 'bearish'
            else:
                summary['trend_indicators']['EMA20_signal'] = 'neutral'

    if 'EMA50' in df_ind.columns:
        ema50 = df_ind['EMA50'].iloc[-1]
        if not pd.isna(ema50):
            summary['trend_indicators']['EMA50'] = round(ema50, 4)

    # Momentum indicators
    if 'RSI14' in df_ind.columns:
        rsi = df_ind['RSI14'].iloc[-1]
        if not pd.isna(rsi):
            summary['momentum_indicators']['RSI14'] = round(rsi, 2)
            if rsi > 70:
                summary['momentum_indicators']['RSI_signal'] = 'overbought'
            elif rsi < 30:
                summary['momentum_indicators']['RSI_signal'] = 'oversold'
            else:
                summary['momentum_indicators']['RSI_signal'] = 'neutral'

    if 'MACD_DIF' in df_ind.columns and 'MACD_DEA' in df_ind.columns:
        dif = df_ind['MACD_DIF'].iloc[-1]
        dea = df_ind['MACD_DEA'].iloc[-1]
        hist = df_ind['MACD_hist'].iloc[-1] if 'MACD_hist' in df_ind.columns else None

        if not pd.isna(dif) and not pd.isna(dea):
            summary['momentum_indicators']['MACD_DIF'] = round(dif, 4)
            summary['momentum_indicators']['MACD_DEA'] = round(dea, 4)
            if hist is not None and not pd.isna(hist):
                summary['momentum_indicators']['MACD_hist'] = round(hist, 4)

            # MACD signal
            if hist is not None and hist > 0:
                summary['momentum_indicators']['MACD_signal'] = 'bullish'
            elif hist is not None and hist < 0:
                summary['momentum_indicators']['MACD_signal'] = 'bearish'
            else:
                summary['momentum_indicators']['MACD_signal'] = 'neutral'

    if 'K' in df_ind.columns and 'D' in df_ind.columns:
        k = df_ind['K'].iloc[-1]
        d = df_ind['D'].iloc[-1]
        j = df_ind['J'].iloc[-1] if 'J' in df_ind.columns else None

        if not pd.isna(k) and not pd.isna(d):
            summary['momentum_indicators']['KDJ_K'] = round(k, 2)
            summary['momentum_indicators']['KDJ_D'] = round(d, 2)
            if j is not None and not pd.isna(j):
                summary['momentum_indicators']['KDJ_J'] = round(j, 2)

            # KDJ signal
            if k > d and k > 80:
                summary['momentum_indicators']['KDJ_signal'] = 'overbought'
            elif k < d and k < 20:
                summary['momentum_indicators']['KDJ_signal'] = 'oversold'
            elif k > d:
                summary['momentum_indicators']['KDJ_signal'] = 'bullish'
            elif k < d:
                summary['momentum_indicators']['KDJ_signal'] = 'bearish'
            else:
                summary['momentum_indicators']['KDJ_signal'] = 'neutral'

    # Volatility indicators
    if 'BOLL_UPPER' in df_ind.columns:
        upper = df_ind['BOLL_UPPER'].iloc[-1]
        middle = df_ind['BOLL_MIDDLE'].iloc[-1] if 'BOLL_MIDDLE' in df_ind.columns else None
        lower = df_ind['BOLL_LOWER'].iloc[-1] if 'BOLL_LOWER' in df_ind.columns else None

        if not pd.isna(upper):
            summary['volatility_indicators']['BOLL_upper'] = round(upper, 4)
            if middle is not None and not pd.isna(middle):
                summary['volatility_indicators']['BOLL_middle'] = round(middle, 4)
            if lower is not None and not pd.isna(lower):
                summary['volatility_indicators']['BOLL_lower'] = round(lower, 4)

            # Bollinger position
            close = df_ind['close'].iloc[-1]
            if close >= upper:
                summary['volatility_indicators']['BOLL_signal'] = 'overbought'
            elif close <= lower:
                summary['volatility_indicators']['BOLL_signal'] = 'oversold'
            else:
                summary['volatility_indicators']['BOLL_signal'] = 'neutral'

    if 'ATR14' in df_ind.columns:
        atr = df_ind['ATR14'].iloc[-1]
        if not pd.isna(atr):
            summary['volatility_indicators']['ATR14'] = round(atr, 4)
            # High ATR = high volatility
            close = df_ind['close'].iloc[-1]
            atr_pct = atr / close * 100 if close > 0 else 0
            summary['volatility_indicators']['ATR_pct'] = round(atr_pct, 2)
            if atr_pct > 5:
                summary['volatility_indicators']['volatility_level'] = 'high'
            elif atr_pct > 2:
                summary['volatility_indicators']['volatility_level'] = 'medium'
            else:
                summary['volatility_indicators']['volatility_level'] = 'low'

    # Volume indicators
    if 'OBV' in df_ind.columns:
        obv = df_ind['OBV'].iloc[-1]
        if not pd.isna(obv):
            summary['volume_indicators']['OBV'] = round(obv, 0)

    if 'volume_ratio' in df_ind.columns:
        vr = df_ind['volume_ratio'].iloc[-1]
        if not pd.isna(vr):
            summary['volume_indicators']['volume_ratio'] = round(vr, 2)
            if vr > 3:
                summary['volume_indicators']['volume_signal'] = 'high_activity'
            elif vr > 1.5:
                summary['volume_indicators']['volume_signal'] = 'above_average'
            elif vr < 0.5:
                summary['volume_indicators']['volume_signal'] = 'low_activity'
            else:
                summary['volume_indicators']['volume_signal'] = 'normal'

    # Pattern signals
    golden_cross = detect_golden_cross(df)
    death_cross = detect_death_cross(df)
    rsi_div = detect_rsi_divergence(df)
    vol_price_div = volume_price_divergence(df)

    summary['pattern_signals'] = {
        'golden_cross': golden_cross.get('golden_cross', False),
        'death_cross': death_cross.get('death_cross', False),
        'rsi_divergence': rsi_div.get('divergence', 'none'),
        'volume_price_divergence': vol_price_div.get('type', 'none')
    }

    # Calculate overall signal
    bullish_signals = 0
    bearish_signals = 0

    # Count signals
    for indicator in ['EMA20_signal', 'MACD_signal', 'KDJ_signal']:
        signal = summary['trend_indicators'].get(indicator) or \
                 summary['momentum_indicators'].get(indicator)
        if signal == 'bullish':
            bullish_signals += 1
        elif signal == 'bearish':
            bearish_signals += 1

    # Pattern signals
    if summary['pattern_signals']['golden_cross']:
        bullish_signals += 1
    if summary['pattern_signals']['death_cross']:
        bearish_signals += 1
    if summary['pattern_signals']['rsi_divergence'] == 'bullish':
        bullish_signals += 1
    elif summary['pattern_signals']['rsi_divergence'] == 'bearish':
        bearish_signals += 1

    # Determine overall signal
    if bullish_signals > bearish_signals + 1:
        summary['overall_signal'] = 'bullish'
    elif bearish_signals > bullish_signals + 1:
        summary['overall_signal'] = 'bearish'
    else:
        summary['overall_signal'] = 'neutral'

    summary['bullish_count'] = bullish_signals
    summary['bearish_count'] = bearish_signals

    return summary


def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate all indicators and add them to the DataFrame.

    This is the main function that calculates all standard and A-stock
    specific indicators in one call.

    Args:
        df: DataFrame with OHLCV data (columns: open, high, low, close, volume)

    Returns:
        DataFrame with all calculated indicators added as new columns
    """
    if df is None or len(df) == 0:
        return df

    result = df.copy()

    # Calculate all standard indicators
    result = calculate_ema(result, period=20)
    result = calculate_ema(result, period=50)
    result = calculate_sma(result, period=20)
    result = calculate_ma(result, period=5)
    result = calculate_ma(result, period=10)
    result = calculate_macd(result)
    result = calculate_rsi(result, period=14)
    result = calculate_rsi(result, period=7)
    result = calculate_kdj(result)
    result = calculate_boll(result)
    result = calculate_atr(result)

    # Calculate volume indicators
    result = calculate_obv(result)
    result = calculate_volume_ratio(result)
    result = calculate_turnover_rate(result)

    return result


# ============================================================
# Convenience Functions for Common Use Cases
# ============================================================

def get_latest_indicator_values(df: pd.DataFrame) -> Dict[str, Any]:
    """Get the latest values of all indicators.

    Args:
        df: DataFrame with OHLCV data (can have pre-calculated indicators)

    Returns:
        Dictionary with latest indicator values
    """
    if df is None or len(df) == 0:
        return {}

    # Calculate indicators if not already present
    df_ind = calculate_indicators(df)

    # Extract latest values for key indicators
    latest = {}
    indicator_cols = [
        'EMA20', 'EMA50', 'SMA20', 'MA5', 'MA10',
        'MACD_DIF', 'MACD_DEA', 'MACD_hist',
        'RSI7', 'RSI14',
        'K', 'D', 'J',
        'BOLL_UPPER', 'BOLL_MIDDLE', 'BOLL_LOWER',
        'ATR14',
        'OBV', 'volume_ratio'
    ]

    for col in indicator_cols:
        if col in df_ind.columns:
            val = df_ind[col].iloc[-1]
            if not pd.isna(val):
                latest[col] = round(val, 4) if isinstance(val, float) else val

    return latest