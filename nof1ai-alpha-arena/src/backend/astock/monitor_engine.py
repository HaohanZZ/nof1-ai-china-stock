"""
A-Stock Monitor Engine Module.

This module provides the core monitoring engine for A-share market:
- Trading calendar integration (_should_run)
- Trading hours detection including auction phase (9:15-9:25, 9:30-11:30, 13:00-15:00, 15:05-15:30)
- Scheduled monitoring loop with configurable interval
- Parallel data fetching for multiple stocks (async)
- Monitoring cycle steps: quotes, klines, indicators, news, LLM, alerts, state
- Graceful failure handling for component failures
- State management (AStockState) for GUI updates
- Manual refresh trigger support
- Alert triggering coordination with risk-alert module
- Report data provision for report-generation module
- Start/stop controls
- Activity logging for all cycles

Design reference:
- openspec/changes/astock-llm-monitor/specs/astock-monitor-engine/spec.md
- openspec/changes/astock-llm-monitor/design.md D5

Author: Agent-Engine
"""

import asyncio
import logging
import uuid
from datetime import datetime, date, time, UTC
from dataclasses import dataclass, field
from typing import Optional, Callable, Dict, Any, List, Union

import pandas as pd

from src.core.base_monitor import BaseMonitorEngine, MonitorState
from src.backend.astock.calendar import TradingCalendar, is_trading_day, is_trading_hours
from src.backend.astock.data_source import AStockDataSource, get_data_source
from src.backend.astock.indicators import calculate_indicators, generate_indicator_summary
from src.backend.astock.risk_alert import RiskAlertManager, RiskAlert, RiskLevel, get_risk_manager


# =============================================================================
# AStockState - State Management for GUI
# =============================================================================

@dataclass
class AStockState(MonitorState):
    """
    A-Stock monitoring state for GUI updates.

    Extends base MonitorState with A-stock specific fields:
    - watchlist: List of monitored stock codes
    - quotes: Current quote data for each stock
    - indicators: Calculated indicators for each stock
    - alerts: Recent alerts triggered
    - last_analysis: Most recent LLM analysis results
    - cycle_count: Number of monitoring cycles completed
    - last_cycle_time: Timestamp of last completed cycle
    """
    watchlist: List[str] = field(default_factory=list)
    quotes: Dict[str, Dict] = field(default_factory=dict)
    indicators: Dict[str, Dict] = field(default_factory=dict)
    klines: Dict[str, pd.DataFrame] = field(default_factory=dict)
    news: Dict[str, List] = field(default_factory=dict)
    alerts: List[Dict] = field(default_factory=list)
    last_analysis: Optional[Dict] = None
    cycle_count: int = 0
    last_cycle_time: Optional[str] = None
    last_cycle_duration: Optional[float] = None
    failed_components: List[str] = field(default_factory=list)


# =============================================================================
# Trading Hours Configuration
# =============================================================================

CALL_AUCTION_START = time(9, 15)
CALL_AUCTION_END = time(9, 25)
MORNING_START = time(9, 30)
MORNING_END = time(11, 30)
AFTERNOON_START = time(13, 0)
AFTERNOON_END = time(15, 0)
AFTER_HOURS_START = time(15, 5)
AFTER_HOURS_END = time(15, 30)

# Default monitoring interval (5 minutes)
DEFAULT_INTERVAL_SECONDS = 300


# =============================================================================
# AStockMonitorEngine - Main Monitoring Engine
# =============================================================================

