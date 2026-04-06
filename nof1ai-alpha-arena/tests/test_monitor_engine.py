"""
Unit tests for A-Stock Monitor Engine module.

Tests the AStockMonitorEngine class that extends BaseMonitorEngine:
- Trading calendar integration (_should_run)
- Trading hours detection including auction phase
- Monitoring cycle steps (quotes, klines, indicators, news, LLM, alerts, state)
- Graceful failure handling
- State management (AStockState)
- Manual refresh trigger
- Alert triggering coordination
- Start/stop controls
- Activity logging

Author: Agent-Engine
"""

import pytest
import asyncio
from datetime import datetime, date, time, timedelta
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional

# Import the modules to test
from src.core.base_monitor import BaseMonitorEngine, MonitorState


# =============================================================================
# Mock Classes and Fixtures
# =============================================================================

@pytest.fixture
def mock_data_source():
    """Create mock AStockDataSource."""
    mock = AsyncMock()
    mock.get_realtime_quote = AsyncMock(return_value={
        "code": "600519",
        "name": "贵州茅台",
        "current_price": 1800.0,
        "change_pct": 1.5,
        "volume": 1000000,
        "avg_volume": 800000,
    })
    mock.get_batch_quotes = AsyncMock(return_value={
        "600519": {"code": "600519", "name": "贵州茅台", "current_price": 1800.0, "change_pct": 1.5},
        "000001": {"code": "000001", "name": "平安银行", "current_price": 10.0, "change_pct": -0.5},
    })
    mock.get_kline_data = AsyncMock(return_value=None)
    mock.get_index_data = AsyncMock(return_value={
        "sh000001": {"name": "上证指数", "current_value": 3200.0, "change_pct": 0.5},
    })
    mock.get_sector_data = AsyncMock(return_value=[
        {"sector_name": "白酒", "change_pct": 2.0},
    ])
    return mock


@pytest.fixture
def mock_calendar():
    """Create mock TradingCalendar."""
    mock = MagicMock()
    mock.is_trading_day = Mock(return_value=True)
    mock.get_next_trading_day = Mock(return_value=date(2024, 1, 2))
    return mock


@pytest.fixture
def mock_risk_alert_manager():
    """Create mock RiskAlertManager."""
    mock = MagicMock()
    mock.check_all_risks = Mock(return_value=None)  # No alert by default
    mock.save_alert_history = Mock()
    mock.trigger_push_notification = Mock(return_value=False)
    return mock


@pytest.fixture
def mock_llm_analyzer():
    """Create mock LLM analyzer function."""
    async def analyze(context: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "reasoning": "市场整体向好，白酒板块表现强势...",
            "analysis_result": {
                "trend": "上涨",
                "strength": "强",
                "risk_level": "低",
                "key_factors": ["板块强势", "成交量放大"],
                "suggestion": "持有",
            }
        }
    return analyze


@pytest.fixture
def mock_news_fetcher():
    """Create mock news fetcher."""
    mock = AsyncMock()
    mock.fetch_stock_news = AsyncMock(return_value=[
        {"title": "茅台业绩预告", "sentiment": "positive", "impact_level": "high"},
    ])
    return mock


@pytest.fixture
def watchlist():
    """Sample watchlist for testing."""
    return ["600519", "000001", "300750"]


# =============================================================================
# Test AStockState
# =============================================================================

class TestAStockState:
    """Test AStockState dataclass."""

    def test_astock_state_default_values(self):
        """Test default values of AStockState."""
        from src.backend.astock.monitor_engine import AStockState

        state = AStockState()

        assert state.is_running == False
        assert state.watchlist == []
        assert state.quotes == {}
        assert state.indicators == {}
        assert state.alerts == []
        assert state.last_analysis is None

    def test_astock_state_with_values(self):
        """Test AStockState with initial values."""
        from src.backend.astock.monitor_engine import AStockState

        state = AStockState(
            is_running=True,
            watchlist=["600519", "000001"],
            quotes={"600519": {"current_price": 1800.0}},
            indicators={"600519": {"RSI14": 65.0}},
            alerts=[{"stock_code": "600519", "risk_level": "high"}],
            last_analysis={"trend": "上涨"},
        )

        assert state.is_running == True
        assert len(state.watchlist) == 2
        assert "600519" in state.quotes
        assert "600519" in state.indicators
        assert len(state.alerts) == 1
        assert state.last_analysis is not None


