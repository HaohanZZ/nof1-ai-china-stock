"""
Risk Alert Module Tests.

This module tests the RiskAlertManager functionality for:
- Abnormal price movement detection
- Limit-down warning
- Volume surge detection
- Negative news detection
- Technical indicator reversal detection
- Sector weakness monitoring
- Composite risk score calculation
- Risk level classification
- Alert history storage
- Push notification triggering

Author: Agent-Risk
"""

import pytest
from datetime import datetime, date
from typing import Dict, Any, List
from unittest.mock import Mock, patch, MagicMock
import pandas as pd
import numpy as np

from src.backend.astock.risk_alert import (
    RiskAlertManager,
    RiskAlert,
    RiskLevel,
    RiskFactor,
    check_abnormal_price,
    check_limit_down_warning,
    check_volume_surge,
    check_negative_news,
    check_indicator_reversal,
    check_sector_weakness,
    calculate_composite_risk_score,
    classify_risk_level,
)
from src.backend.astock.market_rules import StockType, get_limit_threshold, detect_stock_type


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def risk_manager():
    """Create a RiskAlertManager instance for testing."""
    return RiskAlertManager()


@pytest.fixture
def mock_stock_data():
    """Mock stock data for testing."""
    return {
        "code": "600519",
        "name": "贵州茅台",
        "current_price": 1800.0,
        "prev_close": 1780.0,
        "change_pct": 1.12,  # 1.12% up
        "volume": 1000000,
        "avg_volume": 500000,  # 2x average volume
        "high": 1820.0,
        "low": 1770.0,
        "turnover": 1800000000,
    }


@pytest.fixture
def mock_stock_data_negative():
    """Mock stock data with negative movement."""
    return {
        "code": "600519",
        "name": "贵州茅台",
        "current_price": 1600.0,
        "prev_close": 1780.0,
        "change_pct": -10.11,  # -10.11% down (near limit down for main board)
        "volume": 1500000,
        "avg_volume": 500000,  # 3x average volume
        "high": 1780.0,
        "low": 1580.0,
        "turnover": 2400000000,
    }


@pytest.fixture
def mock_stock_data_gem():
    """Mock GEM stock data (创业板)."""
    return {
        "code": "300750",
        "name": "宁德时代",
        "current_price": 180.0,
        "prev_close": 200.0,
        "change_pct": -10.0,  # -10% (within limit for GEM)
        "volume": 2000000,
        "avg_volume": 800000,
        "high": 200.0,
        "low": 175.0,
    }


@pytest.fixture
def mock_stock_data_st():
    """Mock ST stock data."""
    return {
        "code": "600001",
        "name": "ST某某",
        "current_price": 2.0,
        "prev_close": 2.1,
        "change_pct": -4.76,  # Near limit down for ST (-5%)
        "volume": 500000,
        "avg_volume": 300000,
        "high": 2.1,
        "low": 1.95,
    }


@pytest.fixture
def mock_news_data():
    """Mock news analysis data."""
    return {
        "sentiment": "negative",
        "sentiment_score": -0.7,
        "keywords": ["下跌", "亏损", "风险"],
        "summary": "公司发布业绩预告，预计全年亏损...",
        "impact_level": "high",
    }


@pytest.fixture
def mock_indicator_data():
    """Mock indicator data for reversal detection."""
    return {
        "MACD_DIF": -0.5,
        "MACD_DEA": 0.2,
        "MACD_hist": -0.7,  # Negative histogram = bearish
        "RSI14": 75,  # Overbought
        "RSI_prev": 80,
        "K": 85,
        "D": 90,
        "J": 75,
        "EMA20": 1750.0,
        "EMA50": 1780.0,
        "close": 1600.0,  # Below both EMAs = bearish
    }


@pytest.fixture
def mock_sector_data():
    """Mock sector data."""
    return {
        "sector_name": "白酒",
        "change_pct": -3.5,  # Sector down 3.5%
        "leading_stock": "600519",
        "leading_stock_change": -5.0,
    }


@pytest.fixture
def mock_kline_data():
    """Mock K-line data for indicator calculation."""
    dates = pd.date_range(start='2024-01-01', periods=60, freq='D')
    data = {
        'date': dates,
        'open': np.random.uniform(1700, 1800, 60),
        'high': np.random.uniform(1800, 1850, 60),
        'low': np.random.uniform(1650, 1750, 60),
        'close': np.linspace(1800, 1600, 60),  # Declining trend
        'volume': np.random.uniform(500000, 1500000, 60),
    }
    return pd.DataFrame(data)


