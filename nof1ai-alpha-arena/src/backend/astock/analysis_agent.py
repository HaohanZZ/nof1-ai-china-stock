"""A-Stock Analysis Agent Module.

This module provides LLM-based analysis for A-share market stocks.
It adapts the TradingAgent architecture for A-stock specific analysis,
with a focus on monitoring and reporting rather than trading decisions.

Features:
- A-stock specific system prompt (ASTOCK_SYSTEM_PROMPT)
- JSON Schema for structured output
- Market context building for LLM consumption
- Batch analysis support for multiple stocks
- Parse failure fallback handling

Key Components:
- AStockAnalysisAgent: Main analysis agent class
- ASTOCK_SYSTEM_PROMPT: A-stock specific system prompt
- build_analysis_output_schema(): JSON Schema generator
- sanitize_parse_failure(): Fallback for parsing errors

Author: Agent-LLM
"""

import asyncio
import json
import logging
import requests
from datetime import datetime
from typing import Dict, Any, List, Optional, Literal

from src.backend.config_loader import CONFIG


# =============================================================================
# System Prompt (Task 108-109)
# =============================================================================

ASTOCK_SYSTEM_PROMPT = """你是一位专业的A股分析师，负责监控和分析指定股票池。

你将收到：
- 股票实时行情和技术指标
- 相关新闻和公告摘要
- 板块和市场整体走势

你的任务是提供专业的分析报告，帮助投资者做出决策。

分析框架：
1. 技术面分析：趋势判断、支撑阻力、关键信号
2. 基本面解读：新闻影响、公告解读、市场情绪
3. 风险评估：潜在风险、市场环境、板块联动
4. 投资建议：综合判断后的操作建议

输出格式要求：
- reasoning: 详细分析过程（技术面+基本面+风险评估的完整推理）
- analysis_result: JSON格式的分析结果
  {
    "stock": "股票代码",
    "trend": "上涨|下跌|震荡",
    "strength": "强|中|弱",
    "risk_level": "低|中|高",
    "key_factors": ["关键因素1", "关键因素2", ...],
    "suggestion": "持有|关注|规避"
  }

分析原则：
1. 技术指标服从趋势：上涨趋势中看支撑，下跌趋势中看阻力
2. 量价配合验证：价涨量增为强势，价涨量缩需谨慎
3. 板块联动考量：个股走势需结合板块整体表现
4. 消息面权重：重大公告优先级高于日常新闻
5. 风险优先原则：高风险信号优先提示

重要提示：
- 你只负责分析，不负责交易执行
- 所有建议仅供参考，不构成投资建议
- 请严格遵守输出格式，确保JSON可解析
"""


# =============================================================================
# Exceptions
# =============================================================================

class AnalysisAgentError(Exception):
    """Base exception for analysis agent errors."""
    pass


class LLMParseError(AnalysisAgentError):
    """Raised when LLM response cannot be parsed."""
    pass


class LLMCallError(AnalysisAgentError):
    """Raised when LLM API call fails."""
    pass


# =============================================================================
# AStock Analysis Agent (Tasks 108-114)
# =============================================================================