# =============================================================================
# Test AStockMonitorEngine - Basic Structure
# =============================================================================

class TestAStockMonitorEngineInit:
    """Test AStockMonitorEngine initialization."""

    def test_init_default(self):
        """Test default initialization."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        assert engine.is_running == False
        assert engine.state is not None
        assert isinstance(engine.state.watchlist, list)

    def test_init_with_watchlist(self, watchlist):
        """Test initialization with watchlist."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        assert engine.state.watchlist == watchlist

    def test_init_with_callbacks(self):
        """Test initialization with callbacks."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        on_state_update = Mock()
        on_error = Mock()

        engine = AStockMonitorEngine(
            on_state_update=on_state_update,
            on_error=on_error,
        )

        assert engine.on_state_update == on_state_update
        assert engine.on_error == on_error

    def test_init_with_config(self):
        """Test initialization with configuration."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(
            interval_seconds=60,  # 1 minute interval
        )

        assert engine._interval_seconds == 60


# =============================================================================
# Test _should_run - Trading Calendar Integration
# =============================================================================

class TestShouldRun:
    """Test _should_run method for trading calendar integration."""

    def test_should_run_on_trading_day_trading_hours(self):
        """Test _should_run returns True on trading day during trading hours."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # Mock trading day and trading hours
        engine._calendar.is_trading_day = Mock(return_value=True)

        # 10:30 AM is within trading hours - mock _is_trading_hours to return True
        engine._is_trading_hours = Mock(return_value=True)

        result = engine._should_run()
        assert result == True

    def test_should_run_false_on_weekend(self):
        """Test _should_run returns False on weekend."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # Saturday
        engine._calendar.is_trading_day = Mock(return_value=False)
        result = engine._should_run()
        assert result == False

    def test_should_run_false_on_holiday(self):
        """Test _should_run returns False on holiday."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # Holiday (not a trading day)
        engine._calendar.is_trading_day = Mock(return_value=False)
        result = engine._should_run()
        assert result == False

    def test_should_run_false_after_market_close(self):
        """Test _should_run returns False after 15:30."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # After market close (16:00) - trading day but not trading hours
        engine._calendar.is_trading_day = Mock(return_value=True)
        engine._is_trading_hours = Mock(return_value=False)

        result = engine._should_run()
        assert result == False


# =============================================================================
# Test _is_trading_hours
# =============================================================================

class TestIsTradingHours:
    """Test _is_trading_hours method."""

    def test_is_trading_hours_call_auction(self):
        """Test call auction phase (9:15-9:25) is detected."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # 9:20 should be in call auction
        test_time = time(9, 20)
        result = engine._is_trading_hours(test_time)
        assert result == True

    def test_is_trading_hours_morning_session(self):
        """Test morning session (9:30-11:30) is detected."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # 10:30 AM
        test_time = time(10, 30)
        result = engine._is_trading_hours(test_time)
        assert result == True

    def test_is_trading_hours_lunch_break_false(self):
        """Test lunch break (11:30-13:00) is not trading hours."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # 12:00 (lunch break)
        test_time = time(12, 0)
        result = engine._is_trading_hours(test_time)
        assert result == False

    def test_is_trading_hours_afternoon_session(self):
        """Test afternoon session (13:00-15:00) is detected."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # 14:00
        test_time = time(14, 0)
        result = engine._is_trading_hours(test_time)
        assert result == True

    def test_is_trading_hours_after_hours_gem_star(self):
        """Test after-hours (15:05-15:30) for GEM/STAR stocks."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # 15:15 - after-hours for GEM/STAR
        test_time = time(15, 15)

        # Default (main board) should be False
        result = engine._is_trading_hours(test_time, stock_type="main")
        assert result == False

        # GEM should be True
        result = engine._is_trading_hours(test_time, stock_type="gem")
        assert result == True

        # STAR should be True
        result = engine._is_trading_hours(test_time, stock_type="star")
        assert result == True

    def test_is_trading_hours_pre_market_false(self):
        """Test pre-market (before 9:15) is not trading hours."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine()

        # 9:00 AM (before call auction)
        test_time = time(9, 0)
        result = engine._is_trading_hours(test_time)
        assert result == False


# =============================================================================
# Test Monitoring Cycle Steps
# =============================================================================