# =============================================================================
# Tests for RiskAlert Data Class
# =============================================================================

class TestRiskAlert:
    """Tests for RiskAlert data class."""

    def test_risk_alert_creation(self):
        """Test creating a RiskAlert instance."""
        alert = RiskAlert(
            stock_code="600519",
            alert_type="price_abnormal",
            risk_level=RiskLevel.HIGH,
            risk_score=0.85,
            message="Price dropped 10% in single day",
            timestamp=datetime.now(),
            details={"change_pct": -10.0}
        )
        assert alert.stock_code == "600519"
        assert alert.alert_type == "price_abnormal"
        assert alert.risk_level == RiskLevel.HIGH
        assert alert.risk_score == 0.85

    def test_risk_alert_to_dict(self):
        """Test converting RiskAlert to dictionary."""
        alert = RiskAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level=RiskLevel.CRITICAL,
            risk_score=0.95,
            message="Stock at limit down",
            timestamp=datetime.now(),
            details={"change_pct": -10.0, "stock_type": "main"}
        )
        alert_dict = alert.to_dict()
        assert isinstance(alert_dict, dict)
        assert alert_dict["stock_code"] == "600519"
        assert alert_dict["risk_level"] == "critical"


# =============================================================================
# Tests for check_abnormal_price (Task 66)
# =============================================================================

class TestCheckAbnormalPrice:
    """Tests for abnormal price movement detection."""

    def test_normal_price_movement(self, mock_stock_data):
        """Test that normal price movement returns no alert."""
        result = check_abnormal_price(mock_stock_data, StockType.MAIN_BOARD)
        assert result is None or result["risk_score"] < 0.3

    def test_abnormal_price_drop_main_board(self, mock_stock_data_negative):
        """Test detecting abnormal price drop for main board stock."""
        result = check_abnormal_price(mock_stock_data_negative, StockType.MAIN_BOARD)
        assert result is not None
        assert result["alert_type"] == "price_abnormal"
        assert result["risk_score"] >= 0.5

    def test_dynamic_threshold_by_stock_type_gem(self, mock_stock_data_gem):
        """Test dynamic threshold for GEM stock (20% limit)."""
        # GEM stocks have 20% limit, so -10% is not abnormal
        result = check_abnormal_price(mock_stock_data_gem, StockType.GEM)
        assert result is None or result["risk_score"] < 0.3

    def test_dynamic_threshold_by_stock_type_st(self, mock_stock_data_st):
        """Test dynamic threshold for ST stock (5% limit)."""
        # ST stocks have 5% limit, so -4.76% is near abnormal
        result = check_abnormal_price(mock_stock_data_st, StockType.ST)
        assert result is not None
        assert result["risk_score"] >= 0.4

    def test_price_surge_detection(self):
        """Test detecting abnormal price surge."""
        surge_data = {
            "code": "600519",
            "change_pct": 9.5,  # Near limit up
            "current_price": 1950.0,
            "prev_close": 1780.0,
        }
        result = check_abnormal_price(surge_data, StockType.MAIN_BOARD)
        assert result is not None
        # Message contains Chinese keywords for surge/abnormal
        assert "异常" in result["message"] or "上涨" in result["message"]

    def test_insufficient_data_returns_none(self):
        """Test that insufficient data returns None."""
        incomplete_data = {"code": "600519"}
        result = check_abnormal_price(incomplete_data, StockType.MAIN_BOARD)
        assert result is None


# =============================================================================
# Tests for check_limit_down_warning (Task 67)
# =============================================================================

