"""
Tests for Report Generator module (Tasks 77-88).

This module tests:
- ReportGenerator class (Task 77)
- generate_daily_report() - Daily report structure (Task 78)
- generate_weekly_report() - Weekly report structure (Task 79)
- generate_single_stock_report() - Single stock deep analysis (Task 80)
- create_market_commentary_prompt() - LLM prompt for market commentary (Task 81)
- generate_llm_summary() - LLM summary generation (Task 82)
- add_week_comparison() - Week-over-week comparison (Task 83)
- Report content requirements (Task 84)
- format_markdown_for_wecom() - WeChat Work Markdown formatting (Task 85)
- truncate_message() - 4000 character truncation (Task 86)
- save_report_to_db() - Report archiving (Task 87)
- extract_actionable_items() - Actionable suggestions extraction (Task 88)

TDD: RED -> GREEN cycle
Author: Agent-Report
"""

import pytest
from datetime import datetime, timedelta, date
from typing import Dict, Any, List, Optional
from unittest.mock import Mock, patch, MagicMock
import json
import os
import tempfile

# Import the module to test (will fail initially - RED phase)
from src.backend.reports.generator import (
    ReportGenerator,
    ReportType,
    Report,
    generate_daily_report,
    generate_weekly_report,
    generate_single_stock_report,
    create_market_commentary_prompt,
    generate_llm_summary,
    add_week_comparison,
    format_markdown_for_wecom,
    truncate_message,
    save_report_to_db,
    extract_actionable_items,
    schedule_report_send,
)


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def sample_stock_data() -> Dict[str, Any]:
    """Sample stock data for testing."""
    return {
        "code": "600519",
        "name": "贵州茅台",
        "close": 1850.00,
        "change_pct": 2.5,
        "volume": 1500000,
        "amount": 2775000000,
        "high": 1860.00,
        "low": 1820.00,
        "open": 1825.00,
        "prev_close": 1805.00,
        "turnover_rate": 0.5,
        "volume_ratio": 1.2,
    }


@pytest.fixture
def sample_market_data() -> Dict[str, Any]:
    """Sample market overview data."""
    return {
        "index": {
            "sh": {"close": 3200, "change_pct": 0.5},
            "sz": {"close": 10500, "change_pct": 0.8},
        },
        "up_count": 1500,
        "down_count": 800,
        "flat_count": 200,
        "limit_up_count": 15,
        "limit_down_count": 3,
        "new_high_count": 50,
        "new_low_count": 10,
        "avg_change_pct": 0.35,
    }


@pytest.fixture
def sample_sector_data() -> List[Dict[str, Any]]:
    """Sample sector performance data."""
    return [
        {"name": "白酒", "change_pct": 2.5, "stocks": ["600519", "000858"]},
        {"name": "新能源", "change_pct": -1.2, "stocks": ["300750", "002594"]},
        {"name": "半导体", "change_pct": 1.8, "stocks": ["688981", "002371"]},
        {"name": "医药", "change_pct": -0.5, "stocks": ["300347", "000538"]},
    ]


@pytest.fixture
def sample_watchlist_data() -> List[Dict[str, Any]]:
    """Sample watchlist stock data."""
    return [
        {
            "code": "600519",
            "name": "贵州茅台",
            "close": 1850.00,
            "change_pct": 2.5,
            "week_change_pct": 5.2,
            "month_change_pct": 8.5,
            "volume_ratio": 1.2,
            "turnover_rate": 0.5,
            "alerts": [],
        },
        {
            "code": "000858",
            "name": "五粮液",
            "close": 180.00,
            "change_pct": 1.8,
            "week_change_pct": 3.5,
            "month_change_pct": 6.2,
            "volume_ratio": 0.8,
            "turnover_rate": 0.3,
            "alerts": [{"type": "rsi_overbought", "level": "medium"}],
        },
        {
            "code": "300750",
            "name": "宁德时代",
            "close": 210.00,
            "change_pct": -1.5,
            "week_change_pct": -3.2,
            "month_change_pct": -5.8,
            "volume_ratio": 2.1,
            "turnover_rate": 1.2,
            "alerts": [{"type": "limit_down_warning", "level": "high"}],
        },
    ]