class TestMonitoringCycleSteps:
    """Test individual monitoring cycle steps."""

    @pytest.mark.asyncio
    async def test_fetch_quotes(self, mock_data_source, watchlist):
        """Test _fetch_quotes step."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._data_source = mock_data_source

        quotes = await engine._fetch_quotes()

        assert quotes is not None
        assert len(quotes) > 0
        assert "600519" in quotes

    @pytest.mark.asyncio
    async def test_fetch_klines(self, mock_data_source, watchlist):
        """Test _fetch_klines step."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._data_source = mock_data_source

        # Mock DataFrame for klines
        import pandas as pd
        mock_df = pd.DataFrame({
            'date': ['2024-01-01', '2024-01-02'],
            'open': [100.0, 101.0],
            'close': [101.0, 102.0],
            'high': [102.0, 103.0],
            'low': [99.0, 100.0],
            'volume': [1000, 1100],
        })
        mock_data_source.get_kline_data = AsyncMock(return_value=mock_df)

        klines = await engine._fetch_klines()

        assert klines is not None
        assert len(klines) > 0

    @pytest.mark.asyncio
    async def test_calculate_indicators(self, mock_data_source, watchlist):
        """Test _calculate_indicators step."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Mock klines data
        import pandas as pd
        mock_klines = {
            "600519": pd.DataFrame({
                'open': [100.0, 101.0, 102.0, 103.0, 104.0] * 10,
                'close': [101.0, 102.0, 103.0, 104.0, 105.0] * 10,
                'high': [102.0, 103.0, 104.0, 105.0, 106.0] * 10,
                'low': [99.0, 100.0, 101.0, 102.0, 103.0] * 10,
                'volume': [1000, 1100, 1200, 1300, 1400] * 10,
            })
        }

        indicators = await engine._calculate_indicators(mock_klines)

        assert indicators is not None
        assert len(indicators) > 0

    @pytest.mark.asyncio
    async def test_fetch_news(self, mock_news_fetcher, watchlist):
        """Test _fetch_news step."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._news_fetcher = mock_news_fetcher

        news = await engine._fetch_news()

        # Should return news dict for each stock
        assert news is not None

    @pytest.mark.asyncio
    async def test_run_llm_analysis(self, mock_llm_analyzer, watchlist):
        """Test _run_llm_analysis step."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._llm_analyzer = mock_llm_analyzer

        # Mock context data
        context = {
            "quotes": {"600519": {"current_price": 1800.0}},
            "indicators": {"600519": {"RSI14": 65.0}},
            "news": {"600519": []},
        }

        analysis = await engine._run_llm_analysis(context)

        assert analysis is not None
        assert "reasoning" in analysis or "analysis_result" in analysis

    @pytest.mark.asyncio
    async def test_check_risk_alerts(self, mock_risk_alert_manager, watchlist):
        """Test _check_risk_alerts step."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._risk_alert_manager = mock_risk_alert_manager

        # Mock quotes with risk
        quotes = {"600519": {"change_pct": -9.5, "name": "贵州茅台", "code": "600519"}}
        indicators = {"600519": {"RSI14": 65.0}}
        news = {}

        alerts = await engine._check_risk_alerts(quotes, indicators, news)

        # Should return list of alerts (empty or with alerts)
        assert alerts is not None
        assert isinstance(alerts, list)

    @pytest.mark.asyncio
    async def test_update_state(self, watchlist):
        """Test _update_state step."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Mock cycle results
        quotes = {"600519": {"current_price": 1800.0}}
        indicators = {"600519": {"RSI14": 65.0}}
        alerts = []
        analysis = {"trend": "上涨"}

        engine._update_state(quotes, indicators, alerts, analysis)

        assert engine.state.quotes == quotes
        assert engine.state.indicators == indicators
        assert engine.state.alerts == alerts
        assert engine.state.last_analysis == analysis


# =============================================================================
# Test Parallel Data Fetching
# =============================================================================

class TestParallelFetch:
    """Test _parallel_fetch for concurrent data retrieval."""

    @pytest.mark.asyncio
    async def test_parallel_fetch_multiple_stocks(self, mock_data_source, watchlist):
        """Test parallel fetching of data for multiple stocks."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._data_source = mock_data_source

        # Test that parallel fetch completes within reasonable time
        start_time = datetime.now()

        quotes = await engine._parallel_fetch_quotes()

        elapsed = (datetime.now() - start_time).total_seconds()

        # Should complete within 30 seconds for 10 stocks (spec requirement)
        assert elapsed < 30.0
        assert len(quotes) >= 2