class TestCheckLimitDownWarning:
    """Tests for limit-down warning detection."""

    def test_limit_down_main_board(self, mock_stock_data_negative):
        """Test detecting limit down for main board stock."""
        # Main board limit is -10%
        data = mock_stock_data_negative.copy()
        data["change_pct"] = -10.0
        result = check_limit_down_warning(data, StockType.MAIN_BOARD)
        assert result is not None
        assert result["alert_type"] == "limit_down"
        assert result["risk_score"] >= 0.8

    def test_near_limit_down_warning(self, mock_stock_data_negative):
        """Test warning when price is near limit down."""
        data = mock_stock_data_negative.copy()
        data["change_pct"] = -9.5  # Near limit
        result = check_limit_down_warning(data, StockType.MAIN_BOARD)
        assert result is not None
        # Message contains Chinese keyword for "near/approaching"
        assert "接近" in result["message"]

    def test_gem_limit_down_threshold(self, mock_stock_data_gem):
        """Test GEM stock limit down threshold (-20%)."""
        data = mock_stock_data_gem.copy()
        data["change_pct"] = -19.5  # Near GEM limit
        result = check_limit_down_warning(data, StockType.GEM)
        assert result is not None
        assert result["risk_score"] >= 0.8

    def test_st_limit_down_threshold(self, mock_stock_data_st):
        """Test ST stock limit down threshold (-5%)."""
        result = check_limit_down_warning(mock_stock_data_st, StockType.ST)
        assert result is not None
        assert result["alert_type"] == "limit_down"

    def test_new_stock_no_limit(self):
        """Test that new stocks have no limit down."""
        new_stock_data = {
            "code": "688001",
            "change_pct": -30.0,  # Even large drop has no limit
            "current_price": 50.0,
            "prev_close": 70.0,
        }
        result = check_limit_down_warning(new_stock_data, StockType.NEW_STOCK)
        # New stocks have no limit, but should still warn about large drops
        assert result is None or result["risk_score"] < 0.5

    def test_normal_movement_no_warning(self, mock_stock_data):
        """Test that normal movement doesn't trigger warning."""
        result = check_limit_down_warning(mock_stock_data, StockType.MAIN_BOARD)
        assert result is None


# =============================================================================
# Tests for check_volume_surge (Task 68)
# =============================================================================

class TestCheckVolumeSurge:
    """Tests for volume surge detection."""

    def test_volume_surge_detection(self, mock_stock_data_negative):
        """Test detecting volume surge (>3x average)."""
        result = check_volume_surge(mock_stock_data_negative)
        assert result is not None
        assert result["alert_type"] == "volume_surge"
        assert result["risk_score"] >= 0.3

    def test_normal_volume_no_alert(self, mock_stock_data):
        """Test that normal volume doesn't trigger alert."""
        result = check_volume_surge(mock_stock_data)
        assert result is None or result["risk_score"] < 0.2

    def test_high_volume_ratio_calculation(self):
        """Test volume ratio calculation."""
        data = {
            "code": "600519",
            "volume": 3000000,
            "avg_volume": 1000000,  # 3x average
        }
        result = check_volume_surge(data)
        assert result is not None
        assert result["details"]["volume_ratio"] == 3.0

    def test_extreme_volume_surge(self):
        """Test extreme volume surge (>5x)."""
        data = {
            "code": "600519",
            "volume": 5000000,
            "avg_volume": 1000000,  # 5x average
        }
        result = check_volume_surge(data)
        assert result is not None
        assert result["risk_score"] >= 0.5

    def test_missing_volume_data(self):
        """Test handling missing volume data."""
        incomplete_data = {"code": "600519", "volume": 1000000}
        result = check_volume_surge(incomplete_data)
        assert result is None


# =============================================================================
# Tests for check_negative_news (Task 69)
# =============================================================================

class TestCheckNegativeNews:
    """Tests for negative news detection."""

    def test_negative_news_detection(self, mock_news_data):
        """Test detecting negative news sentiment."""
        result = check_negative_news(mock_news_data)
        assert result is not None
        assert result["alert_type"] == "negative_news"
        assert result["risk_score"] >= 0.4

    def test_positive_news_no_alert(self):
        """Test that positive news doesn't trigger alert."""
        positive_news = {
            "sentiment": "positive",
            "sentiment_score": 0.8,
            "keywords": ["增长", "盈利", "突破"],
        }
        result = check_negative_news(positive_news)
        assert result is None

    def test_neutral_news_no_alert(self):
        """Test that neutral news doesn't trigger alert."""
        neutral_news = {
            "sentiment": "neutral",
            "sentiment_score": 0.0,
        }
        result = check_negative_news(neutral_news)
        assert result is None

    def test_high_impact_negative_news(self):
        """Test high impact negative news."""
        high_impact_news = {
            "sentiment": "negative",
            "sentiment_score": -0.9,
            "impact_level": "critical",
            "keywords": ["造假", "立案", "退市"],
        }
        result = check_negative_news(high_impact_news)
        assert result is not None
        assert result["risk_score"] >= 0.7

    def test_missing_news_data(self):
        """Test handling missing news data."""
        result = check_negative_news(None)
        assert result is None


# =============================================================================
# Tests for check_indicator_reversal (Task 70)
# =============================================================================

