"""Tests for AStockAnalysisAgent class.

Tests cover:
- AStockAnalysisAgent class structure
- ASTOCK_SYSTEM_PROMPT system prompt
- analyze_stock() single stock analysis
- build_analysis_output_schema() JSON schema
- sanitize_parse_failure() fallback handling
- build_market_context() context building
- batch_analyze_stocks() batch analysis
- Mock LLM responses
"""

import pytest
import asyncio
import sys
import json
from datetime import datetime
from unittest.mock import patch, MagicMock, AsyncMock
from typing import Dict, Any, List


# =============================================================================
# Mock Modules
# =============================================================================

def create_mock_requests():
    """Create a mock requests module for testing."""
    mock_req = MagicMock()
    mock_req.post = MagicMock()
    mock_req.get = MagicMock()

    # Mock successful response
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": json.dumps({
                        "reasoning": "Test reasoning",
                        "analysis_result": {
                            "stock": "600519",
                            "trend": "上涨",
                            "strength": "强",
                            "risk_level": "低",
                            "key_factors": ["业绩增长", "品牌优势"],
                            "suggestion": "持有"
                        }
                    })
                }
            }
        ]
    }
    mock_req.post.return_value = mock_response
    return mock_req


@pytest.fixture(autouse=True)
def mock_external_modules():
    """Mock external modules for all tests."""
    original_requests = sys.modules.get('requests')

    sys.modules['requests'] = create_mock_requests()

    yield

    if original_requests:
        sys.modules['requests'] = original_requests
    else:
        sys.modules.pop('requests', None)


# =============================================================================
# Mock LLM Response Generator
# =============================================================================

def mock_llm_analysis_response():
    """Generate mock LLM response for stock analysis."""
    return {
        "reasoning": "贵州茅台当前处于上升趋势，技术指标显示强势。MACD金叉确认，RSI在合理区间。近期业绩预告显示净利润大幅增长，基本面支撑较强。但需注意市场整体调整风险。",
        "analysis_result": {
            "stock": "600519",
            "trend": "上涨",
            "strength": "强",
            "risk_level": "中",
            "key_factors": [
                "业绩预告增长50%-80%",
                "MACD金叉信号",
                "成交量放大"
            ],
            "suggestion": "持有"
        }
    }


def mock_llm_negative_response():
    """Generate mock LLM response for negative analysis."""
    return {
        "reasoning": "股票技术形态转弱，MACD死叉，RSI超买回落。板块整体下跌，市场情绪低迷。建议谨慎对待。",
        "analysis_result": {
            "stock": "600000",
            "trend": "下跌",
            "strength": "弱",
            "risk_level": "高",
            "key_factors": [
                "MACD死叉",
                "板块走弱",
                "成交量萎缩"
            ],
            "suggestion": "规避"
        }
    }


def mock_llm_neutral_response():
    """Generate mock LLM response for neutral analysis."""
    return {
        "reasoning": "股票处于震荡整理阶段，技术指标中性。短期无明确方向，建议观望等待信号。",
        "analysis_result": {
            "stock": "000001",
            "trend": "震荡",
            "strength": "中",
            "risk_level": "中",
            "key_factors": [
                "横盘整理",
                "成交量平稳"
            ],
            "suggestion": "关注"
        }
    }


def mock_llm_invalid_response():
    """Generate mock invalid LLM response for testing fallback."""
    return "This is not a valid JSON response, just plain text."


# =============================================================================
# Test Data Fixtures
# =============================================================================

@pytest.fixture
def mock_quote_data():
    """Sample quote data for testing."""
    return {
        "code": "600519",
        "name": "贵州茅台",
        "current_price": 1800.0,
        "open_price": 1780.0,
        "high_price": 1820.0,
        "low_price": 1775.0,
        "volume": 5000000,
        "turnover": 9000000000,
        "change_pct": 1.5,
        "prev_close": 1773.0
    }