# =============================================================================
# Test Graceful Failure Handling
# =============================================================================

class TestGracefulFailureHandling:
    """Test _handle_graceful_failure for component failure handling."""

    @pytest.mark.asyncio
    async def test_handle_news_fetch_failure(self, mock_data_source, watchlist):
        """Test graceful handling of news fetch failure."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._data_source = mock_data_source

        # Mock news fetcher that fails
        engine._news_fetcher = AsyncMock()
        engine._news_fetcher.fetch_stock_news = AsyncMock(side_effect=Exception("News API error"))

        # Run cycle - should continue despite news failure
        result = await engine._handle_graceful_failure(
            component="news",
            error=Exception("News API error"),
            fallback_value={}
        )

        assert result is not None  # Should return fallback

    def test_log_partial_failure(self, watchlist):
        """Test logging of partial failures."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Log partial failure
        engine._log_activity(
            "cycle_partial",
            details={"failed_components": ["news"], "successful": ["quotes", "indicators"]}
        )

        # Should not raise exception
        assert engine.state.error is None


# =============================================================================
# Test Manual Refresh
# =============================================================================

class TestManualRefresh:
    """Test trigger_manual_refresh for manual refresh support."""

    @pytest.mark.asyncio
    async def test_trigger_manual_refresh(self, mock_data_source, watchlist):
        """Test manual refresh triggers immediate cycle."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._data_source = mock_data_source

        # Start engine (but it won't run due to non-trading time in mock)
        await engine.start()

        # Trigger manual refresh
        result = await engine.trigger_manual_refresh()

        # Should have run one cycle
        assert result is not None

    @pytest.mark.asyncio
    async def test_manual_refresh_updates_state(self, mock_data_source, watchlist):
        """Test manual refresh updates state."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        on_state_update = Mock()
        engine = AStockMonitorEngine(
            watchlist=watchlist,
            on_state_update=on_state_update,
        )
        engine._data_source = mock_data_source

        # Trigger manual refresh
        await engine.trigger_manual_refresh()

        # State should have been updated
        assert on_state_update.called or engine.state.last_update != ""


# =============================================================================
# Test Alert Triggering Coordination
# =============================================================================

class TestAlertTriggering:
    """Test _trigger_alert for alert triggering coordination."""

    @pytest.mark.asyncio
    async def test_trigger_alert_on_high_risk(self, mock_risk_alert_manager, watchlist):
        """Test alert triggering on high-risk analysis."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine
        from src.backend.astock.risk_alert import RiskLevel, RiskAlert

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._risk_alert_manager = mock_risk_alert_manager

        # Create high-risk alert
        alert = RiskAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level=RiskLevel.HIGH,
            risk_score=0.85,
            message="接近跌停",
            timestamp=datetime.now(),
        )

        # Trigger alert
        await engine._trigger_alert(alert)

        # Alert manager should have been called for push notification
        assert mock_risk_alert_manager.trigger_push_notification.called

    @pytest.mark.asyncio
    async def test_trigger_push_for_high_risk(self, mock_risk_alert_manager, watchlist):
        """Test push notification for high-risk alerts."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine
        from src.backend.astock.risk_alert import RiskLevel, RiskAlert

        mock_risk_alert_manager.trigger_push_notification = Mock(return_value=True)

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._risk_alert_manager = mock_risk_alert_manager

        # Create critical alert
        alert = RiskAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level=RiskLevel.CRITICAL,
            risk_score=0.95,
            message="跌停",
            timestamp=datetime.now(),
        )

        # Trigger alert
        await engine._trigger_alert(alert)

        # Push should have been triggered for critical alert
        assert mock_risk_alert_manager.trigger_push_notification.called


# =============================================================================
# Test Report Data Provision
# =============================================================================