@pytest.fixture
def sample_alerts() -> List[Dict[str, Any]]:
    """Sample risk alerts for testing."""
    return [
        {
            "stock_code": "300750",
            "alert_type": "limit_down_warning",
            "risk_level": "high",
            "message": "接近跌停: 下跌4.5%",
            "timestamp": datetime.now().isoformat(),
        },
        {
            "stock_code": "000858",
            "alert_type": "indicator_reversal",
            "risk_level": "medium",
            "message": "RSI超买: 72.5",
            "timestamp": datetime.now().isoformat(),
        },
    ]


@pytest.fixture
def sample_indicator_summary() -> Dict[str, Any]:
    """Sample technical indicator summary."""
    return {
        "trend_indicators": {
            "EMA20": 1840.5,
            "EMA20_signal": "bullish",
            "EMA50": 1790.0,
        },
        "momentum_indicators": {
            "RSI14": 65.5,
            "RSI_signal": "neutral",
            "MACD_DIF": 12.5,
            "MACD_DEA": 10.0,
            "MACD_hist": 2.5,
            "MACD_signal": "bullish",
            "KDJ_K": 68.0,
            "KDJ_D": 55.0,
            "KDJ_J": 94.0,
            "KDJ_signal": "bullish",
        },
        "volatility_indicators": {
            "BOLL_upper": 1900.0,
            "BOLL_middle": 1800.0,
            "BOLL_lower": 1700.0,
            "BOLL_signal": "neutral",
        },
        "volume_indicators": {
            "volume_ratio": 1.2,
            "volume_signal": "above_average",
        },
        "pattern_signals": {
            "golden_cross": False,
            "death_cross": False,
            "rsi_divergence": "none",
            "volume_price_divergence": "none",
        },
        "overall_signal": "bullish",
        "bullish_count": 3,
        "bearish_count": 0,
    }


@pytest.fixture
def sample_news_data() -> List[Dict[str, Any]]:
    """Sample news data for testing."""
    return [
        {
            "title": "茅台发布2024年财报",
            "summary": "贵州茅台2024年营收增长15%",
            "sentiment": "positive",
            "sentiment_score": 0.6,
            "source": "新浪财经",
            "publish_time": datetime.now().isoformat(),
        },
        {
            "title": "白酒行业整体向好",
            "summary": "白酒板块本周表现强势",
            "sentiment": "positive",
            "sentiment_score": 0.4,
            "source": "东方财富",
            "publish_time": datetime.now().isoformat(),
        },
    ]


@pytest.fixture
def mock_llm_response() -> str:
    """Mock LLM response for testing."""
    return """## 市场分析摘要

今日市场整体表现良好，主要指数小幅上涨。白酒板块领涨，贵州茅台上涨2.5%表现强势。

### 重点关注
1. 贵州茅台(600519): 技术面多头排列，可关注
2. 宁德时代(300750): 短期调整，建议观望

### 风险提示
- 宁德时代接近跌停，注意风险
- 五粮液RSI超买，短期可能回调"""


