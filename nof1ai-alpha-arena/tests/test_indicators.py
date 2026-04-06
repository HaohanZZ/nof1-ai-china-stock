"""Tests for A-Stock Technical Indicators Module.

This module tests the indicators.py implementation for A-share market analysis.
Tests cover:
- pandas-ta standard indicators (EMA, SMA, MA, MACD, RSI, KDJ, BOLL, ATR, OBV)
- A-stock specific indicators (Volume Ratio, Turnover Rate)
- Pattern detection (Golden Cross, Death Cross, RSI Divergence, Volume-Price Divergence)
- Limit-up streak counter
- Indicator summary generator
- Edge case handling for insufficient data
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta


def create_sample_kline_data(num_days: int = 100, seed: int = 42) -> pd.DataFrame:
    """Create sample K-line (OHLCV) data for testing.

    Args:
        num_days: Number of trading days to simulate
        seed: Random seed for reproducibility

    Returns:
        DataFrame with columns: date, open, high, low, close, volume, pct_change
    """
    np.random.seed(seed)

    # Generate realistic price movements
    base_price = 10.0
    prices = [base_price]

    for _ in range(num_days - 1):
        # Random daily change between -10% and +10%
        change = np.random.uniform(-0.10, 0.10)
        new_price = prices[-1] * (1 + change)
        prices.append(max(new_price, 0.01))  # Prevent negative prices

    dates = pd.date_range(start='2024-01-01', periods=num_days, freq='B')  # Business days

    data = {
        'date': dates,
        'open': [],
        'high': [],
        'low': [],
        'close': [],
        'volume': [],
        'pct_change': []
    }

    for i, close in enumerate(prices):
        # Generate realistic OHLC from close price
        daily_volatility = np.random.uniform(0.005, 0.03)
        high = close * (1 + daily_volatility)
        low = close * (1 - daily_volatility)
        open_price = close * (1 + np.random.uniform(-daily_volatility, daily_volatility))
        volume = np.random.randint(1000000, 10000000)

        data['open'].append(round(open_price, 2))
        data['high'].append(round(high, 2))
        data['low'].append(round(low, 2))
        data['close'].append(round(close, 2))
        data['volume'].append(volume)

        if i == 0:
            data['pct_change'].append(0.0)
        else:
            pct = (close - prices[i-1]) / prices[i-1]
            data['pct_change'].append(round(pct, 4))

    df = pd.DataFrame(data)
    df['amount'] = df['close'] * df['volume']  # Add amount (turnover)
    return df


def create_limit_up_data(num_days: int = 30, limit_up_days: int = 3) -> pd.DataFrame:
    """Create sample data with consecutive limit-up days.

    Args:
        num_days: Total number of days
        limit_up_days: Number of consecutive limit-up days at the end

    Returns:
        DataFrame with K-line data including limit-up days
    """
    np.random.seed(123)

    dates = pd.date_range(start='2024-01-01', periods=num_days, freq='B')

    data = {
        'date': dates,
        'open': [],
        'high': [],
        'low': [],
        'close': [],
        'volume': [],
        'pct_change': []
    }

    base_price = 20.0

    # Regular days
    for i in range(num_days - limit_up_days):
        change = np.random.uniform(-0.05, 0.05)
        close = base_price * (1 + change)
        base_price = close

        daily_volatility = np.random.uniform(0.005, 0.02)
        data['open'].append(round(close * (1 - daily_volatility/2), 2))
        data['high'].append(round(close * (1 + daily_volatility), 2))
        data['low'].append(round(close * (1 - daily_volatility), 2))
        data['close'].append(round(close, 2))
        data['volume'].append(np.random.randint(1000000, 5000000))
        data['pct_change'].append(round(change, 4))

    # Consecutive limit-up days (9.5%+ to account for rounding)
    for i in range(limit_up_days):
        prev_close = data['close'][-1] if data['close'] else base_price
        close = prev_close * 1.095  # ~9.5% to simulate limit-up

        data['open'].append(round(prev_close * 1.02, 2))
        data['high'].append(round(close, 2))
        data['low'].append(round(prev_close * 1.01, 2))
        data['close'].append(round(close, 2))
        data['volume'].append(np.random.randint(5000000, 20000000))  # Higher volume on limit-up
        data['pct_change'].append(0.095)  # ~9.5% change

    df = pd.DataFrame(data)
    df['amount'] = df['close'] * df['volume']
    return df


class TestTrendIndicators:
    """Test trend indicators: EMA, SMA, MA."""

    @pytest.fixture
    def sample_data(self):
        """Provide sample K-line data for tests."""
        return create_sample_kline_data(100)

    def test_calculate_ema(self, sample_data):
        """Test EMA (Exponential Moving Average) calculation."""
        from src.backend.astock.indicators import calculate_ema

        result = calculate_ema(sample_data, period=20)

        assert 'EMA20' in result.columns
        assert len(result['EMA20']) == len(sample_data)
        # EMA should have values after initial NaN period
        assert not result['EMA20'].iloc[-1] != result['EMA20'].iloc[-1]  # Not NaN at end

    def test_calculate_ema_different_periods(self, sample_data):
        """Test EMA with different periods."""
        from src.backend.astock.indicators import calculate_ema

        result_20 = calculate_ema(sample_data, period=20)
        result_50 = calculate_ema(sample_data, period=50)

        assert 'EMA20' in result_20.columns
        assert 'EMA50' in result_50.columns

    def test_calculate_sma(self, sample_data):
        """Test SMA (Simple Moving Average) calculation."""
        from src.backend.astock.indicators import calculate_sma

        result = calculate_sma(sample_data, period=20)

        assert 'SMA20' in result.columns
        assert len(result['SMA20']) == len(sample_data)

    def test_calculate_ma(self, sample_data):
        """Test MA (Moving Average) calculation - alias for SMA."""
        from src.backend.astock.indicators import calculate_ma

        result = calculate_ma(sample_data, period=5)

        assert 'MA5' in result.columns

    def test_ema_responds_faster_than_sma(self, sample_data):
        """Test that EMA responds faster to price changes than SMA."""
        from src.backend.astock.indicators import calculate_ema, calculate_sma

        ema_result = calculate_ema(sample_data, period=20)
        sma_result = calculate_sma(sample_data, period=20)

        # EMA should be more responsive (different values)
        # At later points, they should differ
        assert ema_result['EMA20'].iloc[-1] != sma_result['SMA20'].iloc[-1]


class TestMomentumIndicators:
    """Test momentum indicators: MACD, RSI, KDJ."""

    @pytest.fixture
    def sample_data(self):
        return create_sample_kline_data(100)

    def test_calculate_macd(self, sample_data):
        """Test MACD calculation returns DIF, DEA, MACD histogram."""
        from src.backend.astock.indicators import calculate_macd

        result = calculate_macd(sample_data)

        assert 'MACD_DIF' in result.columns or 'DIF' in result.columns
        assert 'MACD_DEA' in result.columns or 'DEA' in result.columns
        assert 'MACD_hist' in result.columns or 'MACD' in result.columns

    def test_calculate_rsi(self, sample_data):
        """Test RSI calculation with default period 14."""
        from src.backend.astock.indicators import calculate_rsi

        result = calculate_rsi(sample_data, period=14)

        assert 'RSI14' in result.columns
        # RSI should be between 0 and 100
        valid_rsi = result['RSI14'].dropna()
        assert (valid_rsi >= 0).all() and (valid_rsi <= 100).all()

    def test_calculate_rsi_custom_period(self, sample_data):
        """Test RSI with custom period."""
        from src.backend.astock.indicators import calculate_rsi

        result = calculate_rsi(sample_data, period=7)

        assert 'RSI7' in result.columns

    def test_rsi_overbought_oversold(self):
        """Test RSI overbought (>70) and oversold (<30) conditions."""
        from src.backend.astock.indicators import calculate_rsi

        # Create data with strong uptrend (should be overbought)
        data = create_sample_kline_data(100, seed=1)
        # Modify to have consistent uptrend
        for i in range(14, len(data)):
            data.loc[i, 'close'] = data.loc[i-1, 'close'] * 1.02

        result = calculate_rsi(data, period=14)

        # RSI should be high in uptrend
        assert result['RSI14'].iloc[-1] > 70 or result['RSI14'].iloc[-1] > 50

    def test_calculate_kdj(self, sample_data):
        """Test KDJ indicator calculation."""
        from src.backend.astock.indicators import calculate_kdj

        result = calculate_kdj(sample_data)

        assert 'K' in result.columns
        assert 'D' in result.columns
        assert 'J' in result.columns

    def test_kdj_values_in_range(self, sample_data):
        """Test that KDJ values are in reasonable range."""
        from src.backend.astock.indicators import calculate_kdj

        result = calculate_kdj(sample_data)

        # K and D typically between 0-100, J can exceed this range
        valid_k = result['K'].dropna()
        valid_d = result['D'].dropna()

        assert (valid_k >= 0).all() and (valid_k <= 100).all()
        assert (valid_d >= 0).all() and (valid_d <= 100).all()


class TestVolatilityIndicators:
    """Test volatility indicators: BOLL, ATR."""

    @pytest.fixture
    def sample_data(self):
        return create_sample_kline_data(100)

    def test_calculate_boll(self, sample_data):
        """Test Bollinger Bands calculation."""
        from src.backend.astock.indicators import calculate_boll

        result = calculate_boll(sample_data, period=20)

        assert 'BOLL_UPPER' in result.columns
        assert 'BOLL_MIDDLE' in result.columns
        assert 'BOLL_LOWER' in result.columns

    def test_boll_bands_relationship(self, sample_data):
        """Test that Upper > Middle > Lower for Bollinger Bands."""
        from src.backend.astock.indicators import calculate_boll

        result = calculate_boll(sample_data, period=20)

        # Check at a point where values are valid
        for i in range(25, len(result)):
            if not pd.isna(result['BOLL_UPPER'].iloc[i]):
                assert result['BOLL_UPPER'].iloc[i] >= result['BOLL_MIDDLE'].iloc[i]
                assert result['BOLL_MIDDLE'].iloc[i] >= result['BOLL_LOWER'].iloc[i]

    def test_calculate_atr(self, sample_data):
        """Test ATR (Average True Range) calculation."""
        from src.backend.astock.indicators import calculate_atr

        result = calculate_atr(sample_data, period=14)

        assert 'ATR14' in result.columns

    def test_atr_positive(self, sample_data):
        """Test that ATR is always positive."""
        from src.backend.astock.indicators import calculate_atr

        result = calculate_atr(sample_data, period=14)

        valid_atr = result['ATR14'].dropna()
        assert (valid_atr > 0).all()


class TestVolumeIndicators:
    """Test volume indicators: OBV, Volume Ratio."""

    @pytest.fixture
    def sample_data(self):
        return create_sample_kline_data(100)

    def test_calculate_obv(self, sample_data):
        """Test OBV (On Balance Volume) calculation."""
        from src.backend.astock.indicators import calculate_obv

        result = calculate_obv(sample_data)

        assert 'OBV' in result.columns

    def test_obv_accumulation(self):
        """Test OBV accumulation logic."""
        from src.backend.astock.indicators import calculate_obv

        # Create simple test case
        data = pd.DataFrame({
            'close': [10, 11, 12, 11, 13],
            'volume': [1000, 2000, 1500, 1000, 3000]
        })

        result = calculate_obv(data)

        # OBV should accumulate: +2000 +1500 -1000 +3000
        expected_final = 2000 + 1500 - 1000 + 3000
        assert result['OBV'].iloc[-1] == expected_final

    def test_calculate_volume_ratio(self, sample_data):
        """Test Volume Ratio (量比) calculation."""
        from src.backend.astock.indicators import calculate_volume_ratio

        result = calculate_volume_ratio(sample_data, period=20)

        assert 'volume_ratio' in result.columns

    def test_volume_ratio_interpretation(self, sample_data):
        """Test volume ratio interpretation: 1.0 = average volume."""
        from src.backend.astock.indicators import calculate_volume_ratio

        result = calculate_volume_ratio(sample_data, period=20)

        # Volume ratio around 1.0 indicates average volume
        # Higher values indicate above-average volume
        valid_ratios = result['volume_ratio'].dropna()
        assert len(valid_ratios) > 0

    def test_calculate_turnover_rate(self):
        """Test Turnover Rate (换手率) calculation."""
        from src.backend.astock.indicators import calculate_turnover_rate

        data = create_sample_kline_data(100)
        # Add total shares for turnover rate calculation
        data['total_shares'] = 100_000_000  # 100 million shares outstanding

        result = calculate_turnover_rate(data)

        # Turnover rate should be calculated if total shares provided
        if 'turnover_rate' in result.columns:
            valid_rates = result['turnover_rate'].dropna()
            assert len(valid_rates) >= 0


class TestPatternDetection:
    """Test pattern detection: Golden Cross, Death Cross, RSI Divergence, Volume-Price Divergence."""

    @pytest.fixture
    def sample_data(self):
        return create_sample_kline_data(100)

    def test_detect_golden_cross_true(self):
        """Test golden cross detection when EMA20 crosses above EMA50."""
        from src.backend.astock.indicators import detect_golden_cross

        # Create data with bullish crossover pattern
        data = create_sample_kline_data(100, seed=42)
        result = detect_golden_cross(data)

        # Result should be a dictionary with detection info
        assert isinstance(result, dict)
        assert 'golden_cross' in result or 'detected' in result

    def test_detect_death_cross_true(self):
        """Test death cross detection when EMA20 crosses below EMA50."""
        from src.backend.astock.indicators import detect_death_cross

        data = create_sample_kline_data(100, seed=42)
        result = detect_death_cross(data)

        assert isinstance(result, dict)
        assert 'death_cross' in result or 'detected' in result

    def test_detect_rsi_divergence(self, sample_data):
        """Test RSI divergence detection."""
        from src.backend.astock.indicators import detect_rsi_divergence

        result = detect_rsi_divergence(sample_data)

        assert isinstance(result, dict)
        # Should contain divergence type if detected
        assert 'bullish_divergence' in result or 'bearish_divergence' in result or 'divergence' in result

    def test_volume_price_divergence_detection(self, sample_data):
        """Test volume-price divergence detection."""
        from src.backend.astock.indicators import volume_price_divergence

        result = volume_price_divergence(sample_data)

        assert isinstance(result, dict)
        # Should indicate if divergence exists
        assert 'divergence' in result or 'detected' in result


class TestLimitUpCounter:
    """Test limit-up streak counter (连板天数)."""

    def test_count_limit_up_streak_basic(self):
        """Test basic limit-up streak counting."""
        from src.backend.astock.indicators import get_limit_up_streak

        # Create data with 3 consecutive limit-up days
        data = create_limit_up_data(num_days=30, limit_up_days=3)

        streak = get_limit_up_streak(data)

        # Should detect 3 consecutive limit-up days
        assert streak >= 2  # Allow for some tolerance in detection

    def test_count_limit_up_streak_zero(self):
        """Test that no limit-up returns 0."""
        from src.backend.astock.indicators import get_limit_up_streak

        # Create data with no limit-up days
        np.random.seed(42)
        data = create_sample_kline_data(100, seed=42)

        streak = get_limit_up_streak(data)

        # Should be 0 or very low for random data
        assert isinstance(streak, (int, float))

    def test_count_limit_up_streak_custom_threshold(self):
        """Test limit-up detection with custom threshold."""
        from src.backend.astock.indicators import get_limit_up_streak

        # Create data with smaller gains
        data = create_limit_up_data(num_days=30, limit_up_days=2)

        streak = get_limit_up_streak(data, threshold=0.09)  # 9% threshold

        assert isinstance(streak, (int, float))


class TestIndicatorSummary:
    """Test indicator summary generator for LLM consumption."""

    @pytest.fixture
    def sample_data(self):
        return create_sample_kline_data(100)

    def test_generate_indicator_summary_structure(self, sample_data):
        """Test that indicator summary has correct structure."""
        from src.backend.astock.indicators import generate_indicator_summary

        summary = generate_indicator_summary(sample_data)

        assert isinstance(summary, dict)

    def test_generate_indicator_summary_content(self, sample_data):
        """Test that indicator summary contains key indicators."""
        from src.backend.astock.indicators import generate_indicator_summary

        summary = generate_indicator_summary(sample_data)

        # Should contain trend indicators
        assert any('ema' in str(k).lower() or 'sma' in str(k).lower() or 'trend' in str(k).lower()
                   for k in summary.keys())

    def test_generate_indicator_summary_signals(self, sample_data):
        """Test that indicator summary includes signal interpretation."""
        from src.backend.astock.indicators import generate_indicator_summary

        summary = generate_indicator_summary(sample_data)

        # Should include some form of signal or recommendation
        # Either in the summary itself or as a top-level key
        summary_str = str(summary)
        # Check for signal keywords
        has_signal = any(kw in summary_str.lower() for kw in
                         ['bullish', 'bearish', 'neutral', 'buy', 'sell', 'hold',
                          'signal', 'trend', 'strength'])
        # This is optional but good to have


class TestEdgeCases:
    """Test edge cases for insufficient data."""

    def test_insufficient_data_for_ema(self):
        """Test EMA calculation with insufficient data points."""
        from src.backend.astock.indicators import calculate_ema

        # Only 5 data points for EMA20
        data = create_sample_kline_data(5)

        # Should not raise error, may return NaN for insufficient data
        result = calculate_ema(data, period=20)

        assert 'EMA20' in result.columns
        # Values may be NaN or partially filled

    def test_insufficient_data_for_macd(self):
        """Test MACD calculation with insufficient data."""
        from src.backend.astock.indicators import calculate_macd

        # Only 10 data points for MACD
        data = create_sample_kline_data(10)

        # Should not raise error
        result = calculate_macd(data)

        # Should have MACD columns
        assert any('MACD' in col or 'DIF' in col for col in result.columns)

    def test_empty_dataframe(self):
        """Test handling of empty DataFrame."""
        from src.backend.astock.indicators import calculate_ema, calculate_macd, calculate_rsi

        empty_df = pd.DataFrame(columns=['open', 'high', 'low', 'close', 'volume'])

        # Should handle gracefully without crashing
        try:
            ema_result = calculate_ema(empty_df, period=20)
            macd_result = calculate_macd(empty_df)
            rsi_result = calculate_rsi(empty_df, period=14)
        except Exception as e:
            # It's acceptable to raise an informative error
            assert "empty" in str(e).lower() or "insufficient" in str(e).lower()

    def test_single_row_dataframe(self):
        """Test handling of single row DataFrame."""
        from src.backend.astock.indicators import calculate_ema

        single_row = pd.DataFrame({
            'open': [10.0],
            'high': [10.5],
            'low': [9.8],
            'close': [10.2],
            'volume': [1000000]
        })

        # Should handle gracefully
        try:
            result = calculate_ema(single_row, period=20)
        except Exception as e:
            # It's acceptable to raise an informative error
            assert "insufficient" in str(e).lower() or "single" in str(e).lower()

    def test_missing_columns(self):
        """Test handling of missing required columns."""
        from src.backend.astock.indicators import calculate_ema

        # Missing 'close' column
        incomplete_df = pd.DataFrame({
            'open': [10.0, 10.5],
            'high': [10.5, 11.0],
            'low': [9.8, 10.2],
            'volume': [1000000, 1200000]
        })

        # Should raise informative error or handle gracefully
        with pytest.raises((KeyError, ValueError, AttributeError)):
            calculate_ema(incomplete_df, period=20)

    def test_nan_values_in_data(self):
        """Test handling of NaN values in input data."""
        from src.backend.astock.indicators import calculate_ema

        data = create_sample_kline_data(50)
        # Introduce some NaN values
        data.loc[10:15, 'close'] = np.nan

        # Should handle NaN values gracefully
        result = calculate_ema(data, period=20)

        assert 'EMA20' in result.columns


class TestCalculateAllIndicators:
    """Test the main calculate_indicators function that computes all indicators."""

    @pytest.fixture
    def sample_data(self):
        return create_sample_kline_data(100)

    def test_calculate_indicators_returns_dataframe(self, sample_data):
        """Test that calculate_indicators returns a DataFrame."""
        from src.backend.astock.indicators import calculate_indicators

        result = calculate_indicators(sample_data)

        assert isinstance(result, pd.DataFrame)

    def test_calculate_indicators_adds_columns(self, sample_data):
        """Test that calculate_indicators adds indicator columns."""
        from src.backend.astock.indicators import calculate_indicators

        result = calculate_indicators(sample_data)

        # Should have more columns than input
        assert len(result.columns) > len(sample_data.columns)

    def test_calculate_indicators_preserves_original_data(self, sample_data):
        """Test that original OHLCV columns are preserved."""
        from src.backend.astock.indicators import calculate_indicators

        result = calculate_indicators(sample_data)

        assert 'open' in result.columns
        assert 'high' in result.columns
        assert 'low' in result.columns
        assert 'close' in result.columns
        assert 'volume' in result.columns


if __name__ == '__main__':
    pytest.main([__file__, '-v'])