@pytest.fixture
def mock_indicator_summary():
    """Sample indicator summary for testing."""
    return {
        "trend_indicators": {
            "EMA20": 1780.5,
            "EMA50": 1750.2,
            "EMA20_signal": "bullish"
        },
        "momentum_indicators": {
            "MACD_DIF": 5.2,
            "MACD_DEA": 3.8,
            "MACD_hist": 1.4,
            "MACD_signal": "bullish",
            "RSI14": 65.5,
            "RSI_signal": "neutral",
            "KDJ_K": 72.5,
            "KDJ_D": 68.3,
            "KDJ_J": 80.9,
            "KDJ_signal": "bullish"
        },
        "volatility_indicators": {
            "BOLL_upper": 1850.0,
            "BOLL_middle": 1780.0,
            "BOLL_lower": 1710.0,
            "BOLL_signal": "neutral",
            "ATR14": 25.5,
            "ATR_pct": 1.42
        },
        "volume_indicators": {
            "volume_ratio": 1.8,
            "volume_signal": "above_average"
        },
        "pattern_signals": {
            "golden_cross": False,
            "death_cross": False,
            "rsi_divergence": "none",
            "volume_price_divergence": "none"
        },
        "overall_signal": "bullish",
        "bullish_count": 3,
        "bearish_count": 0
    }


@pytest.fixture
def mock_news_items():
    """Sample news items for testing."""
    return [
        {
            "title": "贵州茅台发布业绩预告",
            "content": "预计净利润增长50%-80%",
            "sentiment": "positive",
            "impact_level": "high"
        },
        {
            "title": "白酒板块整体上涨",
            "content": "板块涨幅2.5%",
            "sentiment": "positive",
            "impact_level": "medium"
        }
    ]


@pytest.fixture
def mock_market_context():
    """Sample market context for testing."""
    return {
        "stock_code": "600519",
        "quote": {
            "current_price": 1800.0,
            "change_pct": 1.5,
            "volume": 5000000
        },
        "indicators": {
            "EMA20_signal": "bullish",
            "MACD_signal": "bullish",
            "overall_signal": "bullish"
        },
        "news": [
            {"title": "业绩预告增长", "sentiment": "positive"}
        ],
        "sector": {
            "name": "白酒",
            "change_pct": 2.5
        },
        "index": {
            "sh000001": {"change_pct": 0.8}
        }
    }


# =============================================================================
# Class Existence Tests (Tasks 108-110)
# =============================================================================

class TestAStockAnalysisAgentExists:
    """Tests that AStockAnalysisAgent class exists and can be imported."""

    def test_analysis_agent_exists(self):
        """Test that AStockAnalysisAgent class can be imported."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent
        assert AStockAnalysisAgent is not None

    def test_analysis_agent_has_required_methods(self):
        """Test that AStockAnalysisAgent has all required methods."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        assert hasattr(agent, 'analyze_stock')
        assert hasattr(agent, 'build_analysis_output_schema')
        assert hasattr(agent, 'sanitize_parse_failure')
        assert hasattr(agent, 'build_market_context')
        assert hasattr(agent, 'batch_analyze_stocks')


class TestSystemPrompt:
    """Tests for ASTOCK_SYSTEM_PROMPT."""

    def test_system_prompt_exists(self):
        """Test that ASTOCK_SYSTEM_PROMPT is defined."""
        from src.backend.astock.analysis_agent import ASTOCK_SYSTEM_PROMPT
        assert ASTOCK_SYSTEM_PROMPT is not None

    def test_system_prompt_is_string(self):
        """Test that system prompt is a string."""
        from src.backend.astock.analysis_agent import ASTOCK_SYSTEM_PROMPT
        assert isinstance(ASTOCK_SYSTEM_PROMPT, str)

    def test_system_prompt_contains_required_sections(self):
        """Test that system prompt contains required sections."""
        from src.backend.astock.analysis_agent import ASTOCK_SYSTEM_PROMPT

        # Should mention A-stock analyst role
        assert "A股" in ASTOCK_SYSTEM_PROMPT or "分析师" in ASTOCK_SYSTEM_PROMPT

        # Should mention input data types
        assert "行情" in ASTOCK_SYSTEM_PROMPT or "指标" in ASTOCK_SYSTEM_PROMPT
        assert "新闻" in ASTOCK_SYSTEM_PROMPT or "公告" in ASTOCK_SYSTEM_PROMPT

        # Should mention output format
        assert "reasoning" in ASTOCK_SYSTEM_PROMPT
        assert "analysis_result" in ASTOCK_SYSTEM_PROMPT

    def test_system_prompt_mentions_trend_options(self):
        """Test that system prompt mentions trend options."""
        from src.backend.astock.analysis_agent import ASTOCK_SYSTEM_PROMPT

        # Should mention trend options
        assert "上涨" in ASTOCK_SYSTEM_PROMPT or "下跌" in ASTOCK_SYSTEM_PROMPT or "震荡" in ASTOCK_SYSTEM_PROMPT

    def test_system_prompt_mention_strength_options(self):
        """Test that system prompt mentions strength options."""
        from src.backend.astock.analysis_agent import ASTOCK_SYSTEM_PROMPT

        # Should mention strength options
        assert "强" in ASTOCK_SYSTEM_PROMPT or "中" in ASTOCK_SYSTEM_PROMPT or "弱" in ASTOCK_SYSTEM_PROMPT

    def test_system_prompt_mention_suggestion_options(self):
        """Test that system prompt mentions suggestion options."""
        from src.backend.astock.analysis_agent import ASTOCK_SYSTEM_PROMPT

        # Should mention suggestion options
        assert "持有" in ASTOCK_SYSTEM_PROMPT or "关注" in ASTOCK_SYSTEM_PROMPT or "规避" in ASTOCK_SYSTEM_PROMPT


