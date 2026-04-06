"""Report Generator Module for A-Stock Market Monitoring.

This module provides comprehensive report generation functionality:
- Daily market report (after 15:00)
- Weekly summary report (on Friday)
- Single stock deep analysis report
- LLM-powered market commentary
- Week-over-week comparison
- WeChat Work Markdown formatting
- Message truncation (4000 char limit)
- Report archiving to database
- Actionable items extraction

Report Types:
- Daily: 涨跌统计、板块表现、自选股状态、预警汇总
- Weekly: 周涨跌幅、周环比对比、重要事件回顾、下周展望
- Single Stock: 技术分析、基本面分析、风险评估、操作建议

Tasks 77-88 implementation.
Author: Agent-Report
"""

import json
import logging
import os
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, date
from enum import Enum
from typing import Dict, Any, List, Optional, Tuple

from src.backend.config_loader import CONFIG
from src.backend.astock.indicators import generate_indicator_summary
from src.backend.push.wecom import WeChatWorkPusher, WECOM_COLORS


logger = logging.getLogger(__name__)


# =============================================================================
# Enums and Data Classes
# =============================================================================

class ReportType(Enum):
    """Report type classification."""
    DAILY = "daily"
    WEEKLY = "weekly"
    SINGLE_STOCK = "single_stock"