class TestCheckIndicatorReversal:
    """Tests for technical indicator reversal detection."""

    def test_macd_death_cross_detection(self, mock_indicator_data):
        """Test detecting MACD death cross."""
        result = check_indicator_reversal(mock_indicator_data, "MACD")
        assert result is not None
        assert result["alert_type"] == "indicator_reversal"
        assert "MACD" in result["details"]["indicator"]

    def test_rsi_reversal_from_overbought(self, mock_indicator_data):
        """Test detecting RSI reversal from overbought."""
        result = check_indicator_reversal(mock_indicator_data, "RSI")
        assert result is not None
        assert "RSI" in result["details"]["indicator"]

    def test_kdj_reversal_detection(self):
        """Test detecting KDJ reversal."""
        kdj_data = {
            "K": 20,
            "D": 25,
            "J": 10,
            "K_prev": 80,
            "D_prev": 75,
        }
        result = check_indicator_reversal(kdj_data, "KDJ")
        assert result is not None

    def test_no_reversal_when_stable(self):
        """Test no alert when indicators are stable."""
        stable_data = {
            "MACD_DIF": 0.1,
            "MACD_DEA": 0.05,
            "MACD_hist": 0.05,  # Positive and stable
            "RSI14": 55,  # Neutral
            "RSI_prev": 55,
        }
        result = check_indicator_reversal(stable_data, "all")
        assert result is None or result["risk_score"] < 0.2

    def test_multiple_indicator_reversals(self, mock_indicator_data):
        """Test detecting multiple indicator reversals."""
        result = check_indicator_reversal(mock_indicator_data, "all")
        assert result is not None
        # Should have multiple reversal signals
        if result:
            assert len(result["details"]["reversals"]) >= 1

    def test_missing_indicator_data(self):
        """Test handling missing indicator data."""
        incomplete_data = {"MACD_DIF": 0.1}
        result = check_indicator_reversal(incomplete_data, "MACD")
        assert result is None


# =============================================================================
# Tests for check_sector_weakness (Task 71)
# =============================================================================

class TestCheckSectorWeakness:
    """Tests for sector weakness monitoring."""

    def test_sector_weakness_detection(self, mock_sector_data):
        """Test detecting sector weakness (>3% decline)."""
        result = check_sector_weakness(mock_sector_data)
        assert result is not None
        assert result["alert_type"] == "sector_weakness"
        assert result["risk_score"] >= 0.3

    def test_normal_sector_no_alert(self):
        """Test that normal sector movement doesn't trigger alert."""
        normal_sector = {
            "sector_name": "白酒",
            "change_pct": -1.5,  # Normal decline
        }
        result = check_sector_weakness(normal_sector)
        assert result is None

    def test_strong_sector_no_alert(self):
        """Test that strong sector doesn't trigger alert."""
        strong_sector = {
            "sector_name": "白酒",
            "change_pct": 3.0,  # Sector up
        }
        result = check_sector_weakness(strong_sector)
        assert result is None

    def test_severe_sector_weakness(self):
        """Test severe sector weakness (>5% decline)."""
        severe_sector = {
            "sector_name": "半导体",
            "change_pct": -6.0,
        }
        result = check_sector_weakness(severe_sector)
        assert result is not None
        assert result["risk_score"] >= 0.5

    def test_multiple_sectors_analysis(self):
        """Test analyzing multiple sectors."""
        sectors = [
            {"sector_name": "白酒", "change_pct": -3.5},
            {"sector_name": "医药", "change_pct": -2.0},
            {"sector_name": "半导体", "change_pct": -5.0},
        ]
        results = [check_sector_weakness(s) for s in sectors]
        # Should detect weakness in 白酒 and 半导体
        alerts = [r for r in results if r is not None]
        assert len(alerts) >= 2


# =============================================================================
# Tests for calculate_composite_risk_score (Task 73)
# =============================================================================