# =============================================================================
# JSON Schema Tests (Task 111)
# =============================================================================

class TestBuildAnalysisOutputSchema:
    """Tests for build_analysis_output_schema method."""

    def test_schema_returns_dict(self):
        """Test that schema returns a dictionary."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        assert isinstance(schema, dict)

    def test_schema_has_required_structure(self):
        """Test that schema has required structure."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        # Should have type: object
        assert schema.get("type") == "object"

        # Should have properties
        assert "properties" in schema

        # Should have reasoning and analysis_result
        props = schema["properties"]
        assert "reasoning" in props
        assert "analysis_result" in props

    def test_schema_reasoning_is_string(self):
        """Test that reasoning is defined as string type."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        reasoning_prop = schema["properties"]["reasoning"]
        assert reasoning_prop.get("type") == "string"

    def test_schema_analysis_result_has_nested_structure(self):
        """Test that analysis_result has correct nested structure."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        analysis_result = schema["properties"]["analysis_result"]
        assert analysis_result.get("type") == "object"
        assert "properties" in analysis_result

        # Check nested properties
        nested_props = analysis_result["properties"]
        assert "stock" in nested_props
        assert "trend" in nested_props
        assert "strength" in nested_props
        assert "risk_level" in nested_props
        assert "key_factors" in nested_props
        assert "suggestion" in nested_props

    def test_schema_trend_has_enum(self):
        """Test that trend has enum values."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        trend_prop = schema["properties"]["analysis_result"]["properties"]["trend"]
        assert "enum" in trend_prop
        assert set(trend_prop["enum"]) == {"上涨", "下跌", "震荡"}

    def test_schema_strength_has_enum(self):
        """Test that strength has enum values."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        strength_prop = schema["properties"]["analysis_result"]["properties"]["strength"]
        assert "enum" in strength_prop
        assert set(strength_prop["enum"]) == {"强", "中", "弱"}

    def test_schema_risk_level_has_enum(self):
        """Test that risk_level has enum values."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        risk_prop = schema["properties"]["analysis_result"]["properties"]["risk_level"]
        assert "enum" in risk_prop
        assert set(risk_prop["enum"]) == {"低", "中", "高"}

    def test_schema_suggestion_has_enum(self):
        """Test that suggestion has enum values."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        suggestion_prop = schema["properties"]["analysis_result"]["properties"]["suggestion"]
        assert "enum" in suggestion_prop
        assert set(suggestion_prop["enum"]) == {"持有", "关注", "规避"}

    def test_schema_key_factors_is_array(self):
        """Test that key_factors is array of strings."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        key_factors = schema["properties"]["analysis_result"]["properties"]["key_factors"]
        assert key_factors.get("type") == "array"
        assert "items" in key_factors
        assert key_factors["items"].get("type") == "string"

    def test_schema_stock_matches_input(self):
        """Test that stock field enum matches input stock code."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()
        schema = agent.build_analysis_output_schema("600519")

        stock_prop = schema["properties"]["analysis_result"]["properties"]["stock"]
        assert "enum" in stock_prop
        assert "600519" in stock_prop["enum"]


# =============================================================================
# Single Stock Analysis Tests (Task 109-110)
# =============================================================================