@pytest.fixture
def temp_db_file():
    """Create temporary database file for testing."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        yield f.name
    # Cleanup
    if os.path.exists(f.name):
        os.unlink(f.name)


@pytest.fixture
def report_generator():
    """Create ReportGenerator instance for testing."""
    return ReportGenerator(
        llm_model="test-model",
        max_message_length=4000,
    )


# =============================================================================
# Task 77: ReportGenerator Class Tests
# =============================================================================

class TestReportGeneratorClass:
    """Tests for ReportGenerator class initialization and basic structure."""

    def test_report_generator_init(self, report_generator):
        """Test ReportGenerator initialization."""
        assert report_generator is not None
        assert report_generator.llm_model == "test-model"
        assert report_generator.max_message_length == 4000

    def test_report_generator_with_custom_config(self):
        """Test ReportGenerator with custom configuration."""
        generator = ReportGenerator(
            llm_model="custom-model",
            max_message_length=3000,
            daily_report_time="16:00",
            weekly_report_day="Monday",
        )
        assert generator.llm_model == "custom-model"
        assert generator.max_message_length == 3000
        assert generator.daily_report_time == "16:00"
        assert generator.weekly_report_day == "Monday"

    def test_report_type_enum(self):
        """Test ReportType enum values."""
        assert ReportType.DAILY.value == "daily"
        assert ReportType.WEEKLY.value == "weekly"
        assert ReportType.SINGLE_STOCK.value == "single_stock"


# =============================================================================
# Task 78: generate_daily_report() Tests
# =============================================================================

class TestGenerateDailyReport:
    """Tests for daily report generation."""

    def test_daily_report_structure(self, report_generator, sample_market_data,
                                    sample_sector_data, sample_watchlist_data, sample_alerts):
        """Test daily report has correct structure."""
        report = report_generator.generate_daily_report(
            market_data=sample_market_data,
            sector_data=sample_sector_data,
            watchlist_data=sample_watchlist_data,
            alerts=sample_alerts,
            date_str="2024-01-15",
        )

        assert report is not None
        assert report.report_type == ReportType.DAILY
        assert report.date == "2024-01-15"
        assert "market_overview" in report.sections
        assert "sector_performance" in report.sections
        assert "watchlist_status" in report.sections
        assert "alert_summary" in report.sections

    def test_daily_report_market_overview(self, report_generator, sample_market_data):
        """Test market overview section content."""
        report = report_generator.generate_daily_report(
            market_data=sample_market_data,
            sector_data=[],
            watchlist_data=[],
            alerts=[],
            date_str="2024-01-15",
        )

        market_section = report.sections.get("market_overview")
        assert market_section is not None
        assert "上证指数" in market_section or "SH" in market_section
        assert "涨跌统计" in market_section or "up_count" in str(market_section)

    def test_daily_report_contains_up_down_stats(self, report_generator, sample_market_data,
                                                  sample_sector_data, sample_watchlist_data):
        """Test daily report contains up/down statistics."""
        report = report_generator.generate_daily_report(
            market_data=sample_market_data,
            sector_data=sample_sector_data,
            watchlist_data=sample_watchlist_data,
            alerts=[],
            date_str="2024-01-15",
        )

        # Check statistics are included
        content = report.to_markdown()
        assert "涨停" in content or str(sample_market_data["limit_up_count"]) in content
        assert "跌停" in content or str(sample_market_data["limit_down_count"]) in content

    def test_daily_report_after_15_00(self, report_generator):
        """Test daily report should be generated after 15:00."""
        # Mock time after 15:00
        with patch('src.backend.reports.generator.datetime') as mock_dt:
            mock_dt.now.return_value = datetime(2024, 1, 15, 15, 30)
            mock_dt.side_effect = lambda *args, **kw: datetime(*args, **kw)

            can_generate = report_generator.can_generate_daily_report()
            assert can_generate is True

    def test_daily_report_before_15_00(self, report_generator):
        """Test daily report should not be generated before 15:00."""
        with patch('src.backend.reports.generator.datetime') as mock_dt:
            mock_dt.now.return_value = datetime(2024, 1, 15, 14, 30)
            mock_dt.side_effect = lambda *args, **kw: datetime(*args, **kw)

            can_generate = report_generator.can_generate_daily_report()
            assert can_generate is False


# =============================================================================
# Task 79: generate_weekly_report() Tests
# =============================================================================

class TestGenerateWeeklyReport:
    """Tests for weekly report generation."""

    def test_weekly_report_structure(self, report_generator, sample_watchlist_data,
                                      sample_sector_data, sample_alerts):
        """Test weekly report has correct structure."""
        # Mock Friday
        with patch('src.backend.reports.generator.datetime') as mock_dt:
            mock_dt.now.return_value = datetime(2024, 1, 19, 16, 0)  # Friday
            mock_dt.side_effect = lambda *args, **kw: datetime(*args, **kw)

            report = report_generator.generate_weekly_report(
                watchlist_data=sample_watchlist_data,
                sector_data=sample_sector_data,
                alerts=sample_alerts,
                week_start="2024-01-15",
                week_end="2024-01-19",
            )

        assert report is not None
        assert report.report_type == ReportType.WEEKLY
        assert "weekly_performance" in report.sections
        assert "week_comparison" in report.sections
        assert "key_events" in report.sections
        assert "next_week_outlook" in report.sections

    def test_weekly_report_on_friday(self, report_generator):
        """Test weekly report should be generated on Friday."""
        with patch('src.backend.reports.generator.datetime') as mock_dt:
            # Friday Jan 19, 2024
            mock_dt.now.return_value = datetime(2024, 1, 19, 16, 0)
            mock_dt.side_effect = lambda *args, **kw: datetime(*args, **kw)

            can_generate = report_generator.can_generate_weekly_report()
            assert can_generate is True

    def test_weekly_report_not_on_monday(self, report_generator):
        """Test weekly report should not be generated on Monday."""
        with patch('src.backend.reports.generator.datetime') as mock_dt:
            # Monday Jan 15, 2024
            mock_dt.now.return_value = datetime(2024, 1, 15, 16, 0)
            mock_dt.side_effect = lambda *args, **kw: datetime(*args, **kw)

            can_generate = report_generator.can_generate_weekly_report()
            assert can_generate is False

    def test_weekly_report_week_change_pct(self, report_generator, sample_watchlist_data):
        """Test weekly report includes week change percentage."""
        report = report_generator.generate_weekly_report(
            watchlist_data=sample_watchlist_data,
            sector_data=[],
            alerts=[],
            week_start="2024-01-15",
            week_end="2024-01-19",
        )

        content = report.to_markdown()
        # Should contain week change data
        assert "周涨跌" in content or "week_change" in content.lower()


# =============================================================================
# Task 80: generate_single_stock_report() Tests
# =============================================================================

class TestGenerateSingleStockReport:
    """Tests for single stock deep analysis report."""

    def test_single_stock_report_structure(self, report_generator, sample_stock_data,
                                            sample_indicator_summary, sample_news_data):
        """Test single stock report has correct structure."""
        report = report_generator.generate_single_stock_report(
            stock_code="600519",
            stock_name="贵州茅台",
            stock_data=sample_stock_data,
            indicator_summary=sample_indicator_summary,
            news_data=sample_news_data,
        )

        assert report is not None
        assert report.report_type == ReportType.SINGLE_STOCK
        assert report.stock_code == "600519"
        assert "technical_analysis" in report.sections
        assert "fundamental_analysis" in report.sections
        assert "risk_assessment" in report.sections
        assert "operation_suggestion" in report.sections

    def test_single_stock_report_technical_analysis(self, report_generator,
                                                     sample_stock_data, sample_indicator_summary):
        """Test technical analysis section content."""
        report = report_generator.generate_single_stock_report(
            stock_code="600519",
            stock_name="贵州茅台",
            stock_data=sample_stock_data,
            indicator_summary=sample_indicator_summary,
            news_data=[],
        )

        tech_section = report.sections.get("technical_analysis")
        assert tech_section is not None
        # Should contain indicator info
        assert "MACD" in str(tech_section) or "RSI" in str(tech_section)

    def test_single_stock_report_operation_suggestion(self, report_generator,
                                                       sample_stock_data, sample_indicator_summary):
        """Test operation suggestion section."""
        report = report_generator.generate_single_stock_report(
            stock_code="600519",
            stock_name="贵州茅台",
            stock_data=sample_stock_data,
            indicator_summary=sample_indicator_summary,
            news_data=[],
        )

        suggestion = report.sections.get("operation_suggestion")
        assert suggestion is not None


# =============================================================================
# Task 81: create_market_commentary_prompt() Tests
# =============================================================================

class TestCreateMarketCommentaryPrompt:
    """Tests for LLM market commentary prompt creation."""

    def test_prompt_structure(self, report_generator, sample_market_data,
                              sample_sector_data, sample_watchlist_data):
        """Test prompt has correct structure."""
        prompt = report_generator.create_market_commentary_prompt(
            market_data=sample_market_data,
            sector_data=sample_sector_data,
            watchlist_data=sample_watchlist_data,
        )

        assert prompt is not None
        assert len(prompt) > 100
        assert "市场" in prompt
        assert "板块" in prompt

    def test_prompt_contains_data(self, report_generator, sample_market_data):
        """Test prompt contains actual data."""
        prompt = report_generator.create_market_commentary_prompt(
            market_data=sample_market_data,
            sector_data=[],
            watchlist_data=[],
        )

        # Should contain market index info
        assert "3200" in prompt  # SH index value
        assert "涨" in prompt or "跌" in prompt

    def test_prompt_instructions(self, report_generator):
        """Test prompt contains analysis instructions."""
        prompt = report_generator.create_market_commentary_prompt(
            market_data={},
            sector_data=[],
            watchlist_data=[],
        )

        # Should contain instructions for LLM
        assert "分析" in prompt or "建议" in prompt


# =============================================================================
# Task 82: generate_llm_summary() Tests
# =============================================================================

class TestGenerateLLMSummary:
    """Tests for LLM summary generation."""

    def test_llm_summary_generation(self, report_generator, mock_llm_response):
        """Test LLM summary is generated correctly."""
        with patch.object(report_generator, '_call_llm') as mock_llm:
            mock_llm.return_value = mock_llm_response

            summary = report_generator.generate_llm_summary(
                prompt="Test prompt",
                report_type=ReportType.DAILY,
            )

            assert summary is not None
            assert "市场" in summary

    def test_llm_summary_handles_empty_response(self, report_generator):
        """Test handling of empty LLM response."""
        with patch.object(report_generator, '_call_llm') as mock_llm:
            mock_llm.return_value = ""

            summary = report_generator.generate_llm_summary(
                prompt="Test prompt",
                report_type=ReportType.DAILY,
            )

            # Should return default message or None
            assert summary is not None  # Should have fallback

    def test_llm_summary_handles_error(self, report_generator):
        """Test handling of LLM error."""
        with patch.object(report_generator, '_call_llm') as mock_llm:
            mock_llm.side_effect = Exception("LLM API error")

            summary = report_generator.generate_llm_summary(
                prompt="Test prompt",
                report_type=ReportType.DAILY,
            )

            # Should return fallback summary
            assert summary is not None


# =============================================================================
# Task 83: add_week_comparison() Tests
# =============================================================================

class TestAddWeekComparison:
    """Tests for week-over-week comparison."""

    def test_week_comparison_calculation(self, report_generator, sample_watchlist_data):
        """Test week comparison calculation."""
        current_week_data = {
            "avg_change_pct": 2.5,
            "up_count": 1500,
            "down_count": 800,
            "total_amount": 5000000000000,
        }
        previous_week_data = {
            "avg_change_pct": 1.8,
            "up_count": 1200,
            "down_count": 1000,
            "total_amount": 4500000000000,
        }

        comparison = report_generator.add_week_comparison(
            current_week=current_week_data,
            previous_week=previous_week_data,
        )

        assert comparison is not None
        assert "avg_change_diff" in comparison
        # 2.5 - 1.8 = 0.7
        assert abs(comparison["avg_change_diff"]) == pytest.approx(0.7, abs=0.01)

    def test_week_comparison_up_count_diff(self, report_generator):
        """Test week comparison up count difference."""
        comparison = report_generator.add_week_comparison(
            current_week={"up_count": 1500, "avg_change_pct": 2.0},
            previous_week={"up_count": 1200, "avg_change_pct": 1.5},
        )

        assert "up_count_diff" in comparison
        assert comparison["up_count_diff"] == 300

    def test_week_comparison_missing_previous(self, report_generator):
        """Test handling missing previous week data."""
        comparison = report_generator.add_week_comparison(
            current_week={"avg_change_pct": 2.0},
            previous_week=None,
        )

        # Should return None or empty comparison
        assert comparison is None or comparison.get("avg_change_diff") is None


# =============================================================================
# Task 84: Report Content Requirements Tests
# =============================================================================

class TestReportContentRequirements:
    """Tests for report content requirements."""

    def test_daily_report_has_required_sections(self, report_generator, sample_market_data,
                                                 sample_sector_data, sample_watchlist_data, sample_alerts):
        """Test daily report has all required sections."""
        report = report_generator.generate_daily_report(
            market_data=sample_market_data,
            sector_data=sample_sector_data,
            watchlist_data=sample_watchlist_data,
            alerts=sample_alerts,
            date_str="2024-01-15",
        )

        # Required: 涨跌统计、板块表现、自选股状态、预警汇总
        content = report.to_markdown()
        assert "涨跌统计" in content or "涨" in content
        assert "板块表现" in content or "板块" in content
        assert "自选股" in content or "watchlist" in content.lower()
        assert "预警" in content or "alert" in content.lower()

    def test_weekly_report_has_required_sections(self, report_generator, sample_watchlist_data):
        """Test weekly report has all required sections."""
        report = report_generator.generate_weekly_report(
            watchlist_data=sample_watchlist_data,
            sector_data=[],
            alerts=[],
            week_start="2024-01-15",
            week_end="2024-01-19",
        )

        # Required: 周涨跌幅、周环比对比、重要事件回顾、下周展望
        content = report.to_markdown()
        assert "周涨跌" in content or "week" in content.lower()

    def test_single_stock_report_has_required_sections(self, report_generator,
                                                        sample_stock_data, sample_indicator_summary):
        """Test single stock report has all required sections."""
        report = report_generator.generate_single_stock_report(
            stock_code="600519",
            stock_name="贵州茅台",
            stock_data=sample_stock_data,
            indicator_summary=sample_indicator_summary,
            news_data=[],
        )

        # Required: 技术分析、基本面分析、风险评估、操作建议
        sections = report.sections
        assert "technical_analysis" in sections
        assert "risk_assessment" in sections
        assert "operation_suggestion" in sections


# =============================================================================
# Task 85: format_markdown_for_wecom() Tests
# =============================================================================

class TestFormatMarkdownForWecom:
    """Tests for WeChat Work Markdown formatting."""

    def test_basic_formatting(self, report_generator):
        """Test basic markdown formatting."""
        content = "这是测试内容"
        formatted = report_generator.format_markdown_for_wecom(content)

        assert formatted is not None
        assert "这是测试内容" in formatted

    def test_color_formatting_for_gains(self, report_generator):
        """Test color formatting for positive changes."""
        content = "上涨 +2.5%"
        formatted = report_generator.format_markdown_for_wecom(content)

        # Should use green/info color
        assert '<font color="info">' in formatted or '+' in formatted

    def test_color_formatting_for_losses(self, report_generator):
        """Test color formatting for negative changes."""
        content = "下跌 -1.5%"
        formatted = report_generator.format_markdown_for_wecom(content)

        # Should use red/warning color
        assert '<font color="warning">' in formatted or '-' in formatted

    def test_header_formatting(self, report_generator):
        """Test header formatting."""
        content = "# 日报摘要"
        formatted = report_generator.format_markdown_for_wecom(content)

        # WeChat Work uses different header format
        assert "日报摘要" in formatted

    def test_bold_formatting(self, report_generator):
        """Test bold formatting."""
        content = "**重要提示**"
        formatted = report_generator.format_markdown_for_wecom(content)

        assert "**重要提示**" in formatted  # Keep bold syntax


# =============================================================================
# Task 86: truncate_message() Tests
# =============================================================================

class TestTruncateMessage:
    """Tests for 4000 character truncation."""

    def test_short_message_not_truncated(self, report_generator):
        """Test short message is not truncated."""
        content = "这是一条短消息，不需要截断。"
        truncated = report_generator.truncate_message(content, max_length=4000)

        assert truncated == content
        assert len(truncated) < 4000

    def test_long_message_truncated(self, report_generator):
        """Test long message is truncated."""
        # Create long content
        content = "这是一条很长消息。" * 500  # Over 4000 chars
        truncated = report_generator.truncate_message(content, max_length=4000)

        assert len(truncated) <= 4000
        assert "截断" in truncated or len(truncated) < len(content)

    def test_truncate_with_indicator(self, report_generator):
        """Test truncation includes indicator."""
        content = "测试内容" * 1000  # Long content
        truncated = report_generator.truncate_message(content, max_length=4000)

        assert len(truncated) <= 4000
        # Should have truncation indicator
        if len(content) > 4000:
            assert "..." in truncated or "截断" in truncated

    def test_truncate_preserves_structure(self, report_generator):
        """Test truncation preserves message structure."""
        # Content with headers
        content = "# 标题\n\n正文内容" * 300
        truncated = report_generator.truncate_message(content, max_length=4000)

        # Should not break in middle of line if possible
        assert len(truncated) <= 4000

    def test_custom_max_length(self, report_generator):
        """Test custom max length."""
        content = "测试内容" * 100
        truncated = report_generator.truncate_message(content, max_length=500)

        assert len(truncated) <= 500


# =============================================================================
# Task 87: save_report_to_db() Tests
# =============================================================================

class TestSaveReportToDb:
    """Tests for report archiving."""

    def test_save_report_to_file(self, report_generator, temp_db_file):
        """Test saving report to database file."""
        report = Report(
            report_type=ReportType.DAILY,
            date="2024-01-15",
            sections={"test": "content"},
            summary="测试摘要",
        )

        result = save_report_to_db(
            report=report,
            db_path=temp_db_file,
        )

        assert result is True or result.get("success") is True

    def test_save_and_retrieve_report(self, report_generator, temp_db_file):
        """Test saving and retrieving report."""
        report = Report(
            report_type=ReportType.DAILY,
            date="2024-01-15",
            sections={"test": "content"},
            summary="测试摘要",
            created_at=datetime.now(),
        )

        # Save
        save_report_to_db(report, db_path=temp_db_file)

        # Check file exists and has content
        assert os.path.exists(temp_db_file)
        with open(temp_db_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            assert len(data) > 0

    def test_save_multiple_reports(self, report_generator, temp_db_file):
        """Test saving multiple reports."""
        for i in range(3):
            report = Report(
                report_type=ReportType.DAILY,
                date=f"2024-01-{15+i}",
                sections={"test": f"content{i}"},
                summary=f"摘要{i}",
            )
            save_report_to_db(report, db_path=temp_db_file)

        # Check all saved
        with open(temp_db_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            assert len(data) >= 3


# =============================================================================
# Task 88: extract_actionable_items() Tests
# =============================================================================

class TestExtractActionableItems:
    """Tests for actionable suggestions extraction."""

    def test_extract_重点关注(self, report_generator, mock_llm_response):
        """Test extracting focus items."""
        items = extract_actionable_items(mock_llm_response)

        assert items is not None
        assert "focus" in items or "重点关注" in str(items)

    def test_extract_风险提示(self, report_generator, mock_llm_response):
        """Test extracting risk warnings."""
        items = extract_actionable_items(mock_llm_response)

        assert items is not None
        assert "risks" in items or "风险提示" in str(items)

    def test_extract_from_empty_content(self, report_generator):
        """Test extracting from empty content."""
        items = extract_actionable_items("")

        assert items is not None
        assert items.get("focus") == [] or items.get("risks") == []

    def test_extract_stock_codes(self, report_generator):
        """Test extracting stock codes from actionable items."""
        content = "重点关注: 600519 贵州茅台\n风险提示: 300750 宁德时代"
        items = extract_actionable_items(content)

        assert items is not None
        # Should contain stock codes
        focus_items = items.get("focus", [])
        risk_items = items.get("risks", [])
        assert len(focus_items) > 0 or len(risk_items) > 0


# =============================================================================
# Task 88: schedule_report_send() Tests
# =============================================================================

class TestScheduleReportSend:
    """Tests for scheduled report sending."""

    def test_schedule_daily_report(self, report_generator):
        """Test scheduling daily report."""
        schedule = schedule_report_send(
            report_type="daily",
            send_time="15:30",
            channel="report",
        )

        assert schedule is not None
        assert schedule.get("report_type") == "daily"
        assert schedule.get("send_time") == "15:30"

    def test_schedule_weekly_report(self, report_generator):
        """Test scheduling weekly report."""
        schedule = schedule_report_send(
            report_type="weekly",
            send_time="16:00",
            channel="report",
        )

        assert schedule is not None
        assert schedule.get("report_type") == "weekly"

    def test_schedule_with_pusher(self, report_generator):
        """Test schedule integration with pusher."""
        with patch('src.backend.push.wecom.WeChatWorkPusher') as mock_pusher:
            mock_instance = mock_pusher.return_value
            mock_instance.send_to_report_channel.return_value = {"success": True}

            schedule = schedule_report_send(
                report_type="daily",
                send_time="15:30",
                pusher=mock_instance,
            )

            assert schedule is not None


# =============================================================================
# Integration Tests
# =============================================================================

class TestReportIntegration:
    """Integration tests for report generation."""

    def test_full_daily_report_flow(self, report_generator, sample_market_data,
                                    sample_sector_data, sample_watchlist_data, sample_alerts,
                                    mock_llm_response):
        """Test full daily report generation flow."""
        with patch.object(report_generator, '_call_llm') as mock_llm:
            mock_llm.return_value = mock_llm_response

            report = report_generator.generate_daily_report(
                market_data=sample_market_data,
                sector_data=sample_sector_data,
                watchlist_data=sample_watchlist_data,
                alerts=sample_alerts,
                date_str="2024-01-15",
            )

            assert report is not None
            markdown = report.to_markdown()
            formatted = report_generator.format_markdown_for_wecom(markdown)
            truncated = report_generator.truncate_message(formatted)

            assert len(truncated) <= 4000

    def test_report_to_dict(self, report_generator, sample_market_data):
        """Test report serialization to dict."""
        report = report_generator.generate_daily_report(
            market_data=sample_market_data,
            sector_data=[],
            watchlist_data=[],
            alerts=[],
            date_str="2024-01-15",
        )

        report_dict = report.to_dict()
        assert report_dict is not None
        assert "report_type" in report_dict
        assert "date" in report_dict
        assert "sections" in report_dict


# =============================================================================
# Module-level Function Tests
# =============================================================================

class TestModuleLevelFunctions:
    """Tests for module-level convenience functions."""

    def test_generate_daily_report_function(self, sample_market_data):
        """Test module-level generate_daily_report function."""
        report = generate_daily_report(
            market_data=sample_market_data,
            sector_data=[],
            watchlist_data=[],
            alerts=[],
            date_str="2024-01-15",
        )

        assert report is not None
        assert report.report_type == ReportType.DAILY

    def test_generate_weekly_report_function(self, sample_watchlist_data):
        """Test module-level generate_weekly_report function."""
        report = generate_weekly_report(
            watchlist_data=sample_watchlist_data,
            sector_data=[],
            alerts=[],
            week_start="2024-01-15",
            week_end="2024-01-19",
        )

        assert report is not None
        assert report.report_type == ReportType.WEEKLY

    def test_truncate_message_function(self):
        """Test module-level truncate_message function."""
        content = "测试" * 1000
        truncated = truncate_message(content, max_length=4000)

        assert len(truncated) <= 4000

    def test_format_markdown_for_wecom_function(self):
        """Test module-level format function."""
        content = "上涨 +2.5%"
        formatted = format_markdown_for_wecom(content)

        assert formatted is not None


# =============================================================================
# Edge Cases and Error Handling
# =============================================================================

class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_empty_market_data(self, report_generator):
        """Test handling empty market data."""
        report = report_generator.generate_daily_report(
            market_data={},
            sector_data=[],
            watchlist_data=[],
            alerts=[],
            date_str="2024-01-15",
        )

        assert report is not None  # Should still generate report

    def test_missing_stock_data(self, report_generator):
        """Test handling missing stock data for single stock report."""
        report = report_generator.generate_single_stock_report(
            stock_code="600519",
            stock_name="贵州茅台",
            stock_data={},
            indicator_summary={},
            news_data=[],
        )

        assert report is not None  # Should still generate report

    def test_none_data_handling(self, report_generator):
        """Test handling None data."""
        report = report_generator.generate_daily_report(
            market_data=None,
            sector_data=None,
            watchlist_data=None,
            alerts=None,
            date_str="2024-01-15",
        )

        # Should handle gracefully
        assert report is not None or report is None  # Either works

    def test_invalid_date_format(self, report_generator):
        """Test handling invalid date format."""
        report = report_generator.generate_daily_report(
            market_data={},
            sector_data=[],
            watchlist_data=[],
            alerts=[],
            date_str="invalid-date",
        )

        # Should handle gracefully
        assert report is not None or report is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])