class TestCalculateCompositeRiskScore:
    """Tests for composite risk score calculation."""

    def test_composite_score_calculation(self):
        """Test calculating composite risk score from multiple factors."""
        factors = {
            "price_abnormal": 0.8,
            "limit_down": 0.9,
            "volume_surge": 0.4,
            "negative_news": 0.5,
            "indicator_reversal": 0.3,
        }
        score = calculate_composite_risk_score(factors)
        assert 0 <= score <= 1
        assert score > 0.5  # Should be high given the factors

    def test_composite_score_weights(self):
        """Test that weights are applied correctly."""
        # Price abnormal should have highest weight (30%)
        factors = {
            "price_abnormal": 1.0,
            "limit_down": 0.0,
            "volume_surge": 0.0,
            "negative_news": 0.0,
            "indicator_reversal": 0.0,
        }
        score = calculate_composite_risk_score(factors)
        # Expected: 1.0 * 0.30 = 0.30
        assert 0.25 <= score <= 0.35

    def test_composite_score_no_factors(self):
        """Test composite score with no risk factors."""
        factors = {}
        score = calculate_composite_risk_score(factors)
        assert score == 0.0

    def test_composite_score_single_factor(self):
        """Test composite score with single factor."""
        factors = {"limit_down": 0.8}
        score = calculate_composite_risk_score(factors)
        # Expected: 0.8 * 0.25 = 0.20
        assert 0.15 <= score <= 0.25

    def test_all_factors_max_score(self):
        """Test composite score with all factors at maximum."""
        factors = {
            "price_abnormal": 1.0,
            "limit_down": 1.0,
            "volume_surge": 1.0,
            "negative_news": 1.0,
            "indicator_reversal": 1.0,
        }
        score = calculate_composite_risk_score(factors)
        # Should be close to 1.0 (weighted sum)
        assert score >= 0.9


# =============================================================================
# Tests for classify_risk_level (Task 74)
# =============================================================================

class TestClassifyRiskLevel:
    """Tests for risk level classification."""

    def test_low_risk_classification(self):
        """Test classifying low risk."""
        level = classify_risk_level(0.2)
        assert level == RiskLevel.LOW

    def test_medium_risk_classification(self):
        """Test classifying medium risk."""
        level = classify_risk_level(0.5)
        assert level == RiskLevel.MEDIUM

    def test_high_risk_classification(self):
        """Test classifying high risk."""
        level = classify_risk_level(0.75)
        assert level == RiskLevel.HIGH

    def test_critical_risk_classification(self):
        """Test classifying critical risk."""
        level = classify_risk_level(0.95)
        assert level == RiskLevel.CRITICAL

    def test_boundary_conditions(self):
        """Test boundary conditions for classification."""
        # Low/Medium boundary at 0.3
        assert classify_risk_level(0.29) == RiskLevel.LOW
        assert classify_risk_level(0.30) == RiskLevel.MEDIUM

        # Medium/High boundary at 0.6
        assert classify_risk_level(0.59) == RiskLevel.MEDIUM
        assert classify_risk_level(0.60) == RiskLevel.HIGH

        # High/Critical boundary at 0.85
        assert classify_risk_level(0.84) == RiskLevel.HIGH
        assert classify_risk_level(0.85) == RiskLevel.CRITICAL


# =============================================================================
# Tests for RiskAlertManager (Task 72, 75, 76)
# =============================================================================