class AStockAnalysisAgent:
    """LLM-based analysis agent for A-share stocks.

    This agent provides intelligent analysis for A-share market stocks,
    combining technical indicators, news analysis, and market context
    into structured reports suitable for monitoring and alerts.

    Attributes:
        model: LLM model identifier (from config or custom)
        api_key: OpenRouter API key
        base_url: OpenRouter API base URL
        sanitize_model: Model used for parsing fallback

    Methods:
        analyze_stock: Analyze single stock with full context
        batch_analyze_stocks: Analyze multiple stocks efficiently
        build_market_context: Build context string for LLM
        build_analysis_output_schema: Generate JSON Schema
        sanitize_parse_failure: Fallback for parse failures
    """

    def __init__(self, model: Optional[str] = None):
        """Initialize analysis agent.

        Args:
            model: Optional custom LLM model (defaults to config)
        """
        # Use A-stock specific model or default to main LLM model
        self.model = model or CONFIG.get("astock_llm_model") or CONFIG.get("llm_model", "x-ai/grok-4")
        self.api_key = CONFIG.get("openrouter_api_key")
        base = CONFIG.get("openrouter_base_url", "https://openrouter.ai/api/v1")
        self.base_url = f"{base}/chat/completions"
        self.referer = CONFIG.get("openrouter_referer")
        self.app_title = CONFIG.get("openrouter_app_title")

        # Sanitize model for parsing fallback
        self.sanitize_model = CONFIG.get("sanitize_model") or "openai/gpt-4o-mini"

        self.logger = logging.getLogger(self.__class__.__name__)

        # Warn if using free models (may have limitations)
        if ":free" in self.model.lower():
            self.logger.info(
                f"[INFO] Using free model {self.model} - output quality may vary."
            )

    # =========================================================================
    # JSON Schema Builder (Task 111)
    # =========================================================================

    def build_analysis_output_schema(self, stock_code: str) -> Dict[str, Any]:
        """Build JSON Schema for structured LLM output.

        This schema enforces strict output format to ensure
        parseable responses from the LLM.

        Args:
            stock_code: Stock code for schema constraint

        Returns:
            JSON Schema dictionary

        Example:
            >>> agent.build_analysis_output_schema("600519")
            {
                "type": "object",
                "properties": {
                    "reasoning": {"type": "string"},
                    "analysis_result": {...}
                },
                "required": ["reasoning", "analysis_result"]
            }
        """
        schema = {
            "type": "object",
            "properties": {
                "reasoning": {
                    "type": "string",
                    "description": "Detailed analysis process covering technical, fundamental, and risk assessment"
                },
                "analysis_result": {
                    "type": "object",
                    "properties": {
                        "stock": {
                            "type": "string",
                            "enum": [stock_code],
                            "description": "Stock code being analyzed"
                        },
                        "trend": {
                            "type": "string",
                            "enum": ["上涨", "下跌", "震荡"],
                            "description": "Current trend direction"
                        },
                        "strength": {
                            "type": "string",
                            "enum": ["强", "中", "弱"],
                            "description": "Trend strength assessment"
                        },
                        "risk_level": {
                            "type": "string",
                            "enum": ["低", "中", "高"],
                            "description": "Risk level assessment"
                        },
                        "key_factors": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Key factors influencing the analysis"
                        },
                        "suggestion": {
                            "type": "string",
                            "enum": ["持有", "关注", "规避"],
                            "description": "Investment suggestion based on analysis"
                        }
                    },
                    "required": [
                        "stock", "trend", "strength",
                        "risk_level", "key_factors", "suggestion"
                    ],
                    "additionalProperties": False
                }
            },
            "required": ["reasoning", "analysis_result"],
            "additionalProperties": False
        }
        return schema

    # =========================================================================
    # Parse Failure Sanitization (Task 111)
    # =========================================================================

    def sanitize_parse_failure(
        self,
        raw_content: str,
        stock_code: str
    ) -> Dict[str, Any]:
        """Sanitize parse failure with safe default output.

        When LLM response cannot be parsed, this method provides
        a safe, conservative fallback result.

        Args:
            raw_content: Raw LLM response content
            stock_code: Stock code being analyzed

        Returns:
            Default analysis result structure

        Example:
            >>> agent.sanitize_parse_failure("Invalid JSON", "600519")
            {
                "reasoning": "解析失败，无法获取分析结果...",
                "analysis_result": {
                    "stock": "600519",
                    "trend": "震荡",
                    "strength": "中",
                    "risk_level": "中",
                    "key_factors": ["解析失败"],
                    "suggestion": "关注"
                }
            }
        """
        self.logger.warning(f"Parse failure for {stock_code}, using fallback")

        return {
            "reasoning": f"解析失败，无法获取完整分析结果。原始响应: {raw_content[:200]}...",
            "analysis_result": {
                "stock": stock_code,
                "trend": "震荡",  # Conservative: assume neutral trend
                "strength": "中",  # Conservative: medium strength
                "risk_level": "中",  # Conservative: medium risk
                "key_factors": ["解析失败，建议人工复核"],
                "suggestion": "关注"  # Conservative: suggest monitoring
            }
        }

    # =========================================================================
    # Market Context Builder (Task 112)
    # =========================================================================

    def build_market_context(
        self,
        stock_code: str,
        quote_data: Dict[str, Any],
        indicator_summary: Dict[str, Any],
        news_items: Optional[List[Dict[str, Any]]] = None,
        sector_data: Optional[Dict[str, Any]] = None,
        index_data: Optional[Dict[str, Any]] = None,
        current_time: Optional[str] = None
    ) -> str:
        """Build comprehensive market context for LLM analysis.

        Constructs a formatted context string containing all relevant
        market data for the LLM to analyze.

        Args:
            stock_code: Stock code being analyzed
            quote_data: Current quote data (price, volume, change)
            indicator_summary: Technical indicator summary
            news_items: Optional list of related news/announcements
            sector_data: Optional sector/board data
            index_data: Optional market index data
            current_time: Optional current timestamp

        Returns:
            Formatted context string for LLM prompt

        Example:
            >>> context = agent.build_market_context(
                "600519", quote, indicators, news, sector, index
            )
        """
        current_time = current_time or datetime.now().strftime("%Y-%m-%d %H:%M")

        context_parts = [
            f"当前时间: {current_time}",
            f"\n=== 股票行情 ===",
            self._format_quote(quote_data),
            f"\n=== 技术指标 ===",
            self._format_indicators(indicator_summary),
        ]

        # Add news section
        if news_items and len(news_items) > 0:
            context_parts.append(f"\n=== 相关新闻 ===")
            context_parts.append(self._format_news(news_items))
        else:
            context_parts.append(f"\n=== 相关新闻 ===\n暂无相关新闻")

        # Add sector data
        if sector_data:
            context_parts.append(f"\n=== 板块走势 ===")
            sector_name = sector_data.get("name", "未知板块")
            sector_change = sector_data.get("change_pct", 0)
            context_parts.append(f"板块: {sector_name}")
            context_parts.append(f"涨跌幅: {sector_change}%")

        # Add index data
        if index_data:
            context_parts.append(f"\n=== 市场指数 ===")
            for code, idx_data in index_data.items():
                idx_name = idx_data.get("name", code)
                idx_change = idx_data.get("change_pct", 0)
                context_parts.append(f"{idx_name}: {idx_change}%")

        context_parts.append(f"\n=== 请提供分析报告 ===")

        return "\n".join(context_parts)

    def _format_quote(self, quote_data: Dict[str, Any]) -> str:
        """Format quote data for context."""
        if not quote_data:
            return "暂无行情数据"

        lines = []
        lines.append(f"股票代码: {quote_data.get('code', '未知')}")
        lines.append(f"股票名称: {quote_data.get('name', '未知')}")

        price = quote_data.get("current_price", 0)
        change = quote_data.get("change_pct", 0)
        lines.append(f"当前价格: {price}")
        lines.append(f"涨跌幅: {change}%")

        if "volume" in quote_data:
            lines.append(f"成交量: {quote_data['volume']}")
        if "turnover" in quote_data:
            lines.append(f"成交额: {quote_data['turnover']}")

        return "\n".join(lines)

    def _format_indicators(self, indicator_summary: Dict[str, Any]) -> str:
        """Format indicator summary for context."""
        if not indicator_summary:
            return "暂无技术指标"

        lines = []

        # Trend indicators
        trend = indicator_summary.get("trend_indicators", {})
        if trend:
            ema20_signal = trend.get("EMA20_signal", "unknown")
            lines.append(f"EMA20信号: {ema20_signal}")
            if "EMA20" in trend:
                lines.append(f"EMA20值: {trend['EMA20']}")
            if "EMA50" in trend:
                lines.append(f"EMA50值: {trend['EMA50']}")

        # Momentum indicators
        momentum = indicator_summary.get("momentum_indicators", {})
        if momentum:
            macd_signal = momentum.get("MACD_signal", "unknown")
            lines.append(f"MACD信号: {macd_signal}")
            if "RSI14" in momentum:
                lines.append(f"RSI14: {momentum['RSI14']}")
            if "KDJ_signal" in momentum:
                lines.append(f"KDJ信号: {momentum['KDJ_signal']}")

        # Volatility indicators
        volatility = indicator_summary.get("volatility_indicators", {})
        if volatility:
            boll_signal = volatility.get("BOLL_signal", "unknown")
            lines.append(f"布林带信号: {boll_signal}")
            if "ATR_pct" in volatility:
                lines.append(f"ATR波动率: {volatility['ATR_pct']}%")

        # Volume indicators
        volume = indicator_summary.get("volume_indicators", {})
        if volume:
            vol_signal = volume.get("volume_signal", "unknown")
            lines.append(f"量能信号: {vol_signal}")
            if "volume_ratio" in volume:
                lines.append(f"量比: {volume['volume_ratio']}")

        # Pattern signals
        patterns = indicator_summary.get("pattern_signals", {})
        if patterns:
            if patterns.get("golden_cross"):
                lines.append("金叉信号: 检测到金叉")
            if patterns.get("death_cross"):
                lines.append("死叉信号: 检测到死叉")
            rsi_div = patterns.get("rsi_divergence", "none")
            if rsi_div != "none":
                lines.append(f"RSI背离: {rsi_div}")

        # Overall signal
        overall = indicator_summary.get("overall_signal", "neutral")
        lines.append(f"综合信号: {overall}")

        return "\n".join(lines)

    def _format_news(self, news_items: List[Dict[str, Any]]) -> str:
        """Format news items for context."""
        if not news_items:
            return "暂无相关新闻"

        lines = []
        for i, item in enumerate(news_items[:5], 1):  # Limit to 5 items
            title = item.get("title", "无标题")
            sentiment = item.get("sentiment", "unknown")
            impact = item.get("impact_level", "unknown")

            lines.append(f"{i}. {title}")
            lines.append(f"   情绪: {sentiment}, 影响级别: {impact}")

        return "\n".join(lines)

    # =========================================================================
    # Output Validation
    # =========================================================================

    def _validate_output(
        self,
        output: Dict[str, Any],
        stock_code: str
    ) -> bool:
        """Validate LLM output structure.

        Args:
            output: LLM response to validate
            stock_code: Expected stock code

        Returns:
            True if valid, False otherwise
        """
        if not isinstance(output, dict):
            return False

        # Check required top-level fields
        if "reasoning" not in output:
            return False
        if "analysis_result" not in output:
            return False

        result = output["analysis_result"]
        if not isinstance(result, dict):
            return False

        # Check required nested fields
        required_fields = ["stock", "trend", "strength", "risk_level", "key_factors", "suggestion"]
        for field in required_fields:
            if field not in result:
                return False

        # Validate enum values
        if result["trend"] not in ["上涨", "下跌", "震荡"]:
            return False
        if result["strength"] not in ["强", "中", "弱"]:
            return False
        if result["risk_level"] not in ["低", "中", "高"]:
            return False
        if result["suggestion"] not in ["持有", "关注", "规避"]:
            return False

        # Validate key_factors is list
        if not isinstance(result["key_factors"], list):
            return False

        # Stock code can be different if user made a mistake, but we note it
        # (not a strict validation failure)

        return True

    # =========================================================================
    # LLM API Call
    # =========================================================================

    async def _call_llm(
        self,
        stock_code: str,
        context: str
    ) -> Dict[str, Any]:
        """Call LLM API with structured output request.

        Args:
            stock_code: Stock code for schema
            context: Market context string

        Returns:
            Parsed LLM response

        Raises:
            LLMCallError: If API call fails
            LLMParseError: If response cannot be parsed
        """
        messages = [
            {"role": "system", "content": ASTOCK_SYSTEM_PROMPT},
            {"role": "user", "content": context}
        ]

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        if self.referer:
            headers["HTTP-Referer"] = self.referer
        if self.app_title:
            headers["X-Title"] = self.app_title

        schema = self.build_analysis_output_schema(stock_code)

        payload = {
            "model": self.model,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "astock_analysis",
                    "strict": True,
                    "schema": schema
                }
            },
            "temperature": 0.3,  # Lower temperature for more consistent output
        }

        # Log request
        self.logger.info(f"Sending LLM request for {stock_code}")

        try:
            # Make async request using asyncio
            loop = asyncio.get_event_loop()

            def _make_request():
                resp = requests.post(
                    self.base_url,
                    headers=headers,
                    json=payload,
                    timeout=60
                )
                resp.raise_for_status()
                return resp.json()

            resp_json = await loop.run_in_executor(None, _make_request)

            # Extract response
            choice = resp_json.get("choices", [{}])[0]
            message = choice.get("message", {})

            # Try parsed field first (structured output)
            if isinstance(message.get("parsed"), dict):
                parsed = message["parsed"]
            else:
                # Parse from content
                content = message.get("content", "{}")
                parsed = json.loads(content)

            # Validate output
            if not self._validate_output(parsed, stock_code):
                self.logger.warning(f"Invalid output structure for {stock_code}")
                return self.sanitize_parse_failure(
                    message.get("content", ""),
                    stock_code
                )

            return parsed

        except requests.HTTPError as e:
            self.logger.error(f"HTTP error for {stock_code}: {e}")
            raise LLMCallError(f"LLM API HTTP error: {e}")

        except requests.RequestException as e:
            self.logger.error(f"Request error for {stock_code}: {e}")
            raise LLMCallError(f"LLM API request error: {e}")

        except json.JSONDecodeError as e:
            self.logger.error(f"JSON decode error for {stock_code}: {e}")
            return self.sanitize_parse_failure(
                message.get("content", ""),
                stock_code
            )

        except Exception as e:
            self.logger.error(f"Unexpected error for {stock_code}: {e}")
            raise LLMCallError(f"Unexpected LLM error: {e}")

    # =========================================================================
    # Single Stock Analysis (Task 109-110)
    # =========================================================================

    async def analyze_stock(
        self,
        stock_code: str,
        quote_data: Dict[str, Any],
        indicator_summary: Dict[str, Any],
        news_items: Optional[List[Dict[str, Any]]] = None,
        sector_data: Optional[Dict[str, Any]] = None,
        index_data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Analyze single stock with full market context.

        Performs comprehensive LLM-based analysis of a single stock,
        combining quote data, indicators, news, and market context.

        Args:
            stock_code: Stock code (e.g., "600519")
            quote_data: Current quote data
            indicator_summary: Technical indicator summary
            news_items: Optional related news items
            sector_data: Optional sector/board data
            index_data: Optional market index data

        Returns:
            Analysis result with reasoning and analysis_result

        Example:
            >>> result = await agent.analyze_stock(
                "600519", quote, indicators, news
            )
            {
                "reasoning": "技术面分析...",
                "analysis_result": {
                    "stock": "600519",
                    "trend": "上涨",
                    ...
                }
            }
        """
        # Build context
        context = self.build_market_context(
            stock_code=stock_code,
            quote_data=quote_data,
            indicator_summary=indicator_summary,
            news_items=news_items,
            sector_data=sector_data,
            index_data=index_data
        )

        # Call LLM with fallback handling
        try:
            result = await self._call_llm(stock_code, context)
            return result

        except LLMCallError as e:
            self.logger.error(f"LLM call failed for {stock_code}: {e}")
            return self.sanitize_parse_failure(
                f"LLM call error: {str(e)}",
                stock_code
            )

        except Exception as e:
            self.logger.error(f"Analysis failed for {stock_code}: {e}")
            return self.sanitize_parse_failure(
                f"Analysis error: {str(e)}",
                stock_code
            )

    # =========================================================================
    # Batch Analysis (Task 113-114)
    # =========================================================================

    async def batch_analyze_stocks(
        self,
        stock_data_list: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """Analyze multiple stocks in batch.

        Performs efficient batch analysis of multiple stocks,
        handling partial failures gracefully.

        Args:
            stock_data_list: List of stock data dictionaries, each containing:
                - stock_code: Stock code
                - quote_data: Quote data
                - indicator_summary: Indicator summary
                - news_items: Optional news items
                - sector_data: Optional sector data
                - index_data: Optional index data

        Returns:
            Dictionary mapping stock_code to analysis result

        Example:
            >>> results = await agent.batch_analyze_stocks([
                {"stock_code": "600519", "quote_data": {...}, ...},
                {"stock_code": "600000", "quote_data": {...}, ...}
            ])
            {
                "600519": {"reasoning": "...", "analysis_result": {...}},
                "600000": {"reasoning": "...", "analysis_result": {...}}
            }
        """
        if not stock_data_list:
            return {}

        results = {}

        # Process stocks sequentially (could be parallelized for better performance)
        for stock_data in stock_data_list:
            stock_code = stock_data.get("stock_code")
            if not stock_code:
                self.logger.warning("Missing stock_code in data")
                continue

            try:
                result = await self.analyze_stock(
                    stock_code=stock_code,
                    quote_data=stock_data.get("quote_data", {}),
                    indicator_summary=stock_data.get("indicator_summary", {}),
                    news_items=stock_data.get("news_items"),
                    sector_data=stock_data.get("sector_data"),
                    index_data=stock_data.get("index_data")
                )
                results[stock_code] = result

            except Exception as e:
                self.logger.error(f"Batch analysis failed for {stock_code}: {e}")
                # Use fallback for failed stock
                results[stock_code] = self.sanitize_parse_failure(
                    f"Batch error: {str(e)}",
                    stock_code
                )

        return results


# =============================================================================
# Module-level convenience functions
# =============================================================================

_default_agent: Optional[AStockAnalysisAgent] = None


def get_analysis_agent() -> AStockAnalysisAgent:
    """Get default analysis agent instance."""
    global _default_agent
    if _default_agent is None:
        _default_agent = AStockAnalysisAgent()
    return _default_agent