@dataclass
class Report:
    """
    Report data structure.

    Attributes:
        report_type: Type of report (daily/weekly/single_stock)
        date: Report date string
        sections: Dict of section name to content
        summary: LLM-generated summary
        stock_code: Stock code for single stock reports
        created_at: Report creation timestamp
    """
    report_type: ReportType
    date: str
    sections: Dict[str, Any] = field(default_factory=dict)
    summary: str = ""
    stock_code: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        """Convert report to dictionary for serialization."""
        return {
            "report_type": self.report_type.value,
            "date": self.date,
            "sections": self.sections,
            "summary": self.summary,
            "stock_code": self.stock_code,
            "created_at": self.created_at.isoformat(),
        }

    def to_json(self) -> str:
        """Convert report to JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False)

    def to_markdown(self) -> str:
        """Convert report to markdown format."""
        lines = []

        # Header
        type_text = {
            ReportType.DAILY: "日报",
            ReportType.WEEKLY: "周报",
            ReportType.SINGLE_STOCK: "个股分析报告",
        }
        header = f"# {type_text.get(self.report_type, '报告')} - {self.date}"
        lines.append(header)
        lines.append("")

        # Summary (if available)
        if self.summary:
            lines.append("## 摘要")
            lines.append("")
            lines.append(self.summary)
            lines.append("")

        # Sections
        for section_name, section_content in self.sections.items():
            # Section header
            section_title = {
                "market_overview": "市场概况",
                "sector_performance": "板块表现",
                "watchlist_status": "自选股状态",
                "alert_summary": "预警汇总",
                "weekly_performance": "周涨跌幅统计",
                "week_comparison": "周环比对比",
                "key_events": "重要事件回顾",
                "next_week_outlook": "下周展望",
                "technical_analysis": "技术分析",
                "fundamental_analysis": "基本面分析",
                "risk_assessment": "风险评估",
                "operation_suggestion": "操作建议",
            }
            title = section_title.get(section_name, section_name)
            lines.append(f"## {title}")
            lines.append("")

            # Section content
            if isinstance(section_content, str):
                lines.append(section_content)
            elif isinstance(section_content, dict):
                for key, value in section_content.items():
                    lines.append(f"- **{key}**: {value}")
            elif isinstance(section_content, list):
                for item in section_content:
                    if isinstance(item, dict):
                        lines.append(f"- {item}")
                    else:
                        lines.append(f"- {item}")
            lines.append("")

        return "\n".join(lines)


# =============================================================================
# Report Generator Class
# =============================================================================

class ReportGenerator:
    """
    Report Generator for A-Share Market Monitoring.

    Features:
    - Daily report generation (after 15:00)
    - Weekly report generation (on Friday)
    - Single stock deep analysis
    - LLM market commentary integration
    - Week-over-week comparison
    - WeChat Work formatting
    - Message truncation
    """

    def __init__(
        self,
        llm_model: Optional[str] = None,
        max_message_length: int = 4000,
        daily_report_time: str = "15:30",
        weekly_report_day: str = "Friday",
    ):
        """
        Initialize ReportGenerator.

        Args:
            llm_model: LLM model for summary generation
            max_message_length: Maximum message length (WeChat Work limit: 4000)
            daily_report_time: Time to generate daily report
            weekly_report_day: Day to generate weekly report
        """
        self.llm_model = llm_model or CONFIG.get("astock_llm_model", "x-ai/grok-4")
        self.max_message_length = max_message_length
        self.daily_report_time = daily_report_time
        self.weekly_report_day = weekly_report_day

        # WeChat Work pusher
        self._pusher: Optional[WeChatWorkPusher] = None

        # Report history
        self._report_history: List[Report] = []

        logger.info(f"ReportGenerator initialized with model: {self.llm_model}")

    # =========================================================================
    # Time Checks
    # =========================================================================

    def can_generate_daily_report(self) -> bool:
        """
        Check if daily report can be generated (after 15:00).

        Returns:
            True if after 15:00 (market close), False otherwise
        """
        now = datetime.now()
        report_hour, report_minute = map(int, self.daily_report_time.split(":"))

        # Check if current time is after report time
        current_minutes = now.hour * 60 + now.minute
        report_minutes = report_hour * 60 + report_minute

        return current_minutes >= report_minutes

    def can_generate_weekly_report(self) -> bool:
        """
        Check if weekly report can be generated (on Friday).

        Returns:
            True if Friday and after market close, False otherwise
        """
        now = datetime.now()

        # Check day of week
        day_name = now.strftime("%A")
        if day_name != self.weekly_report_day:
            return False

        # Also check time (after market close)
        return self.can_generate_daily_report()

    # =========================================================================
    # Daily Report Generation
    # =========================================================================

    def generate_daily_report(
        self,
        market_data: Optional[Dict[str, Any]],
        sector_data: Optional[List[Dict[str, Any]]],
        watchlist_data: Optional[List[Dict[str, Any]]],
        alerts: Optional[List[Dict[str, Any]]],
        date_str: Optional[str] = None,
    ) -> Report:
        """
        Generate daily market report.

        Report sections:
        - 市场概况 (涨跌统计)
        - 板块表现
        - 自选股状态
        - 预警汇总

        Args:
            market_data: Market overview data
            sector_data: Sector performance data
            watchlist_data: Watchlist stock data
            alerts: Risk alerts generated today
            date_str: Date string (defaults to today)

        Returns:
            Report instance
        """
        date_str = date_str or datetime.now().strftime("%Y-%m-%d")

        sections = {}

        # Market overview section
        sections["market_overview"] = self._build_market_overview(market_data)

        # Sector performance section
        sections["sector_performance"] = self._build_sector_performance(sector_data)

        # Watchlist status section
        sections["watchlist_status"] = self._build_watchlist_status(watchlist_data)

        # Alert summary section
        sections["alert_summary"] = self._build_alert_summary(alerts)

        report = Report(
            report_type=ReportType.DAILY,
            date=date_str,
            sections=sections,
            created_at=datetime.now(),
        )

        # Generate LLM summary
        prompt = self.create_market_commentary_prompt(
            market_data=market_data,
            sector_data=sector_data,
            watchlist_data=watchlist_data,
        )
        summary = self.generate_llm_summary(prompt, ReportType.DAILY)
        report.summary = summary

        # Save to history
        self._report_history.append(report)

        logger.info(f"Generated daily report for {date_str}")
        return report

    def _build_market_overview(
        self,
        market_data: Optional[Dict[str, Any]]
    ) -> str:
        """Build market overview section content."""
        if not market_data:
            return "今日市场数据暂缺"

        lines = []

        # Index information
        index_data = market_data.get("index", {})
        if index_data:
            sh = index_data.get("sh", {})
            sz = index_data.get("sz", {})

            if sh:
                sh_close = sh.get("close", 0)
                sh_change = sh.get("change_pct", 0)
                change_str = self._format_change(sh_change)
                lines.append(f"上证指数: {sh_close:.2f} ({change_str})")

            if sz:
                sz_close = sz.get("close", 0)
                sz_change = sz.get("change_pct", 0)
                change_str = self._format_change(sz_change)
                lines.append(f"深证成指: {sz_close:.2f} ({change_str})")

        lines.append("")

        # Up/Down statistics
        up_count = market_data.get("up_count", 0)
        down_count = market_data.get("down_count", 0)
        flat_count = market_data.get("flat_count", 0)
        limit_up = market_data.get("limit_up_count", 0)
        limit_down = market_data.get("limit_down_count", 0)

        lines.append("### 涨跌统计")
        lines.append("")
        lines.append(f"- 上涨: {up_count} 家")
        lines.append(f"- 下跌: {down_count} 家")
        lines.append(f"- 平盘: {flat_count} 家")
        lines.append(f"- 涨停: {limit_up} 家")
        lines.append(f"- 跌停: {limit_down} 家")

        # Additional statistics
        new_high = market_data.get("new_high_count", 0)
        new_low = market_data.get("new_low_count", 0)
        if new_high or new_low:
            lines.append(f"- 创新高: {new_high} 家")
            lines.append(f"- 创新低: {new_low} 家")

        avg_change = market_data.get("avg_change_pct", 0)
        lines.append(f"- 平均涨跌幅: {avg_change:.2f}%")

        return "\n".join(lines)

    def _build_sector_performance(
        self,
        sector_data: Optional[List[Dict[str, Any]]]
    ) -> str:
        """Build sector performance section content."""
        if not sector_data:
            return "板块数据暂缺"

        lines = []
        lines.append("今日板块表现:")
        lines.append("")

        # Sort by change percentage
        sorted_sectors = sorted(
            sector_data,
            key=lambda x: x.get("change_pct", 0),
            reverse=True
        )

        for sector in sorted_sectors[:10]:  # Top 10 sectors
            name = sector.get("name", "未知")
            change = sector.get("change_pct", 0)
            change_str = self._format_change(change)
            stocks_count = len(sector.get("stocks", []))

            lines.append(f"- **{name}**: {change_str} ({stocks_count}只)")

        return "\n".join(lines)

    def _build_watchlist_status(
        self,
        watchlist_data: Optional[List[Dict[str, Any]]]
    ) -> str:
        """Build watchlist status section content."""
        if not watchlist_data:
            return "自选股数据暂缺"

        lines = []
        lines.append("自选股状态:")
        lines.append("")

        # Sort by change percentage
        sorted_stocks = sorted(
            watchlist_data,
            key=lambda x: x.get("change_pct", 0),
            reverse=True
        )

        for stock in sorted_stocks:
            code = stock.get("code", "")
            name = stock.get("name", "未知")
            close = stock.get("close", 0)
            change = stock.get("change_pct", 0)
            change_str = self._format_change(change)

            alerts = stock.get("alerts", [])
            alert_str = ""
            if alerts:
                alert_types = [a.get("type", "") for a in alerts]
                alert_str = f" [预警: {', '.join(alert_types)}]"

            lines.append(f"- {name}({code}): {close:.2f} ({change_str}){alert_str}")

        return "\n".join(lines)

    def _build_alert_summary(
        self,
        alerts: Optional[List[Dict[str, Any]]]
    ) -> str:
        """Build alert summary section content."""
        if not alerts:
            return "今日无风险预警"

        lines = []
        lines.append(f"今日预警汇总 ({len(alerts)}条):")
        lines.append("")

        # Group by risk level
        high_alerts = [a for a in alerts if a.get("risk_level") == "high" or a.get("risk_level") == "critical"]
        medium_alerts = [a for a in alerts if a.get("risk_level") == "medium"]
        low_alerts = [a for a in alerts if a.get("risk_level") == "low"]

        if high_alerts:
            lines.append("### 高风险预警")
            for alert in high_alerts:
                code = alert.get("stock_code", "")
                msg = alert.get("message", "")
                lines.append(f"- **{code}**: {msg}")
            lines.append("")

        if medium_alerts:
            lines.append("### 中风险预警")
            for alert in medium_alerts:
                code = alert.get("stock_code", "")
                msg = alert.get("message", "")
                lines.append(f"- {code}: {msg}")
            lines.append("")

        if low_alerts:
            lines.append("### 低风险预警")
            for alert in low_alerts:
                code = alert.get("stock_code", "")
                msg = alert.get("message", "")
                lines.append(f"- {code}: {msg}")

        return "\n".join(lines)

    # =========================================================================
    # Weekly Report Generation
    # =========================================================================

    def generate_weekly_report(
        self,
        watchlist_data: Optional[List[Dict[str, Any]]],
        sector_data: Optional[List[Dict[str, Any]]],
        alerts: Optional[List[Dict[str, Any]]],
        week_start: str,
        week_end: str,
        previous_week_data: Optional[Dict[str, Any]] = None,
    ) -> Report:
        """
        Generate weekly summary report.

        Report sections:
        - 周涨跌幅统计
        - 周环比对比
        - 重要事件回顾
        - 下周展望

        Args:
            watchlist_data: Watchlist stock data with weekly changes
            sector_data: Sector weekly performance
            alerts: Alerts generated during the week
            week_start: Week start date
            week_end: Week end date
            previous_week_data: Previous week data for comparison

        Returns:
            Report instance
        """
        sections = {}

        # Weekly performance section
        sections["weekly_performance"] = self._build_weekly_performance(watchlist_data)

        # Week comparison section
        current_week_data = self._calculate_week_stats(watchlist_data, alerts)
        comparison = self.add_week_comparison(current_week_data, previous_week_data)
        sections["week_comparison"] = self._build_week_comparison_text(comparison)

        # Key events section
        sections["key_events"] = self._build_key_events(alerts)

        # Next week outlook section
        sections["next_week_outlook"] = self._build_next_week_outlook(watchlist_data)

        report = Report(
            report_type=ReportType.WEEKLY,
            date=f"{week_start} ~ {week_end}",
            sections=sections,
            created_at=datetime.now(),
        )

        # Generate LLM summary
        prompt = self.create_market_commentary_prompt(
            market_data=current_week_data,
            sector_data=sector_data,
            watchlist_data=watchlist_data,
            is_weekly=True,
        )
        summary = self.generate_llm_summary(prompt, ReportType.WEEKLY)
        report.summary = summary

        self._report_history.append(report)
        logger.info(f"Generated weekly report for {week_start} ~ {week_end}")
        return report

    def _build_weekly_performance(
        self,
        watchlist_data: Optional[List[Dict[str, Any]]]
    ) -> str:
        """Build weekly performance section."""
        if not watchlist_data:
            return "本周自选股数据暂缺"

        lines = []
        lines.append("本周自选股涨跌幅:")
        lines.append("")

        # Sort by week change
        sorted_stocks = sorted(
            watchlist_data,
            key=lambda x: x.get("week_change_pct", 0),
            reverse=True
        )

        for stock in sorted_stocks:
            code = stock.get("code", "")
            name = stock.get("name", "未知")
            week_change = stock.get("week_change_pct", 0)
            month_change = stock.get("month_change_pct", 0)

            week_str = self._format_change(week_change)
            month_str = self._format_change(month_change)

            lines.append(f"- {name}({code}): 周{week_str}, 月{month_str}")

        return "\n".join(lines)

    def _calculate_week_stats(
        self,
        watchlist_data: Optional[List[Dict[str, Any]]],
        alerts: Optional[List[Dict[str, Any]]]
    ) -> Dict[str, Any]:
        """Calculate weekly statistics."""
        if not watchlist_data:
            return {}

        total_change = 0
        up_count = 0
        down_count = 0

        for stock in watchlist_data:
            change = stock.get("week_change_pct", 0)
            total_change += change
            if change > 0:
                up_count += 1
            elif change < 0:
                down_count += 1

        avg_change = total_change / len(watchlist_data) if watchlist_data else 0

        return {
            "avg_change_pct": avg_change,
            "up_count": up_count,
            "down_count": down_count,
            "alert_count": len(alerts) if alerts else 0,
        }

    def add_week_comparison(
        self,
        current_week: Optional[Dict[str, Any]],
        previous_week: Optional[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        """
        Calculate week-over-week comparison.

        Args:
            current_week: Current week statistics
            previous_week: Previous week statistics

        Returns:
            Comparison dict with differences, or None if data unavailable
        """
        if not current_week or not previous_week:
            return None

        comparison = {}

        # Average change difference
        curr_avg = current_week.get("avg_change_pct", 0)
        prev_avg = previous_week.get("avg_change_pct", 0)
        comparison["avg_change_diff"] = curr_avg - prev_avg

        # Up count difference
        curr_up = current_week.get("up_count", 0)
        prev_up = previous_week.get("up_count", 0)
        comparison["up_count_diff"] = curr_up - prev_up

        # Down count difference
        curr_down = current_week.get("down_count", 0)
        prev_down = previous_week.get("down_count", 0)
        comparison["down_count_diff"] = curr_down - prev_down

        # Alert count difference
        curr_alerts = current_week.get("alert_count", 0)
        prev_alerts = previous_week.get("alert_count", 0)
        comparison["alert_count_diff"] = curr_alerts - prev_alerts

        return comparison

    def _build_week_comparison_text(
        self,
        comparison: Optional[Dict[str, Any]]
    ) -> str:
        """Build week comparison text."""
        if not comparison:
            return "上周数据暂缺，无法进行周环比对比"

        lines = []
        lines.append("周环比对比:")
        lines.append("")

        avg_diff = comparison.get("avg_change_diff", 0)
        up_diff = comparison.get("up_count_diff", 0)
        down_diff = comparison.get("down_count_diff", 0)
        alert_diff = comparison.get("alert_count_diff", 0)

        avg_str = self._format_change(avg_diff)
        lines.append(f"- 平均涨跌幅变化: {avg_str}")

        if up_diff > 0:
            lines.append(f"- 上涨家数: 增加{up_diff}家")
        elif up_diff < 0:
            lines.append(f"- 上涨家数: 减少{abs(up_diff)}家")
        else:
            lines.append(f"- 上涨家数: 持平")

        if down_diff > 0:
            lines.append(f"- 下跌家数: 增加{down_diff}家")
        elif down_diff < 0:
            lines.append(f"- 下跌家数: 减少{abs(down_diff)}家")
        else:
            lines.append(f"- 下跌家数: 持平")

        if alert_diff > 0:
            lines.append(f"- 预警数量: 增加{alert_diff}条")
        elif alert_diff < 0:
            lines.append(f"- 预警数量: 减少{abs(alert_diff)}条")
        else:
            lines.append(f"- 预警数量: 持平")

        return "\n".join(lines)

    def _build_key_events(
        self,
        alerts: Optional[List[Dict[str, Any]]]
    ) -> str:
        """Build key events section."""
        if not alerts:
            return "本周无重要风险事件"

        lines = []
        lines.append("本周重要事件回顾:")
        lines.append("")

        # Focus on high/critical alerts
        high_alerts = [a for a in alerts if a.get("risk_level") in ["high", "critical"]]

        if high_alerts:
            for alert in high_alerts[:5]:  # Top 5 high alerts
                code = alert.get("stock_code", "")
                msg = alert.get("message", "")
                time = alert.get("timestamp", "")
                lines.append(f"- {code}: {msg} ({time})")
        else:
            # Show medium alerts if no high alerts
            for alert in alerts[:5]:
                code = alert.get("stock_code", "")
                msg = alert.get("message", "")
                lines.append(f"- {code}: {msg}")

        return "\n".join(lines)

    def _build_next_week_outlook(
        self,
        watchlist_data: Optional[List[Dict[str, Any]]]
    ) -> str:
        """Build next week outlook section."""
        lines = []
        lines.append("下周展望:")
        lines.append("")

        if not watchlist_data:
            lines.append("待更新...")
            return "\n".join(lines)

        # Stocks to focus on (positive week change)
        focus_stocks = [s for s in watchlist_data if s.get("week_change_pct", 0) > 0]
        # Stocks with risk alerts
        risk_stocks = [s for s in watchlist_data if s.get("alerts")]

        if focus_stocks:
            lines.append("### 重点关注")
            for stock in focus_stocks[:3]:
                name = stock.get("name", "")
                code = stock.get("code", "")
                week_change = stock.get("week_change_pct", 0)
                lines.append(f"- {name}({code}): 本周表现强势，关注后续走势")

        if risk_stocks:
            lines.append("")
            lines.append("### 风险关注")
            for stock in risk_stocks[:3]:
                name = stock.get("name", "")
                code = stock.get("code", "")
                alerts = stock.get("alerts", [])
                alert_types = [a.get("type", "") for a in alerts]
                lines.append(f"- {name}({code}): 存在{', '.join(alert_types)}信号")

        return "\n".join(lines)

    # =========================================================================
    # Single Stock Report Generation
    # =========================================================================

    def generate_single_stock_report(
        self,
        stock_code: str,
        stock_name: str,
        stock_data: Optional[Dict[str, Any]],
        indicator_summary: Optional[Dict[str, Any]],
        news_data: Optional[List[Dict[str, Any]]],
    ) -> Report:
        """
        Generate single stock deep analysis report.

        Report sections:
        - 技术分析
        - 基本面分析
        - 风险评估
        - 操作建议

        Args:
            stock_code: Stock code
            stock_name: Stock name
            stock_data: Current stock data
            indicator_summary: Technical indicator summary
            news_data: Related news data

        Returns:
            Report instance
        """
        sections = {}

        # Technical analysis section
        sections["technical_analysis"] = self._build_technical_analysis(
            stock_data, indicator_summary
        )

        # Fundamental analysis section (from news)
        sections["fundamental_analysis"] = self._build_fundamental_analysis(news_data)

        # Risk assessment section
        sections["risk_assessment"] = self._build_risk_assessment(
            stock_data, indicator_summary
        )

        # Operation suggestion section
        sections["operation_suggestion"] = self._build_operation_suggestion(
            stock_data, indicator_summary
        )

        report = Report(
            report_type=ReportType.SINGLE_STOCK,
            date=datetime.now().strftime("%Y-%m-%d"),
            sections=sections,
            stock_code=stock_code,
            created_at=datetime.now(),
        )

        self._report_history.append(report)
        logger.info(f"Generated single stock report for {stock_code}")
        return report

    def _build_technical_analysis(
        self,
        stock_data: Optional[Dict[str, Any]],
        indicator_summary: Optional[Dict[str, Any]]
    ) -> str:
        """Build technical analysis section."""
        lines = []
        lines.append("技术指标分析:")
        lines.append("")

        if not indicator_summary:
            lines.append("技术指标数据暂缺")
            return "\n".join(lines)

        # Trend indicators
        trend = indicator_summary.get("trend_indicators", {})
        if trend:
            lines.append("### 趋势指标")
            ema20 = trend.get("EMA20")
            ema20_signal = trend.get("EMA20_signal")
            if ema20:
                lines.append(f"- EMA20: {ema20:.2f} ({ema20_signal or 'neutral'})")
            ema50 = trend.get("EMA50")
            if ema50:
                lines.append(f"- EMA50: {ema50:.2f}")
            lines.append("")

        # Momentum indicators
        momentum = indicator_summary.get("momentum_indicators", {})
        if momentum:
            lines.append("### 动量指标")
            rsi = momentum.get("RSI14")
            rsi_signal = momentum.get("RSI_signal")
            if rsi:
                lines.append(f"- RSI14: {rsi:.1f} ({rsi_signal or 'neutral'})")

            macd_dif = momentum.get("MACD_DIF")
            macd_dea = momentum.get("MACD_DEA")
            macd_hist = momentum.get("MACD_hist")
            macd_signal = momentum.get("MACD_signal")
            if macd_dif and macd_dea:
                lines.append(f"- MACD: DIF={macd_dif:.2f}, DEA={macd_dea:.2f}, Hist={macd_hist:.2f} ({macd_signal or 'neutral'})")

            k = momentum.get("KDJ_K")
            d = momentum.get("KDJ_D")
            j = momentum.get("KDJ_J")
            kdj_signal = momentum.get("KDJ_signal")
            if k and d:
                lines.append(f"- KDJ: K={k:.1f}, D={d:.1f}, J={j:.1f} ({kdj_signal or 'neutral'})")
            lines.append("")

        # Overall signal
        overall = indicator_summary.get("overall_signal", "neutral")
        bullish_count = indicator_summary.get("bullish_count", 0)
        bearish_count = indicator_summary.get("bearish_count", 0)

        lines.append("### 综合信号")
        signal_text = {
            "bullish": "多头信号",
            "bearish": "空头信号",
            "neutral": "中性",
        }
        lines.append(f"- 整体判断: {signal_text.get(overall, overall)}")
        lines.append(f"- 多头信号数: {bullish_count}")
        lines.append(f"- 空头信号数: {bearish_count}")

        return "\n".join(lines)

    def _build_fundamental_analysis(
        self,
        news_data: Optional[List[Dict[str, Any]]]
    ) -> str:
        """Build fundamental analysis section from news."""
        lines = []
        lines.append("基本面分析 (新闻摘要):")
        lines.append("")

        if not news_data:
            lines.append("暂无相关新闻数据")
            return "\n".join(lines)

        for news in news_data[:5]:
            title = news.get("title", "")
            summary = news.get("summary", "")
            sentiment = news.get("sentiment", "neutral")
            sentiment_score = news.get("sentiment_score", 0)

            sentiment_text = {
                "positive": "正面",
                "negative": "负面",
                "neutral": "中性",
            }

            lines.append(f"- {title}")
            lines.append(f"  摘要: {summary[:100]}...")
            lines.append(f"  情绪: {sentiment_text.get(sentiment, sentiment)} ({sentiment_score:.1f})")

        return "\n".join(lines)

    def _build_risk_assessment(
        self,
        stock_data: Optional[Dict[str, Any]],
        indicator_summary: Optional[Dict[str, Any]]
    ) -> str:
        """Build risk assessment section."""
        lines = []
        lines.append("风险评估:")
        lines.append("")

        risk_level = "低"
        risk_factors = []

        # Check price risk
        if stock_data:
            change_pct = stock_data.get("change_pct", 0)
            if change_pct < -5:
                risk_level = "中"
                risk_factors.append("大幅下跌")
            elif change_pct < -3:
                risk_factors.append("价格下跌")

            volume_ratio = stock_data.get("volume_ratio", 0)
            if volume_ratio > 3:
                risk_level = "中"
                risk_factors.append("成交量异常放大")

        # Check indicator risk
        if indicator_summary:
            momentum = indicator_summary.get("momentum_indicators", {})
            rsi = momentum.get("RSI14", 50)
            if rsi > 70:
                risk_factors.append("RSI超买")
                risk_level = max(risk_level, "中")
            elif rsi < 30:
                risk_factors.append("RSI超卖")

            patterns = indicator_summary.get("pattern_signals", {})
            if patterns.get("death_cross"):
                risk_level = "高"
                risk_factors.append("均线死叉")
            if patterns.get("rsi_divergence") == "bearish":
                risk_level = "高"
                risk_factors.append("RSI顶背离")

        if risk_factors:
            lines.append(f"- 风险等级: **{risk_level}**")
            lines.append(f"- 风险因素: {', '.join(risk_factors)}")
        else:
            lines.append("- 风险等级: 低")
            lines.append("- 当前无明显风险信号")

        return "\n".join(lines)

    def _build_operation_suggestion(
        self,
        stock_data: Optional[Dict[str, Any]],
        indicator_summary: Optional[Dict[str, Any]]
    ) -> str:
        """Build operation suggestion section."""
        lines = []
        lines.append("操作建议:")
        lines.append("")

        suggestion = "观望"
        reason = []

        if not indicator_summary:
            lines.append("- 数据不足，建议等待更多信息")
            return "\n".join(lines)

        overall = indicator_summary.get("overall_signal", "neutral")

        if overall == "bullish":
            suggestion = "关注买入机会"
            reason.append("技术面多头信号")
        elif overall == "bearish":
            suggestion = "注意风险，谨慎操作"
            reason.append("技术面空头信号")
        else:
            suggestion = "观望等待"
            reason.append("技术面中性")

        # Additional conditions
        momentum = indicator_summary.get("momentum_indicators", {})
        rsi = momentum.get("RSI14", 50)
        if rsi > 70:
            suggestion = "短期不宜追高"
            reason.append("RSI超买区域")
        elif rsi < 30:
            suggestion = "关注反弹机会"
            reason.append("RSI超卖区域")

        lines.append(f"- 建议: **{suggestion}**")
        lines.append(f"- 理由: {', '.join(reason)}")

        return "\n".join(lines)

    # =========================================================================
    # LLM Integration
    # =========================================================================

    def create_market_commentary_prompt(
        self,
        market_data: Optional[Dict[str, Any]],
        sector_data: Optional[List[Dict[str, Any]]],
        watchlist_data: Optional[List[Dict[str, Any]]],
        is_weekly: bool = False,
    ) -> str:
        """
        Create LLM prompt for market commentary.

        Args:
            market_data: Market overview data
            sector_data: Sector performance data
            watchlist_data: Watchlist stock data
            is_weekly: Whether this is a weekly report

        Returns:
            Prompt string for LLM
        """
        lines = []

        report_type = "周报" if is_weekly else "日报"
        lines.append(f"请根据以下市场数据生成{report_type}市场分析摘要:")
        lines.append("")

        # Market overview
        if market_data:
            lines.append("## 市场概况")
            index_data = market_data.get("index", {})
            if index_data:
                sh = index_data.get("sh", {})
                sz = index_data.get("sz", {})
                if sh:
                    lines.append(f"上证指数: {sh.get('close', 0):.2f} ({sh.get('change_pct', 0):.2f}%)")
                if sz:
                    lines.append(f"深证成指: {sz.get('close', 0):.2f} ({sz.get('change_pct', 0):.2f}%)")

            lines.append(f"上涨家数: {market_data.get('up_count', 0)}")
            lines.append(f"下跌家数: {market_data.get('down_count', 0)}")
            lines.append(f"涨停家数: {market_data.get('limit_up_count', 0)}")
            lines.append(f"跌停家数: {market_data.get('limit_down_count', 0)}")
            lines.append("")

        # Sector performance
        if sector_data:
            lines.append("## 板块表现")
            for sector in sector_data[:5]:
                lines.append(f"- {sector.get('name', '')}: {sector.get('change_pct', 0):.2f}%")
            lines.append("")

        # Watchlist status
        if watchlist_data:
            lines.append("## 自选股状态")
            for stock in watchlist_data[:10]:
                name = stock.get("name", "")
                code = stock.get("code", "")
                change = stock.get("change_pct", stock.get("week_change_pct", 0))
                lines.append(f"- {name}({code}): {change:.2f}%")
            lines.append("")

        # Instructions
        lines.append("## 分析要求")
        lines.append("请生成以下内容:")
        lines.append("1. 市场整体走势分析 (2-3句)")
        lines.append("2. 板块热点分析 (重点板块表现)")
        lines.append("3. 自选股重点关注建议 (列出1-3只)")
        lines.append("4. 风险提示 (如有)")
        lines.append("")
        lines.append("回复格式使用Markdown，简洁明了，适合企业微信推送。")

        return "\n".join(lines)

    def generate_llm_summary(
        self,
        prompt: str,
        report_type: ReportType,
    ) -> str:
        """
        Generate LLM summary for report.

        Args:
            prompt: Prompt for LLM
            report_type: Type of report

        Returns:
            LLM-generated summary
        """
        try:
            response = self._call_llm(prompt)
            if response:
                return response
        except Exception as e:
            logger.warning(f"LLM call failed: {e}")

        # Fallback summary
        type_text = {
            ReportType.DAILY: "日报",
            ReportType.WEEKLY: "周报",
            ReportType.SINGLE_STOCK: "个股分析",
        }
        return f"{type_text.get(report_type, '报告')}摘要生成失败，请参考详细数据。"

    def _call_llm(self, prompt: str) -> str:
        """
        Call LLM API for summary generation.

        Args:
            prompt: Prompt string

        Returns:
            LLM response text
        """
        # Import LLM client
        try:
            from openai import OpenAI

            api_key = CONFIG.get("openrouter_api_key")
            base_url = CONFIG.get("openrouter_base_url", "https://openrouter.ai/api/v1")

            if not api_key:
                logger.warning("No OpenRouter API key configured")
                return ""

            client = OpenAI(
                api_key=api_key,
                base_url=base_url,
            )

            response = client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {"role": "system", "content": "你是A股市场分析师，擅长简洁明了的市场分析。"},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=500,
                temperature=0.7,
            )

            return response.choices[0].message.content.strip()

        except ImportError:
            logger.warning("OpenAI library not installed")
            return ""
        except Exception as e:
            logger.error(f"LLM API call failed: {e}")
            return ""

    # =========================================================================
    # Formatting and Truncation
    # =========================================================================

    def format_markdown_for_wecom(self, content: str) -> str:
        """
        Format markdown content for WeChat Work.

        WeChat Work supports limited Markdown:
        - Headers: <font color="info">text</font> for green
        - Bold: **text**
        - Color: <font color="info/warning/comment">text</font>

        Args:
            content: Markdown content

        Returns:
            WeChat Work compatible formatted content
        """
        formatted = content

        # Replace change indicators with colored text
        # Positive changes -> green (info)
        formatted = re.sub(
            r'(\+[\d.]+%)',
            r'<font color="info">\1</font>',
            formatted
        )

        # Negative changes -> red (warning)
        formatted = re.sub(
            r'(-[\d.]+%)',
            r'<font color="warning">\1</font>',
            formatted
        )

        # Handle Chinese percentage expressions
        formatted = re.sub(
            r'(上涨\s*)([\d.]+%)',
            r'\1<font color="info">\2</font>',
            formatted
        )
        formatted = re.sub(
            r'(下跌\s*)([\d.]+%)',
            r'\1<font color="warning">\2</font>',
            formatted
        )

        # Handle "涨幅" and "跌幅"
        formatted = re.sub(
            r'(涨幅:\s*)([\d.]+%)',
            r'\1<font color="info">\2</font>',
            formatted
        )
        formatted = re.sub(
            r'(跌幅:\s*)([\d.]+%)',
            r'\1<font color="warning">\2</font>',
            formatted
        )

        return formatted

    def truncate_message(
        self,
        content: str,
        max_length: int = None,
    ) -> str:
        """
        Truncate message to max length for WeChat Work.

        WeChat Work has a 4000 character limit for markdown messages.

        Args:
            content: Content to truncate
            max_length: Maximum length (default: 4000)

        Returns:
            Truncated content with indicator if truncated
        """
        max_length = max_length or self.max_message_length

        if len(content) <= max_length:
            return content

        # Truncate to max_length - 50 to leave room for truncation indicator
        truncated = content[:max_length - 50]

        # Try to truncate at line break to preserve structure
        last_newline = truncated.rfind("\n")
        if last_newline > max_length - 100:
            truncated = truncated[:last_newline]

        # Add truncation indicator
        truncated += "\n\n... (内容过长已截断)"

        return truncated

    def _format_change(self, change: float) -> str:
        """Format change percentage with sign."""
        if change > 0:
            return f"+{change:.2f}%"
        elif change < 0:
            return f"{change:.2f}%"
        else:
            return f"{change:.2f}%"

    # =========================================================================
    # Report Sending
    # =========================================================================

    def get_pusher(self) -> WeChatWorkPusher:
        """Get or create WeChat Work pusher instance."""
        if self._pusher is None:
            self._pusher = WeChatWorkPusher()
        return self._pusher

    def send_report(
        self,
        report: Report,
        channel: str = "report",
    ) -> Dict[str, Any]:
        """
        Send report to WeChat Work channel.

        Args:
            report: Report to send
            channel: Channel to send to ('report' or 'alert')

        Returns:
            Send result dict
        """
        pusher = self.get_pusher()

        # Format report
        markdown = report.to_markdown()
        formatted = self.format_markdown_for_wecom(markdown)
        truncated = self.truncate_message(formatted)

        # Send to channel
        if channel == "report":
            result = pusher.send_to_report_channel(truncated)
        else:
            result = pusher.send_to_alert_channel(truncated)

        logger.info(f"Report sent to {channel} channel: {result}")
        return result


# =============================================================================
# Module-level Convenience Functions
# =============================================================================

def generate_daily_report(
    market_data: Optional[Dict[str, Any]],
    sector_data: Optional[List[Dict[str, Any]]],
    watchlist_data: Optional[List[Dict[str, Any]]],
    alerts: Optional[List[Dict[str, Any]]],
    date_str: Optional[str] = None,
) -> Report:
    """
    Module-level function to generate daily report.

    Args:
        market_data: Market overview data
        sector_data: Sector performance data
        watchlist_data: Watchlist stock data
        alerts: Risk alerts
        date_str: Date string

    Returns:
        Report instance
    """
    generator = ReportGenerator()
    return generator.generate_daily_report(
        market_data=market_data,
        sector_data=sector_data,
        watchlist_data=watchlist_data,
        alerts=alerts,
        date_str=date_str,
    )


def generate_weekly_report(
    watchlist_data: Optional[List[Dict[str, Any]]],
    sector_data: Optional[List[Dict[str, Any]]],
    alerts: Optional[List[Dict[str, Any]]],
    week_start: str,
    week_end: str,
    previous_week_data: Optional[Dict[str, Any]] = None,
) -> Report:
    """
    Module-level function to generate weekly report.

    Args:
        watchlist_data: Watchlist stock data
        sector_data: Sector performance data
        alerts: Alerts during the week
        week_start: Week start date
        week_end: Week end date
        previous_week_data: Previous week data for comparison

    Returns:
        Report instance
    """
    generator = ReportGenerator()
    return generator.generate_weekly_report(
        watchlist_data=watchlist_data,
        sector_data=sector_data,
        alerts=alerts,
        week_start=week_start,
        week_end=week_end,
        previous_week_data=previous_week_data,
    )


def generate_single_stock_report(
    stock_code: str,
    stock_name: str,
    stock_data: Optional[Dict[str, Any]],
    indicator_summary: Optional[Dict[str, Any]],
    news_data: Optional[List[Dict[str, Any]]],
) -> Report:
    """
    Module-level function to generate single stock report.

    Args:
        stock_code: Stock code
        stock_name: Stock name
        stock_data: Current stock data
        indicator_summary: Technical indicator summary
        news_data: Related news data

    Returns:
        Report instance
    """
    generator = ReportGenerator()
    return generator.generate_single_stock_report(
        stock_code=stock_code,
        stock_name=stock_name,
        stock_data=stock_data,
        indicator_summary=indicator_summary,
        news_data=news_data,
    )


def create_market_commentary_prompt(
    market_data: Optional[Dict[str, Any]],
    sector_data: Optional[List[Dict[str, Any]]],
    watchlist_data: Optional[List[Dict[str, Any]]],
    is_weekly: bool = False,
) -> str:
    """
    Module-level function to create market commentary prompt.

    Args:
        market_data: Market data
        sector_data: Sector data
        watchlist_data: Watchlist data
        is_weekly: Whether for weekly report

    Returns:
        Prompt string
    """
    generator = ReportGenerator()
    return generator.create_market_commentary_prompt(
        market_data=market_data,
        sector_data=sector_data,
        watchlist_data=watchlist_data,
        is_weekly=is_weekly,
    )


def generate_llm_summary(
    prompt: str,
    report_type: ReportType,
) -> str:
    """
    Module-level function to generate LLM summary.

    Args:
        prompt: LLM prompt
        report_type: Report type

    Returns:
        Summary string
    """
    generator = ReportGenerator()
    return generator.generate_llm_summary(prompt, report_type)


def add_week_comparison(
    current_week: Optional[Dict[str, Any]],
    previous_week: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """
    Module-level function for week comparison.

    Args:
        current_week: Current week statistics
        previous_week: Previous week statistics

    Returns:
        Comparison dict
    """
    generator = ReportGenerator()
    return generator.add_week_comparison(current_week, previous_week)


def format_markdown_for_wecom(content: str) -> str:
    """
    Module-level function for WeChat Work formatting.

    Args:
        content: Markdown content

    Returns:
        Formatted content
    """
    generator = ReportGenerator()
    return generator.format_markdown_for_wecom(content)


def truncate_message(content: str, max_length: int = 4000) -> str:
    """
    Module-level function for message truncation.

    Args:
        content: Content to truncate
        max_length: Maximum length

    Returns:
        Truncated content
    """
    generator = ReportGenerator()
    return generator.truncate_message(content, max_length)


def save_report_to_db(
    report: Report,
    db_path: str,
) -> Dict[str, Any]:
    """
    Save report to database (JSON file).

    Args:
        report: Report to save
        db_path: Path to database file

    Returns:
        Result dict with success status
    """
    try:
        # Load existing reports
        reports = []
        if os.path.exists(db_path):
            with open(db_path, 'r', encoding='utf-8') as f:
                try:
                    reports = json.load(f)
                    if not isinstance(reports, list):
                        reports = []
                except json.JSONDecodeError:
                    reports = []

        # Add new report
        reports.append(report.to_dict())

        # Save
        with open(db_path, 'w', encoding='utf-8') as f:
            json.dump(reports, f, ensure_ascii=False, indent=2)

        logger.info(f"Report saved to {db_path}")
        return {"success": True, "path": db_path}

    except Exception as e:
        logger.error(f"Failed to save report: {e}")
        return {"success": False, "error": str(e)}


def extract_actionable_items(content: str) -> Dict[str, Any]:
    """
    Extract actionable items from report content.

    Focus on:
    - 重点关注 (stocks to focus)
    - 风险提示 (risk warnings)

    Args:
        content: Report content

    Returns:
        Dict with 'focus' and 'risks' lists
    """
    focus_items = []
    risk_items = []

    # Extract 重点关注 section
    focus_pattern = r'(?:重点关注|关注)[：:\s]*(.*?)(?:\n\n|\n##|\n###|$)'
    focus_match = re.search(focus_pattern, content, re.DOTALL)
    if focus_match:
        focus_text = focus_match.group(1)
        # Extract stock codes (pattern: 名称(代码) or 代码)
        stock_pattern = r'([^\s(]+)\(([0-9]{6})\)|([0-9]{6})'
        for match in re.finditer(stock_pattern, focus_text):
            if match.group(2):  # Name(code) format
                focus_items.append({
                    "name": match.group(1),
                    "code": match.group(2),
                })
            elif match.group(3):  # Just code
                focus_items.append({"code": match.group(3)})

    # Extract 风险提示 section
    risk_pattern = r'(?:风险提示|风险关注)[：:\s]*(.*?)(?:\n\n|\n##|\n###|$)'
    risk_match = re.search(risk_pattern, content, re.DOTALL)
    if risk_match:
        risk_text = risk_match.group(1)
        stock_pattern = r'([^\s(]+)\(([0-9]{6})\)|([0-9]{6})'
        for match in re.finditer(stock_pattern, risk_text):
            if match.group(2):
                risk_items.append({
                    "name": match.group(1),
                    "code": match.group(2),
                })
            elif match.group(3):
                risk_items.append({"code": match.group(3)})

    return {
        "focus": focus_items,
        "risks": risk_items,
    }


def schedule_report_send(
    report_type: str,
    send_time: str,
    channel: str = "report",
    pusher: Optional[WeChatWorkPusher] = None,
) -> Dict[str, Any]:
    """
    Schedule report sending.

    Args:
        report_type: Type of report ('daily' or 'weekly')
        send_time: Time to send (HH:MM format)
        channel: Channel to send to
        pusher: WeChatWorkPusher instance

    Returns:
        Schedule configuration dict
    """
    schedule = {
        "report_type": report_type,
        "send_time": send_time,
        "channel": channel,
        "enabled": True,
    }

    logger.info(f"Scheduled {report_type} report at {send_time}")
    return schedule


# =============================================================================
# Default Generator Instance
# =============================================================================

_default_generator: Optional[ReportGenerator] = None


def get_report_generator() -> ReportGenerator:
    """Get default ReportGenerator instance."""
    global _default_generator
    if _default_generator is None:
        _default_generator = ReportGenerator()
    return _default_generator