class TestRiskAlertManager:
    """Tests for RiskAlertManager class."""

    def test_manager_initialization(self, risk_manager):
        """Test RiskAlertManager initialization."""
        assert risk_manager is not None
        assert hasattr(risk_manager, 'check_all_risks')
        assert hasattr(risk_manager, 'generate_alert')

    def test_check_all_risks(self, risk_manager, mock_stock_data_negative, mock_news_data, mock_indicator_data):
        """Test checking all risk factors."""
        alert = risk_manager.check_all_risks(
            mock_stock_data_negative,
            StockType.MAIN_BOARD,
            news_data=mock_news_data,
            indicator_data=mock_indicator_data
        )
        assert alert is not None
        assert isinstance(alert, RiskAlert)
        assert alert.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]

    def test_generate_alert(self, risk_manager, mock_stock_data_negative):
        """Test generating alert from risk factors."""
        factors = {
            "price_abnormal": 0.8,
            "limit_down": 0.9,
            "volume_surge": 0.4,
        }
        alert = risk_manager.generate_alert(
            stock_code="600519",
            factors=factors,
            stock_type=StockType.MAIN_BOARD
        )
        assert alert is not None
        assert alert.stock_code == "600519"
        assert alert.risk_score >= 0.5

    def test_save_alert_history(self, risk_manager):
        """Test saving alert to history."""
        alert = RiskAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level=RiskLevel.HIGH,
            risk_score=0.85,
            message="Stock at limit down",
            timestamp=datetime.now(),
            details={}
        )
        risk_manager.save_alert_history(alert)
        # Check that alert is stored
        history = risk_manager.get_alert_history("600519")
        assert len(history) >= 1
        assert history[0].stock_code == "600519"

    def test_get_alert_history(self, risk_manager):
        """Test retrieving alert history."""
        # Save multiple alerts
        for i in range(3):
            alert = RiskAlert(
                stock_code="600519",
                alert_type=f"test_{i}",
                risk_level=RiskLevel.MEDIUM,
                risk_score=0.5,
                message=f"Test alert {i}",
                timestamp=datetime.now(),
                details={}
            )
            risk_manager.save_alert_history(alert)

        history = risk_manager.get_alert_history("600519")
        assert len(history) == 3

    def test_clear_alert_history(self, risk_manager):
        """Test clearing alert history."""
        # Save an alert
        alert = RiskAlert(
            stock_code="600519",
            alert_type="test",
            risk_level=RiskLevel.LOW,
            risk_score=0.2,
            message="Test",
            timestamp=datetime.now(),
            details={}
        )
        risk_manager.save_alert_history(alert)

        # Clear history
        risk_manager.clear_alert_history("600519")
        history = risk_manager.get_alert_history("600519")
        assert len(history) == 0

    def test_trigger_push_notification(self, risk_manager):
        """Test triggering push notification."""
        alert = RiskAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level=RiskLevel.CRITICAL,
            risk_score=0.95,
            message="股票跌停预警",
            timestamp=datetime.now(),
            details={"change_pct": -10.0}
        )

        # Enable push notifications for the test
        risk_manager._push_enabled = True
        with patch.object(risk_manager, '_send_push_notification', return_value=True) as mock_push:
            result = risk_manager.trigger_push_notification(alert)
            mock_push.assert_called_once()
            assert result is True

    def test_push_notification_content(self, risk_manager):
        """Test push notification content formatting."""
        alert = RiskAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level=RiskLevel.HIGH,
            risk_score=0.85,
            message="股票跌停预警",
            timestamp=datetime.now(),
            details={"change_pct": -9.8}
        )

        content = risk_manager._format_push_content(alert)
        assert "600519" in content
        assert "跌停" in content or "HIGH" in content

    def test_check_risks_with_no_risks(self, risk_manager, mock_stock_data):
        """Test checking risks when no risks detected."""
        with patch.object(risk_manager, '_get_indicator_data', return_value=None):
            with patch.object(risk_manager, '_get_news_data', return_value=None):
                alert = risk_manager.check_all_risks(
                    mock_stock_data,
                    StockType.MAIN_BOARD
                )
                # Should return low risk or None
                assert alert is None or alert.risk_level == RiskLevel.LOW


# =============================================================================
# Integration Tests
# =============================================================================

class TestRiskAlertIntegration:
    """Integration tests for risk alert module."""

    def test_full_risk_analysis_workflow(self, risk_manager):
        """Test full risk analysis workflow."""
        stock_data = {
            "code": "600519",
            "name": "贵州茅台",
            "current_price": 1600.0,
            "prev_close": 1780.0,
            "change_pct": -10.11,
            "volume": 2000000,
            "avg_volume": 500000,
        }

        news_data = {
            "sentiment": "negative",
            "sentiment_score": -0.6,
        }

        indicator_data = {
            "MACD_DIF": -0.5,
            "MACD_DEA": 0.2,
            "MACD_hist": -0.7,
        }

        with patch.object(risk_manager, '_get_indicator_data', return_value=indicator_data):
            with patch.object(risk_manager, '_get_news_data', return_value=news_data):
                alert = risk_manager.check_all_risks(stock_data, StockType.MAIN_BOARD)

                assert alert is not None
                assert alert.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]

                # Save and retrieve
                risk_manager.save_alert_history(alert)
                history = risk_manager.get_alert_history("600519")
                assert len(history) >= 1

    def test_multiple_stocks_risk_analysis(self, risk_manager):
        """Test analyzing risks for multiple stocks."""
        stocks = [
            {"code": "600519", "change_pct": -10.0, "volume": 2000000, "avg_volume": 500000},
            {"code": "300750", "change_pct": -5.0, "volume": 1000000, "avg_volume": 800000},
            {"code": "688001", "change_pct": -3.0, "volume": 500000, "avg_volume": 600000},
        ]

        alerts = []
        for stock in stocks:
            stock_type = detect_stock_type(stock["code"])
            alert = risk_manager.check_all_risks(stock, stock_type)
            if alert:
                alerts.append(alert)

        # First stock should have highest risk
        assert len(alerts) >= 1
        if alerts:
            assert any(a.risk_level == RiskLevel.HIGH for a in alerts)