class TestReportData:
    """Test _provide_report_data for report module coordination."""

    def test_provide_report_data(self, watchlist):
        """Test providing data for daily report."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Set state data
        engine.state.quotes = {"600519": {"current_price": 1800.0}}
        engine.state.alerts = [{"stock_code": "600519", "risk_level": "high"}]
        engine.state.last_analysis = {"trend": "上涨"}

        # Get report data
        report_data = engine._provide_report_data()

        assert report_data is not None
        assert "quotes" in report_data
        assert "alerts" in report_data
        assert "analysis" in report_data


# =============================================================================
# Test Start/Stop Controls
# =============================================================================

class TestStartStopControls:
    """Test start() and stop() methods."""

    @pytest.mark.asyncio
    async def test_start_sets_running_flag(self, watchlist):
        """Test start() sets is_running flag."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        await engine.start()

        assert engine.is_running == True
        assert engine.state.is_running == True

    @pytest.mark.asyncio
    async def test_stop_clears_running_flag(self, watchlist):
        """Test stop() clears is_running flag."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        await engine.start()
        await engine.stop()

        assert engine.is_running == False
        assert engine.state.is_running == False

    @pytest.mark.asyncio
    async def test_stop_preserves_state(self, watchlist):
        """Test stop() preserves current state."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Set some state
        engine.state.quotes = {"600519": {"current_price": 1800.0}}

        await engine.start()
        await engine.stop()

        # State should still have the quotes
        assert engine.state.quotes == {"600519": {"current_price": 1800.0}}

    @pytest.mark.asyncio
    async def test_start_twice_warning(self, watchlist):
        """Test starting twice logs warning but doesn't fail."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        await engine.start()
        await engine.start()  # Second start

        # Should still be running
        assert engine.is_running == True


# =============================================================================
# Test Activity Logging
# =============================================================================

class TestActivityLogging:
    """Test _log_activity for monitoring activity logging."""

    def test_log_cycle_completion(self, watchlist):
        """Test logging cycle completion."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Log cycle completion
        engine._log_activity(
            "cycle_complete",
            details={
                "cycle_id": "cycle_001",
                "duration": 5.2,
                "stocks_processed": 3,
                "alerts_triggered": 0,
            }
        )

        # Should not raise exception
        assert True

    def test_log_error(self, watchlist):
        """Test logging errors."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Log error
        engine._log_activity(
            "error",
            details={
                "component": "data_source",
                "error": "API timeout",
            }
        )

        # Error should be in state
        assert engine.state.error is not None


# =============================================================================
# Test Complete Monitoring Cycle
# =============================================================================

class TestCompleteMonitoringCycle:
    """Test complete monitoring cycle integration."""

    @pytest.mark.asyncio
    async def test_complete_cycle_order(self, mock_data_source, mock_risk_alert_manager, watchlist):
        """Test monitoring cycle executes in correct order."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)
        engine._data_source = mock_data_source
        engine._risk_alert_manager = mock_risk_alert_manager

        # Mock klines
        import pandas as pd
        mock_df = pd.DataFrame({
            'open': [100.0] * 60,
            'close': [101.0] * 60,
            'high': [102.0] * 60,
            'low': [99.0] * 60,
            'volume': [1000] * 60,
        })
        mock_data_source.get_kline_data = AsyncMock(return_value=mock_df)

        # Mock trading time
        with patch.object(engine._calendar, 'is_trading_day', return_value=True):
            with patch.object(engine, '_is_trading_hours', return_value=True):
                # Run one cycle
                result = await engine._run_single_cycle()

                # Should have executed all steps
                assert result is not None
                assert engine.state.quotes is not None


# =============================================================================
# Test State Snapshot
# =============================================================================

class TestStateSnapshot:
    """Test state snapshot for GUI."""

    def test_get_state_snapshot(self, watchlist):
        """Test getting state snapshot."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Set some state
        engine.state.quotes = {"600519": {"current_price": 1800.0}}
        engine.state.last_analysis = {"trend": "上涨"}

        snapshot = engine.get_state()

        assert snapshot.is_running == False
        assert "600519" in snapshot.quotes
        assert snapshot.last_analysis is not None

    def test_state_update_incremental(self, watchlist):
        """Test incremental state update."""
        from src.backend.astock.monitor_engine import AStockMonitorEngine

        engine = AStockMonitorEngine(watchlist=watchlist)

        # Initial state
        engine.state.quotes = {"600519": {"current_price": 1800.0}}

        # Update state incrementally
        engine._update_state(
            quotes={"000001": {"current_price": 10.0}},
            indicators={},
            alerts=[],
            analysis=None,
            merge=True
        )

        # Should have both stocks
        assert "600519" in engine.state.quotes
        assert "000001" in engine.state.quotes


# =============================================================================
# Run tests if executed directly
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])