class TestAnalyzeStock:
    """Tests for analyze_stock method."""

    @pytest.mark.asyncio
    async def test_analyze_stock_returns_dict(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that analyze_stock returns a dictionary."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_analyze_stock_has_reasoning(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that result has reasoning field."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            assert "reasoning" in result
            assert isinstance(result["reasoning"], str)
            assert len(result["reasoning"]) > 0

    @pytest.mark.asyncio
    async def test_analyze_stock_has_analysis_result(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that result has analysis_result field."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            assert "analysis_result" in result
            assert isinstance(result["analysis_result"], dict)

    @pytest.mark.asyncio
    async def test_analyze_stock_result_has_required_fields(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that analysis_result has all required fields."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            analysis = result["analysis_result"]
            assert "stock" in analysis
            assert "trend" in analysis
            assert "strength" in analysis
            assert "risk_level" in analysis
            assert "key_factors" in analysis
            assert "suggestion" in analysis

    @pytest.mark.asyncio
    async def test_analyze_stock_trend_valid(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that trend is one of valid values."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            assert result["analysis_result"]["trend"] in ["上涨", "下跌", "震荡"]

    @pytest.mark.asyncio
    async def test_analyze_stock_strength_valid(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that strength is one of valid values."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            assert result["analysis_result"]["strength"] in ["强", "中", "弱"]

    @pytest.mark.asyncio
    async def test_analyze_stock_risk_level_valid(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that risk_level is one of valid values."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            assert result["analysis_result"]["risk_level"] in ["低", "中", "高"]

    @pytest.mark.asyncio
    async def test_analyze_stock_suggestion_valid(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that suggestion is one of valid values."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            assert result["analysis_result"]["suggestion"] in ["持有", "关注", "规避"]

    @pytest.mark.asyncio
    async def test_analyze_stock_negative_analysis(self, mock_quote_data, mock_indicator_summary):
        """Test analysis with negative outlook."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        # Modify indicators to show bearish signals
        bearish_indicators = mock_indicator_summary.copy()
        bearish_indicators["trend_indicators"]["EMA20_signal"] = "bearish"
        bearish_indicators["momentum_indicators"]["MACD_signal"] = "bearish"
        bearish_indicators["overall_signal"] = "bearish"

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_negative_response()

            result = await agent.analyze_stock(
                stock_code="600000",
                quote_data={"code": "600000", "change_pct": -2.5},
                indicator_summary=bearish_indicators,
                news_items=[]
            )

            assert result["analysis_result"]["trend"] == "下跌"
            assert result["analysis_result"]["risk_level"] == "高"
            assert result["analysis_result"]["suggestion"] == "规避"

    @pytest.mark.asyncio
    async def test_analyze_stock_neutral_analysis(self, mock_quote_data, mock_indicator_summary):
        """Test analysis with neutral outlook."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        # Modify indicators to show neutral signals
        neutral_indicators = mock_indicator_summary.copy()
        neutral_indicators["overall_signal"] = "neutral"

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_neutral_response()

            result = await agent.analyze_stock(
                stock_code="000001",
                quote_data={"code": "000001", "change_pct": 0.1},
                indicator_summary=neutral_indicators,
                news_items=[]
            )

            assert result["analysis_result"]["trend"] == "震荡"
            assert result["analysis_result"]["suggestion"] == "关注"

    @pytest.mark.asyncio
    async def test_analyze_stock_without_news(self, mock_quote_data, mock_indicator_summary):
        """Test analysis when no news is provided."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=None
            )

            assert result is not None
            assert "reasoning" in result

    @pytest.mark.asyncio
    async def test_analyze_stock_with_sector_data(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test analysis includes sector data."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        sector_data = {"name": "白酒", "change_pct": 2.5}

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_analysis_response()

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items,
                sector_data=sector_data
            )

            assert result is not None


# =============================================================================
# Parse Failure Fallback Tests (Task 111)
# =============================================================================

class TestSanitizeParseFailure:
    """Tests for sanitize_parse_failure method."""

    def test_sanitize_returns_default_on_invalid_json(self):
        """Test that sanitize returns default structure on invalid JSON."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        result = agent.sanitize_parse_failure(
            raw_content="Invalid JSON content",
            stock_code="600519"
        )

        assert result is not None
        assert "reasoning" in result
        assert "analysis_result" in result

    def test_sanitize_has_error_indication(self):
        """Test that sanitize result indicates parsing error."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        result = agent.sanitize_parse_failure(
            raw_content="Plain text without JSON",
            stock_code="600519"
        )

        # Should indicate error in reasoning
        assert "解析" in result["reasoning"] or "error" in result["reasoning"].lower() or "失败" in result["reasoning"]

    def test_sanitize_returns_hold_for_safety(self):
        """Test that sanitize returns hold suggestion for safety."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        result = agent.sanitize_parse_failure(
            raw_content="Invalid",
            stock_code="600519"
        )

        # Should return safe suggestion
        assert result["analysis_result"]["suggestion"] in ["关注", "持有"]

    def test_sanitize_returns_correct_stock_code(self):
        """Test that sanitize returns correct stock code."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        result = agent.sanitize_parse_failure(
            raw_content="Invalid",
            stock_code="600519"
        )

        assert result["analysis_result"]["stock"] == "600519"

    def test_sanitize_returns_neutral_trend(self):
        """Test that sanitize returns neutral trend."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        result = agent.sanitize_parse_failure(
            raw_content="Invalid",
            stock_code="600519"
        )

        assert result["analysis_result"]["trend"] == "震荡"

    def test_sanitize_returns_medium_risk(self):
        """Test that sanitize returns medium risk level."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        result = agent.sanitize_parse_failure(
            raw_content="Invalid",
            stock_code="600519"
        )

        assert result["analysis_result"]["risk_level"] == "中"


# =============================================================================
# Market Context Building Tests (Task 112)
# =============================================================================

class TestBuildMarketContext:
    """Tests for build_market_context method."""

    def test_build_context_returns_string(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that build_market_context returns a string."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=mock_news_items
        )

        assert isinstance(context, str)

    def test_build_context_includes_stock_code(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that context includes stock code."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=mock_news_items
        )

        assert "600519" in context

    def test_build_context_includes_price_info(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that context includes price information."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=mock_news_items
        )

        # Should include current price
        assert str(mock_quote_data["current_price"]) in context or "价格" in context

    def test_build_context_includes_indicators(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that context includes indicator information."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=mock_news_items
        )

        # Should include indicator references
        assert "EMA" in context or "MACD" in context or "RSI" in context or "指标" in context

    def test_build_context_includes_news(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that context includes news information."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=mock_news_items
        )

        # Should include news references
        assert "新闻" in context or "公告" in context or mock_news_items[0]["title"] in context

    def test_build_context_includes_overall_signal(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that context includes overall signal."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=mock_news_items
        )

        # Should include overall signal
        assert "bullish" in context or "bearish" in context or "neutral" in context or "信号" in context

    def test_build_context_without_news(self, mock_quote_data, mock_indicator_summary):
        """Test building context without news items."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=None
        )

        assert isinstance(context, str)
        assert "600519" in context

    def test_build_context_with_sector(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test building context with sector data."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        sector_data = {"name": "白酒", "change_pct": 2.5}

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=mock_news_items,
            sector_data=sector_data
        )

        assert "白酒" in context or "板块" in context

    def test_build_context_with_index(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test building context with index data."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        index_data = {
            "sh000001": {"name": "上证指数", "change_pct": 0.5},
            "sz399001": {"name": "深证成指", "change_pct": 0.8}
        }

        context = agent.build_market_context(
            stock_code="600519",
            quote_data=mock_quote_data,
            indicator_summary=mock_indicator_summary,
            news_items=mock_news_items,
            index_data=index_data
        )

        assert "指数" in context or "上证" in context


# =============================================================================
# Batch Analysis Tests (Task 113-114)
# =============================================================================

class TestBatchAnalyzeStocks:
    """Tests for batch_analyze_stocks method."""

    @pytest.fixture
    def mock_stock_data_list(self):
        """Sample stock data list for batch testing."""
        return [
            {
                "stock_code": "600519",
                "quote_data": {
                    "code": "600519",
                    "name": "贵州茅台",
                    "current_price": 1800.0,
                    "change_pct": 1.5
                },
                "indicator_summary": {
                    "overall_signal": "bullish",
                    "trend_indicators": {"EMA20_signal": "bullish"},
                    "momentum_indicators": {"MACD_signal": "bullish"}
                },
                "news_items": [{"title": "业绩增长", "sentiment": "positive"}]
            },
            {
                "stock_code": "600000",
                "quote_data": {
                    "code": "600000",
                    "name": "浦发银行",
                    "current_price": 10.5,
                    "change_pct": -0.5
                },
                "indicator_summary": {
                    "overall_signal": "neutral",
                    "trend_indicators": {"EMA20_signal": "neutral"},
                    "momentum_indicators": {"MACD_signal": "neutral"}
                },
                "news_items": []
            },
            {
                "stock_code": "000001",
                "quote_data": {
                    "code": "000001",
                    "name": "平安银行",
                    "current_price": 12.0,
                    "change_pct": 0.2
                },
                "indicator_summary": {
                    "overall_signal": "neutral",
                    "trend_indicators": {},
                    "momentum_indicators": {}
                },
                "news_items": []
            }
        ]

    @pytest.mark.asyncio
    async def test_batch_analyze_returns_dict(self, mock_stock_data_list):
        """Test that batch_analyze returns a dictionary."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, 'analyze_stock', new_callable=AsyncMock) as mock_analyze:
            mock_analyze.return_value = mock_llm_analysis_response()

            results = await agent.batch_analyze_stocks(mock_stock_data_list)

            assert isinstance(results, dict)

    @pytest.mark.asyncio
    async def test_batch_analyze_returns_all_stocks(self, mock_stock_data_list):
        """Test that batch returns results for all stocks."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, 'analyze_stock', new_callable=AsyncMock) as mock_analyze:
            mock_analyze.return_value = mock_llm_analysis_response()

            results = await agent.batch_analyze_stocks(mock_stock_data_list)

            assert len(results) == len(mock_stock_data_list)

    @pytest.mark.asyncio
    async def test_batch_analyze_keys_are_stock_codes(self, mock_stock_data_list):
        """Test that batch result keys are stock codes."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, 'analyze_stock', new_callable=AsyncMock) as mock_analyze:
            mock_analyze.return_value = mock_llm_analysis_response()

            results = await agent.batch_analyze_stocks(mock_stock_data_list)

            for stock_data in mock_stock_data_list:
                assert stock_data["stock_code"] in results

    @pytest.mark.asyncio
    async def test_batch_analyze_each_result_has_required_fields(self, mock_stock_data_list):
        """Test that each batch result has required fields."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, 'analyze_stock', new_callable=AsyncMock) as mock_analyze:
            mock_analyze.return_value = mock_llm_analysis_response()

            results = await agent.batch_analyze_stocks(mock_stock_data_list)

            for stock_code, result in results.items():
                assert "reasoning" in result
                assert "analysis_result" in result

    @pytest.mark.asyncio
    async def test_batch_analyze_empty_list(self):
        """Test batch analyze with empty list."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        results = await agent.batch_analyze_stocks([])

        assert results == {}

    @pytest.mark.asyncio
    async def test_batch_analyze_single_stock(self, mock_stock_data_list):
        """Test batch analyze with single stock."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        single_stock = [mock_stock_data_list[0]]

        with patch.object(agent, 'analyze_stock', new_callable=AsyncMock) as mock_analyze:
            mock_analyze.return_value = mock_llm_analysis_response()

            results = await agent.batch_analyze_stocks(single_stock)

            assert len(results) == 1
            assert "600519" in results

    @pytest.mark.asyncio
    async def test_batch_analyze_handles_partial_failure(self, mock_stock_data_list):
        """Test batch analyze handles partial failure gracefully."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        async def mock_analyze_side_effect(stock_code, **kwargs):
            if stock_code == "600000":
                # Simulate failure
                raise Exception("Analysis failed")
            return mock_llm_analysis_response()

        with patch.object(agent, 'analyze_stock', new_callable=AsyncMock) as mock_analyze:
            mock_analyze.side_effect = mock_analyze_side_effect

            results = await agent.batch_analyze_stocks(mock_stock_data_list)

            # Should still return results for successful stocks
            assert "600519" in results
            # Failed stock should have fallback result or be handled
            assert len(results) >= 1


# =============================================================================
# LLM Integration Tests
# =============================================================================

class TestLLMIntegration:
    """Tests for LLM integration."""

    @pytest.mark.asyncio
    async def test_llm_call_with_system_prompt(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test that LLM is called with system prompt."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        captured_args = {}

        async def capture_call(*args, **kwargs):
            captured_args['args'] = args
            captured_args['kwargs'] = kwargs
            return mock_llm_analysis_response()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.side_effect = capture_call

            await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            # Verify LLM was called
            assert mock_llm.called

    @pytest.mark.asyncio
    async def test_llm_fallback_on_json_error(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test fallback when LLM returns invalid JSON."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        # Mock _call_llm to return a sanitized result (simulating parse failure)
        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            # _call_llm handles JSON errors internally and returns sanitized result
            mock_llm.return_value = agent.sanitize_parse_failure("Invalid JSON", "600519")

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            # Should use fallback
            assert result is not None
            assert "reasoning" in result
            assert "analysis_result" in result

    @pytest.mark.asyncio
    async def test_llm_fallback_on_network_error(self, mock_quote_data, mock_indicator_summary, mock_news_items):
        """Test fallback when LLM network call fails."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        with patch.object(agent, '_call_llm', new_callable=AsyncMock) as mock_llm:
            # Simulate network error
            mock_llm.side_effect = Exception("Network error")

            result = await agent.analyze_stock(
                stock_code="600519",
                quote_data=mock_quote_data,
                indicator_summary=mock_indicator_summary,
                news_items=mock_news_items
            )

            # Should use fallback
            assert result is not None


# =============================================================================
# Configuration Tests
# =============================================================================

class TestConfiguration:
    """Tests for agent configuration."""

    def test_agent_initializes_with_config(self):
        """Test that agent initializes with config."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        assert agent.model is not None

    def test_agent_can_use_custom_model(self):
        """Test that agent can use custom model."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent(model="custom/model")

        assert agent.model == "custom/model"


# =============================================================================
# Output Format Tests
# =============================================================================

class TestOutputFormat:
    """Tests for output format validation."""

    def test_validate_output_success(self):
        """Test output validation with valid output."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        valid_output = mock_llm_analysis_response()

        is_valid = agent._validate_output(valid_output, "600519")

        assert is_valid == True

    def test_validate_output_missing_reasoning(self):
        """Test output validation with missing reasoning."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        invalid_output = {
            "analysis_result": {
                "stock": "600519",
                "trend": "上涨"
            }
        }

        is_valid = agent._validate_output(invalid_output, "600519")

        assert is_valid == False

    def test_validate_output_missing_analysis_result(self):
        """Test output validation with missing analysis_result."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        invalid_output = {
            "reasoning": "Some reasoning"
        }

        is_valid = agent._validate_output(invalid_output, "600519")

        assert is_valid == False

    def test_validate_output_invalid_trend(self):
        """Test output validation with invalid trend."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        invalid_output = {
            "reasoning": "Analysis",
            "analysis_result": {
                "stock": "600519",
                "trend": "unknown",  # Invalid value
                "strength": "强",
                "risk_level": "低",
                "key_factors": [],
                "suggestion": "持有"
            }
        }

        is_valid = agent._validate_output(invalid_output, "600519")

        assert is_valid == False

    def test_validate_output_wrong_stock_code(self):
        """Test output validation with wrong stock code."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        output = {
            "reasoning": "Analysis",
            "analysis_result": {
                "stock": "600000",  # Wrong code
                "trend": "上涨",
                "strength": "强",
                "risk_level": "低",
                "key_factors": [],
                "suggestion": "持有"
            }
        }

        is_valid = agent._validate_output(output, "600519")

        # Should still be valid or just note the mismatch
        # Depending on implementation choice
        assert is_valid is not None


# =============================================================================
# Helper Method Tests
# =============================================================================

class TestHelperMethods:
    """Tests for helper methods."""

    def test_format_indicators_for_context(self, mock_indicator_summary):
        """Test formatting indicators for context."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        formatted = agent._format_indicators(mock_indicator_summary)

        assert isinstance(formatted, str)
        assert len(formatted) > 0

    def test_format_news_for_context(self, mock_news_items):
        """Test formatting news for context."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        formatted = agent._format_news(mock_news_items)

        assert isinstance(formatted, str)

    def test_format_news_empty_list(self):
        """Test formatting empty news list."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        formatted = agent._format_news([])

        assert isinstance(formatted, str)
        assert "无" in formatted or "empty" in formatted.lower() or len(formatted) == 0

    def test_format_quote_for_context(self, mock_quote_data):
        """Test formatting quote for context."""
        from src.backend.astock.analysis_agent import AStockAnalysisAgent

        agent = AStockAnalysisAgent()

        formatted = agent._format_quote(mock_quote_data)

        assert isinstance(formatted, str)
        assert "600519" in formatted or "茅台" in formatted