class AStockMonitorEngine(BaseMonitorEngine):
    """
    A-Stock Monitor Engine for comprehensive market monitoring.

    Features:
    - Trading calendar integration (trading day and hours detection)
    - Configurable monitoring interval (default: 5 minutes)
    - Parallel data fetching for efficient multi-stock monitoring
    - 7-step monitoring cycle: quotes, klines, indicators, news, LLM, alerts, state
    - Graceful failure handling with partial results
    - State management accessible to GUI
    - Manual refresh trigger support
    - Alert coordination with risk-alert module
    - Report data provision interface
    - Activity logging for debugging and audit
    """

    def __init__(
        self,
        watchlist: List[str] = None,
        interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
        on_state_update: Optional[Callable[[AStockState], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        on_alert: Optional[Callable[[RiskAlert], None]] = None,
        data_source: Optional[AStockDataSource] = None,
        calendar: Optional[TradingCalendar] = None,
        risk_manager: Optional[RiskAlertManager] = None,
        llm_analyzer: Optional[Callable] = None,
        news_fetcher: Optional[Any] = None,
    ):
        """
        Initialize A-Stock Monitor Engine.

        Args:
            watchlist: List of stock codes to monitor (e.g., ["600519", "000001"])
            interval_seconds: Monitoring interval in seconds (default: 300 = 5 minutes)
            on_state_update: Callback for state updates (for GUI)
            on_error: Callback for errors
            on_alert: Callback for alert triggering
            data_source: AStockDataSource instance (default: get_data_source())
            calendar: TradingCalendar instance (default: new instance)
            risk_manager: RiskAlertManager instance (default: get_risk_manager())
            llm_analyzer: LLM analysis function (async)
            news_fetcher: News fetcher instance (optional)
        """
        super().__init__(on_state_update=on_state_update, on_error=on_error)

        # Initialize state with AStockState
        self.state = AStockState(watchlist=watchlist or [])

        # Configuration
        self._interval_seconds = interval_seconds
        self._on_alert = on_alert

        # Initialize components
        self._data_source = data_source or get_data_source()
        self._calendar = calendar or TradingCalendar()
        self._risk_alert_manager = risk_manager or get_risk_manager()
        self._llm_analyzer = llm_analyzer
        self._news_fetcher = news_fetcher

        # Monitoring state
        self._cycle_id: Optional[str] = None
        self._last_cycle_start: Optional[datetime] = None
        self._pending_manual_refresh: bool = False

        # Logging
        self.logger = logging.getLogger(self.__class__.__name__)

    # =========================================================================
    # Trading Time Detection
    # =========================================================================

    def _should_run(self) -> bool:
        """
        Check if monitoring should run based on trading calendar.

        Checks:
        1. Is current day a trading day? (not weekend/holiday)
        2. Is current time within trading hours?

        Returns:
            True if monitoring should run, False otherwise
        """
        now = datetime.now()
        current_date = now.date()
        current_time = now.time()

        # Check if trading day
        if not self._calendar.is_trading_day(current_date):
            self.logger.debug(f"非交易日: {current_date}")
            return False

        # Check if trading hours (default stock_type for basic check)
        if not self._is_trading_hours(current_time):
            self.logger.debug(f"非交易时间: {current_time}")
            return False

        return True

    def _is_trading_hours(
        self,
        t: Union[time, datetime],
        stock_type: str = "main"
    ) -> bool:
        """
        Check if time is within trading hours.

        Trading hours for A-share market:
        - Call auction (集合竞价): 9:15-9:25
        - Break: 9:25-9:30 (not trading)
        - Morning continuous: 9:30-11:30
        - Lunch break: 11:30-13:00 (not trading)
        - Afternoon continuous: 13:00-15:00
        - After-hours (盘后固定价格): 15:05-15:30 (GEM/STAR only)

        Args:
            t: Time to check (time or datetime object)
            stock_type: Stock type for after-hours trading ('main', 'gem', 'star')

        Returns:
            True if within trading hours
        """
        if isinstance(t, datetime):
            t = t.time()

        # Call auction: 9:15-9:25
        if CALL_AUCTION_START <= t <= CALL_AUCTION_END:
            return True

        # Morning continuous trading: 9:30-11:30
        if MORNING_START <= t <= MORNING_END:
            return True

        # Afternoon continuous trading: 13:00-15:00
        if AFTERNOON_START <= t <= AFTERNOON_END:
            return True

        # After-hours trading: 15:05-15:30 (GEM/STAR only)
        if stock_type.lower() in ('gem', 'star'):
            if AFTER_HOURS_START <= t <= AFTER_HOURS_END:
                return True

        return False

    # =========================================================================
    # Main Monitoring Loop
    # =========================================================================

    async def _main_loop(self):
        """
        Main monitoring loop.

        Runs continuously while is_running is True:
        1. Check if should run (trading day and hours)
        2. Run monitoring cycle
        3. Wait for interval
        4. Repeat

        Handles:
        - Manual refresh triggers
        - Non-trading time waiting
        - Graceful error handling
        """
        while self.is_running:
            try:
                # Check for manual refresh request
                if self._pending_manual_refresh:
                    await self._run_single_cycle()
                    self._pending_manual_refresh = False
                    continue

                # Check if should run
                if not self._should_run():
                    # Wait until next trading time
                    await self._wait_for_trading_time()
                    continue

                # Run monitoring cycle
                await self._run_single_cycle()

                # Wait for interval
                await asyncio.sleep(self._interval_seconds)

            except asyncio.CancelledError:
                self.logger.info("Monitoring loop cancelled")
                break
            except Exception as e:
                self.logger.error(f"Error in monitoring loop: {e}")
                self._notify_error(str(e))
                # Wait before retrying
                await asyncio.sleep(self._interval_seconds)

    async def _wait_for_trading_time(self):
        """
        Wait until next trading time.

        Calculates wait time based on:
        - Current time vs next trading session start
        - Non-trading days
        """
        now = datetime.now()

        # If not trading day, wait until next trading day
        if not self._calendar.is_trading_day(now.date()):
            next_trading_day = self._calendar.get_next_trading_day(now.date())
            # Wait until 9:15 on next trading day
            next_trading_time = datetime.combine(next_trading_day, CALL_AUCTION_START)
            wait_seconds = (next_trading_time - now).total_seconds()

            self.logger.info(f"等待下一交易日: {next_trading_day}")
            self._log_activity("waiting_next_trading_day", details={"next_day": str(next_trading_day)})
        else:
            # Trading day but not trading hours - calculate wait time
            current_time = now.time()

            if current_time < CALL_AUCTION_START:
                # Before call auction - wait until 9:15
                wait_seconds = self._seconds_until_time(CALL_AUCTION_START)
            elif CALL_AUCTION_END < current_time < MORNING_START:
                # Call auction break - wait until 9:30
                wait_seconds = self._seconds_until_time(MORNING_START)
            elif MORNING_END < current_time < AFTERNOON_START:
                # Lunch break - wait until 13:00
                wait_seconds = self._seconds_until_time(AFTERNOON_START)
            elif AFTERNOON_END < current_time < AFTER_HOURS_START:
                # After-hours break - no monitoring for main board
                wait_seconds = self._interval_seconds
            else:
                # After market close - wait until next trading day
                next_trading_day = self._calendar.get_next_trading_day(now.date())
                next_trading_time = datetime.combine(next_trading_day, CALL_AUCTION_START)
                wait_seconds = (next_trading_time - now).total_seconds()

            self.logger.debug(f"等待交易时间: {wait_seconds}秒")

        # Cap wait time to reasonable maximum
        wait_seconds = min(wait_seconds, 3600)  # Max 1 hour wait
        await asyncio.sleep(wait_seconds)

    def _seconds_until_time(self, target_time: time) -> float:
        """Calculate seconds until target time today."""
        now = datetime.now()
        target_datetime = datetime.combine(now.date(), target_time)
        return (target_datetime - now).total_seconds()

    # =========================================================================
    # Monitoring Cycle Steps
    # =========================================================================

    async def _run_single_cycle(self) -> Dict[str, Any]:
        """
        Run a single monitoring cycle.

        Steps (in order):
        1. _fetch_quotes() - Get realtime quotes
        2. _fetch_klines() - Get K-line data
        3. _calculate_indicators() - Calculate technical indicators
        4. _fetch_news() - Get news/announcements
        5. _run_llm_analysis() - Run LLM analysis
        6. _check_risk_alerts() - Check for risk alerts
        7. _update_state() - Update state for GUI

        Returns:
            Dict with cycle results
        """
        self._cycle_id = str(uuid.uuid4())[:8]
        self._last_cycle_start = datetime.now()
        cycle_start = datetime.now()

        self.logger.info(f"开始监控周期: {self._cycle_id}")
        self._log_activity("cycle_start", details={"cycle_id": self._cycle_id})

        results = {
            "cycle_id": self._cycle_id,
            "quotes": {},
            "klines": {},
            "indicators": {},
            "news": {},
            "analysis": None,
            "alerts": [],
            "failed_components": [],
        }

        try:
            # Step 1: Fetch quotes (parallel)
            quotes = await self._fetch_quotes()
            results["quotes"] = quotes

            # Step 2: Fetch K-lines (parallel)
            klines = await self._fetch_klines()
            results["klines"] = klines

            # Step 3: Calculate indicators
            indicators = await self._calculate_indicators(klines)
            results["indicators"] = indicators

            # Step 4: Fetch news
            try:
                news = await self._fetch_news()
                results["news"] = news
            except Exception as e:
                self.logger.warning(f"新闻获取失败: {e}")
                results["failed_components"].append("news")
                results["news"] = {}

            # Step 5: Run LLM analysis
            try:
                analysis = await self._run_llm_analysis({
                    "quotes": quotes,
                    "indicators": indicators,
                    "news": news,
                })
                results["analysis"] = analysis
            except Exception as e:
                self.logger.warning(f"LLM分析失败: {e}")
                results["failed_components"].append("llm")
                results["analysis"] = None

            # Step 6: Check risk alerts
            alerts = await self._check_risk_alerts(quotes, indicators, news)
            results["alerts"] = alerts

            # Step 7: Update state
            self._update_state(
                quotes=quotes,
                indicators=indicators,
                alerts=alerts,
                analysis=results["analysis"],
                merge=False
            )

            # Calculate duration
            cycle_duration = (datetime.now() - cycle_start).total_seconds()

            # Log cycle completion
            self._log_activity("cycle_complete", details={
                "cycle_id": self._cycle_id,
                "duration": cycle_duration,
                "stocks_processed": len(quotes),
                "alerts_triggered": len(alerts),
                "failed_components": results["failed_components"],
            })

            self.state.cycle_count += 1
            self.state.last_cycle_time = datetime.now(UTC).isoformat()
            self.state.last_cycle_duration = cycle_duration
            self.state.failed_components = results["failed_components"]

            self._notify_state_update()

            return results

        except Exception as e:
            self.logger.error(f"监控周期失败: {e}")
            self._handle_graceful_failure("cycle", e, results)
            self._notify_error(str(e))
            return results

    # =========================================================================
    # Step 1: Fetch Quotes (Parallel)
    # =========================================================================

    async def _fetch_quotes(self) -> Dict[str, Dict]:
        """
        Fetch realtime quotes for all stocks in watchlist.

        Uses parallel fetching for efficiency.

        Returns:
            Dict mapping stock code to quote data
        """
        return await self._parallel_fetch_quotes()

    async def _parallel_fetch_quotes(self) -> Dict[str, Dict]:
        """
        Parallel fetch quotes for multiple stocks.

        Uses asyncio.gather for concurrent requests.

        Returns:
            Dict mapping stock code to quote data
        """
        watchlist = self.state.watchlist

        if not watchlist:
            return {}

        # Create tasks for parallel fetching
        tasks = []
        for code in watchlist:
            tasks.append(self._data_source.get_realtime_quote(code))

        # Execute parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results
        quotes = {}
        for i, result in enumerate(results):
            code = watchlist[i]
            if isinstance(result, Exception):
                self.logger.warning(f"获取 {code} 行情失败: {result}")
                quotes[code] = {"error": str(result)}
            elif result:
                quotes[code] = result

        return quotes

    # =========================================================================
    # Step 2: Fetch K-lines
    # =========================================================================

    async def _fetch_klines(self) -> Dict[str, pd.DataFrame]:
        """
        Fetch K-line data for all stocks in watchlist.

        Returns:
            Dict mapping stock code to DataFrame
        """
        watchlist = self.state.watchlist

        if not watchlist:
            return {}

        # Create tasks for parallel fetching
        tasks = []
        for code in watchlist:
            tasks.append(self._data_source.get_kline_data(code, interval="daily", period=60))

        # Execute parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Process results
        klines = {}
        for i, result in enumerate(results):
            code = watchlist[i]
            if isinstance(result, Exception):
                self.logger.warning(f"获取 {code} K线失败: {result}")
            elif result is not None and len(result) > 0:
                klines[code] = result

        return klines

    # =========================================================================
    # Step 3: Calculate Indicators
    # =========================================================================

    async def _calculate_indicators(
        self,
        klines: Dict[str, pd.DataFrame]
    ) -> Dict[str, Dict]:
        """
        Calculate technical indicators for all stocks.

        Args:
            klines: Dict mapping stock code to K-line DataFrame

        Returns:
            Dict mapping stock code to indicator summary
        """
        indicators = {}

        for code, df in klines.items():
            if df is None or len(df) == 0:
                continue

            try:
                # Calculate all indicators
                df_with_indicators = calculate_indicators(df)

                # Generate summary for LLM consumption
                summary = generate_indicator_summary(df_with_indicators)

                indicators[code] = summary

            except Exception as e:
                self.logger.warning(f"计算 {code} 指标失败: {e}")

        return indicators

    # =========================================================================
    # Step 4: Fetch News
    # =========================================================================

    async def _fetch_news(self) -> Dict[str, List]:
        """
        Fetch news/announcements for monitored stocks.

        Returns:
            Dict mapping stock code to news list
        """
        news = {}

        if self._news_fetcher is None:
            # No news fetcher configured
            return news

        watchlist = self.state.watchlist

        for code in watchlist:
            try:
                if hasattr(self._news_fetcher, 'fetch_stock_news'):
                    stock_news = await self._news_fetcher.fetch_stock_news(code)
                    news[code] = stock_news
            except Exception as e:
                self.logger.warning(f"获取 {code} 新闻失败: {e}")
                news[code] = []

        return news

    # =========================================================================
    # Step 5: Run LLM Analysis
    # =========================================================================

    async def _run_llm_analysis(
        self,
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Run LLM analysis on collected data.

        Args:
            context: Dict with quotes, indicators, news data

        Returns:
            Dict with analysis results (reasoning, analysis_result)
        """
        if self._llm_analyzer is None:
            # No LLM analyzer configured
            return {"reasoning": "LLM分析器未配置", "analysis_result": None}

        try:
            result = await self._llm_analyzer(context)
            return result
        except Exception as e:
            self.logger.error(f"LLM分析失败: {e}")
            return {"reasoning": f"分析失败: {e}", "analysis_result": None}

    # =========================================================================
    # Step 6: Check Risk Alerts
    # =========================================================================

    async def _check_risk_alerts(
        self,
        quotes: Dict[str, Dict],
        indicators: Dict[str, Dict],
        news: Dict[str, List]
    ) -> List[Dict]:
        """
        Check for risk alerts on all monitored stocks.

        Args:
            quotes: Quote data for each stock
            indicators: Indicator data for each stock
            news: News data for each stock

        Returns:
            List of alert dicts
        """
        alerts = []

        for code in self.state.watchlist:
            quote = quotes.get(code, {})
            indicator = indicators.get(code, {})
            stock_news = news.get(code, [])

            if "error" in quote:
                continue

            try:
                # Detect stock type
                from src.backend.astock.market_rules import detect_stock_type
                stock_type = detect_stock_type(code, quote.get("name"))

                # Prepare news data for risk check
                news_data = None
                if stock_news:
                    # Get most recent news sentiment
                    for item in stock_news:
                        if "sentiment" in item:
                            news_data = item
                            break

                # Check all risks
                alert = self._risk_alert_manager.check_all_risks(
                    stock_data=quote,
                    stock_type=stock_type,
                    news_data=news_data,
                    indicator_data=indicator,
                )

                if alert:
                    # Save alert history
                    self._risk_alert_manager.save_alert_history(alert)

                    # Trigger alert notification
                    await self._trigger_alert(alert)

                    alerts.append(alert.to_dict())

            except Exception as e:
                self.logger.warning(f"检查 {code} 风险失败: {e}")

        return alerts

    # =========================================================================
    # Step 7: Update State
    # =========================================================================

    def _update_state(
        self,
        quotes: Dict[str, Dict],
        indicators: Dict[str, Dict],
        alerts: List[Dict],
        analysis: Optional[Dict],
        merge: bool = False
    ):
        """
        Update monitoring state.

        Args:
            quotes: New quote data
            indicators: New indicator data
            alerts: New alerts
            analysis: New analysis result
            merge: Whether to merge with existing state (default: replace)
        """
        if merge:
            # Merge with existing state
            self.state.quotes.update(quotes)
            self.state.indicators.update(indicators)
            self.state.alerts.extend(alerts)
        else:
            # Replace state
            self.state.quotes = quotes
            self.state.indicators = indicators
            self.state.alerts = alerts

        self.state.last_analysis = analysis
        self.state.last_update = datetime.now(UTC).isoformat()

        # Keep only recent alerts (max 100)
        if len(self.state.alerts) > 100:
            self.state.alerts = self.state.alerts[-100:]

    # =========================================================================
    # Graceful Failure Handling
    # =========================================================================

    async def _handle_graceful_failure(
        self,
        component: str,
        error: Exception,
        fallback_value: Any = None
    ) -> Any:
        """
        Handle component failure gracefully.

        Args:
            component: Name of failed component
            error: The exception that occurred
            fallback_value: Value to return as fallback

        Returns:
            Fallback value
        """
        self.logger.warning(f"组件失败: {component}, 错误: {error}")

        # Log partial failure
        self.state.failed_components.append(component)
        self._log_activity("component_failure", details={
            "component": component,
            "error": str(error),
        })

        return fallback_value

    # =========================================================================
    # Manual Refresh
    # =========================================================================

    async def trigger_manual_refresh(self) -> Dict[str, Any]:
        """
        Trigger an immediate manual refresh cycle.

        Runs one monitoring cycle regardless of schedule or trading time.

        Returns:
            Dict with cycle results
        """
        self.logger.info("触发手动刷新")

        # If already running, set pending flag
        if self.is_running:
            self._pending_manual_refresh = True
            # Wait for cycle to complete
            await asyncio.sleep(1)  # Brief wait for cycle
            return {"status": "pending"}
        else:
            # Run cycle directly
            return await self._run_single_cycle()

    # =========================================================================
    # Alert Triggering
    # =========================================================================

    async def _trigger_alert(self, alert: RiskAlert):
        """
        Trigger alert notification.

        Args:
            alert: RiskAlert to trigger
        """
        self.logger.info(f"触发预警: {alert.stock_code} - {alert.alert_type}")

        # Log alert
        self._log_activity("alert_triggered", details={
            "stock_code": alert.stock_code,
            "alert_type": alert.alert_type,
            "risk_level": alert.risk_level.value,
            "risk_score": alert.risk_score,
        })

        # Call alert callback if configured
        if self._on_alert:
            try:
                self._on_alert(alert)
            except Exception as e:
                self.logger.error(f"预警回调失败: {e}")

        # Trigger push notification for high/critical alerts
        if alert.risk_level in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
            self._risk_alert_manager.trigger_push_notification(alert)

    # =========================================================================
    # Report Data Provision
    # =========================================================================

    def _provide_report_data(self) -> Dict[str, Any]:
        """
        Provide monitoring data for report generation.

        Returns:
            Dict with quotes, alerts, analysis data for report
        """
        return {
            "watchlist": self.state.watchlist,
            "quotes": self.state.quotes,
            "indicators": self.state.indicators,
            "alerts": self.state.alerts,
            "analysis": self.state.last_analysis,
            "cycle_count": self.state.cycle_count,
            "last_cycle_time": self.state.last_cycle_time,
            "last_cycle_duration": self.state.last_cycle_duration,
        }

    # =========================================================================
    # Activity Logging
    # =========================================================================

    def _log_activity(
        self,
        activity_type: str,
        details: Optional[Dict[str, Any]] = None
    ):
        """
        Log monitoring activity for debugging and audit.

        Args:
            activity_type: Type of activity (e.g., "cycle_start", "cycle_complete")
            details: Additional details about the activity
        """
        log_entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "activity_type": activity_type,
            "details": details or {},
        }

        # Log to logger
        if activity_type == "error":
            self.logger.error(f"{activity_type}: {details}")
            self.state.error = details.get("error") if details else None
        else:
            self.logger.info(f"{activity_type}: {details}")

    # =========================================================================
    # State Access
    # =========================================================================

    def get_state(self) -> AStockState:
        """
        Get current monitor state.

        Returns:
            AStockState instance with current monitoring state
        """
        return self.state

    # =========================================================================
    # Watchlist Management
    # =========================================================================

    def set_watchlist(self, watchlist: List[str]):
        """
        Set the watchlist for monitoring.

        Args:
            watchlist: List of stock codes to monitor
        """
        self.state.watchlist = watchlist
        self.logger.info(f"设置监控列表: {watchlist}")
        self._notify_state_update()

    def add_to_watchlist(self, stock_code: str):
        """
        Add a stock to the watchlist.

        Args:
            stock_code: Stock code to add
        """
        if stock_code not in self.state.watchlist:
            self.state.watchlist.append(stock_code)
            self.logger.info(f"添加监控股票: {stock_code}")
            self._notify_state_update()

    def remove_from_watchlist(self, stock_code: str):
        """
        Remove a stock from the watchlist.

        Args:
            stock_code: Stock code to remove
        """
        if stock_code in self.state.watchlist:
            self.state.watchlist.remove(stock_code)
            self.logger.info(f"移除监控股票: {stock_code}")
            self._notify_state_update()


# =============================================================================
# Module-level convenience functions
# =============================================================================

_default_engine: Optional[AStockMonitorEngine] = None


def get_monitor_engine() -> AStockMonitorEngine:
    """Get default monitor engine instance."""
    global _default_engine
    if _default_engine is None:
        _default_engine = AStockMonitorEngine()
    return _default_engine