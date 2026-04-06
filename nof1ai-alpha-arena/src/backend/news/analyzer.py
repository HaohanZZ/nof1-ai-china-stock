"""
News Analyzer Module

Provides LLM-based analysis for news and announcements:
- Sentiment analysis
- Key points extraction
- Announcement summarization
- High priority detection
- Rate limiting (<=5 requests/minute)

Tasks covered: 47-53
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, Dict, List, Any

import requests

from src.backend.config_loader import CONFIG
from src.backend.news.fetcher import AnnouncementType


# =============================================================================
# Exceptions
# =============================================================================

class NewsAnalyzerError(Exception):
    """Base exception for news analyzer errors."""
    pass


class LLMRateLimitError(NewsAnalyzerError):
    """Raised when LLM rate limit is exceeded."""
    pass


class LLMResponseError(NewsAnalyzerError):
    """Raised when LLM response is invalid."""
    pass


# =============================================================================
# Priority Level Enum
# =============================================================================

class PriorityLevel(Enum):
    """Priority level for news/announcements."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# =============================================================================
# Rate Limiter
# =============================================================================

class LLMRateLimiter:
    """
    Rate limiter for LLM API calls.

    Enforces <=5 requests per minute.
    """

    def __init__(self, max_per_minute: int = 5):
        """
        Initialize rate limiter.

        Args:
            max_per_minute: Maximum requests per minute (default: 5)
        """
        self.max_per_minute = max_per_minute
        self._request_times: List[float] = []
        self.logger = logging.getLogger(self.__class__.__name__)

    def can_request(self) -> bool:
        """Check if we can make a request."""
        current_time = time.time()

        # Remove requests older than 1 minute
        self._request_times = [
            t for t in self._request_times
            if current_time - t < 60
        ]

        return len(self._request_times) < self.max_per_minute

    async def wait_if_needed(self):
        """Wait if necessary to respect rate limit."""
        while not self.can_request():
            wait_time = 60 - (time.time() - self._request_times[0])
            self.logger.info(f"Rate limit reached, waiting {wait_time:.1f}s")
            await asyncio.sleep(min(wait_time + 1, 15))

        self._request_times.append(time.time())

    def get_status(self) -> Dict[str, Any]:
        """Get current rate limit status."""
        current_time = time.time()
        recent_requests = [
            t for t in self._request_times
            if current_time - t < 60
        ]
        return {
            'requests_in_window': len(recent_requests),
            'max_per_minute': self.max_per_minute,
            'can_request': len(recent_requests) < self.max_per_minute,
            'next_available': (
                60 - (current_time - recent_requests[0]) + 1
                if recent_requests and len(recent_requests) >= self.max_per_minute
                else 0
            )
        }


# =============================================================================
# News Analyzer
# =============================================================================

class NewsAnalyzer:
    """
    LLM-based news and announcement analyzer.

    Features:
    - Sentiment analysis with score
    - Key points extraction
    - Announcement summarization
    - High priority detection
    - Rate limiting (<=5 requests/minute)
    """

    def __init__(
        self,
        rate_limit_per_minute: int = 5,
        model: str = None,
        api_key: str = None,
        base_url: str = None
    ):
        """
        Initialize news analyzer.

        Args:
            rate_limit_per_minute: Maximum LLM requests per minute
            model: LLM model to use (default from config)
            api_key: API key (default from config)
            base_url: API base URL (default from config)
        """
        self.model = model or CONFIG.get('astock_llm_model') or CONFIG.get('llm_model')
        self.api_key = api_key or CONFIG.get('openrouter_api_key')
        self.base_url = base_url or CONFIG.get('openrouter_base_url', 'https://openrouter.ai/api/v1')

        self._rate_limiter = LLMRateLimiter(max_per_minute=rate_limit_per_minute)
        self.logger = logging.getLogger(self.__class__.__name__)

    # =========================================================================
    # LLM Call Helper
    # =========================================================================

    async def _call_llm(
        self,
        prompt: str,
        system_prompt: str = None,
        temperature: float = 0.3,
        max_tokens: int = 1000
    ) -> Dict[str, Any]:
        """
        Call LLM API with rate limiting.

        Args:
            prompt: User prompt
            system_prompt: System prompt (optional)
            temperature: Temperature for response
            max_tokens: Maximum tokens in response

        Returns:
            Parsed JSON response

        Raises:
            LLMRateLimitError: If rate limit exceeded
            LLMResponseError: If response is invalid
        """
        await self._rate_limiter.wait_if_needed()

        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
        }

        messages = []
        if system_prompt:
            messages.append({'role': 'system', 'content': system_prompt})
        messages.append({'role': 'user', 'content': prompt})

        payload = {
            'model': self.model,
            'messages': messages,
            'temperature': temperature,
            'max_tokens': max_tokens,
        }

        try:
            response = await asyncio.to_thread(
                requests.post,
                f'{self.base_url}/chat/completions',
                headers=headers,
                json=payload,
                timeout=60
            )

            if response.status_code != 200:
                self.logger.error(f"LLM API error: {response.status_code} - {response.text}")
                raise LLMResponseError(f"LLM API returned {response.status_code}")

            data = response.json()
            content = data.get('choices', [{}])[0].get('message', {}).get('content', '')

            # Try to parse as JSON
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                # If not JSON, return as raw content
                return {'raw_content': content}

        except requests.RequestException as e:
            self.logger.error(f"LLM request failed: {e}")
            raise LLMResponseError(f"LLM request failed: {e}")

    # =========================================================================
    # Sentiment Analysis (Task 47)
    # =========================================================================

    async def analyze_sentiment(
        self,
        news_item: Dict[str, Any],
        stock_code: str = None
    ) -> Dict[str, Any]:
        """
        Analyze sentiment of a news item.

        Args:
            news_item: News item with title and content
            stock_code: Stock code for context

        Returns:
            Dict with sentiment, sentiment_score, key_points, impact_level
        """
        title = news_item.get('title', '')
        content = news_item.get('content', '')

        system_prompt = """你是一个专业的A股市场分析师。分析新闻的情感倾向和影响程度。

输出格式（JSON）：
{
    "sentiment": "positive/negative/neutral",
    "sentiment_score": 0.0到1.0之间的数值（positive>0.5, negative<0.5）,
    "key_points": ["关键点1", "关键点2", ...],
    "impact_level": "high/medium/low",
    "reasoning": "简短的分析理由"
}

注意：
- sentiment_score应在[-1, 1]范围内
- positive表示利好，negative表示利空
- impact_level表示对股价的影响程度"""

        user_prompt = f"""分析以下新闻的情感倾向：

标题：{title}
内容：{content}
股票代码：{stock_code or '未知'}

请返回JSON格式的分析结果。"""

        try:
            result = await self._call_llm(user_prompt, system_prompt)
            return self._validate_sentiment_result(result)
        except Exception as e:
            self.logger.error(f"Sentiment analysis failed: {e}")
            return {
                'sentiment': 'unknown',
                'sentiment_score': 0.0,
                'key_points': [],
                'impact_level': 'unknown',
                'error': str(e)
            }

    async def analyze_sentiment_batch(
        self,
        news_items: List[Dict[str, Any]],
        stock_code: str = None
    ) -> List[Dict[str, Any]]:
        """
        Analyze sentiment for multiple news items.

        Args:
            news_items: List of news items
            stock_code: Stock code for context

        Returns:
            List of sentiment analysis results
        """
        results = []
        for item in news_items:
            result = await self.analyze_sentiment(item, stock_code)
            results.append(result)
        return results

    def _validate_sentiment_result(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """Validate and clamp sentiment result."""
        # Clamp sentiment score to [-1, 1]
        score = result.get('sentiment_score', 0.0)
        if isinstance(score, (int, float)):
            score = max(-1.0, min(1.0, score))
        else:
            score = 0.0
        result['sentiment_score'] = score

        # Validate sentiment value
        valid_sentiments = ['positive', 'negative', 'neutral', 'unknown']
        if result.get('sentiment') not in valid_sentiments:
            result['sentiment'] = 'unknown'

        return result

    # =========================================================================
    # Key Points Extraction (Task 48)
    # =========================================================================

    async def extract_key_points(
        self,
        news_item: Dict[str, Any],
        max_points: int = 5
    ) -> List[str]:
        """
        Extract key points from a news item.

        Args:
            news_item: News item with title and content
            max_points: Maximum number of points to extract

        Returns:
            List of key points
        """
        title = news_item.get('title', '')
        content = news_item.get('content', '')

        if not title and not content:
            return []

        system_prompt = """你是一个专业的财经新闻分析师。从新闻中提取关键信息点。

输出格式（JSON）：
{
    "key_points": ["关键点1", "关键点2", ...]
}

注意：
- 每个关键点应简洁（不超过20字）
- 关注：业绩数据、重大事件、股价影响、监管信息等
- 按重要性排序"""

        user_prompt = f"""从以下新闻中提取关键信息点：

标题：{title}
内容：{content}

最多提取{max_points}个关键点，返回JSON格式。"""

        try:
            result = await self._call_llm(user_prompt, system_prompt)
            key_points = result.get('key_points', [])
            return key_points[:max_points]
        except Exception as e:
            self.logger.error(f"Key points extraction failed: {e}")
            return []

    # =========================================================================
    # Announcement Summarization (Task 49)
    # =========================================================================

    async def summarize_announcement(
        self,
        announcement: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Summarize an announcement with key data extraction.

        Args:
            announcement: Announcement with title, content, type

        Returns:
            Dict with summary, key_data, impact, priority
        """
        title = announcement.get('title', '')
        content = announcement.get('content', '')
        ann_type = announcement.get('type', AnnouncementType.OTHER)

        system_prompt = """你是一个专业的A股公告分析师。总结公告并提取关键数据。

输出格式（JSON）：
{
    "summary": "一句话摘要（不超过50字）",
    "key_data": {
        "重要数据项": "数值",
        ...
    },
    "impact": "positive/negative/neutral",
    "priority": "high/medium/low"
}

注意：
- summary应包含最重要的信息
- key_data提取：业绩数据、比例变化、金额等
- impact判断对股价的影响
- priority根据重要性判断"""

        user_prompt = f"""分析以下公告：

标题：{title}
内容：{content}
公告类型：{ann_type.value if isinstance(ann_type, AnnouncementType) else ann_type}

请返回JSON格式的分析结果。"""

        try:
            result = await self._call_llm(user_prompt, system_prompt)
            return result
        except Exception as e:
            self.logger.error(f"Announcement summarization failed: {e}")
            return {
                'summary': title,
                'key_data': {},
                'impact': 'neutral',
                'priority': 'medium',
                'error': str(e)
            }

    # =========================================================================
    # High Priority Detection (Task 50-52)
    # =========================================================================

    def detect_high_priority(
        self,
        announcement: Dict[str, Any]
    ) -> bool:
        """
        Detect if an announcement is high priority.

        High priority types:
        - Performance preview (业绩预告)
        - Major events (重大事项)
        - Share reduction/increase (减持/增持公告)

        Args:
            announcement: Announcement with type or title

        Returns:
            True if high priority, False otherwise
        """
        # Check announcement type
        ann_type = announcement.get('type')
        if isinstance(ann_type, AnnouncementType):
            high_priority_types = [
                AnnouncementType.PERFORMANCE_PREVIEW,
                AnnouncementType.MAJOR_EVENT,
                AnnouncementType.SHARE_REDUCTION,
                AnnouncementType.SHARE_INCREASE,
                AnnouncementType.LITIGATION,
            ]
            return ann_type in high_priority_types

        # Fallback: check title keywords
        title = announcement.get('title', '')
        high_priority_keywords = [
            '业绩预告', '业绩预增', '业绩预减', '业绩大幅',
            '重大', '重组', '收购', '并购',
            '减持', '增持',
            '诉讼', '违规',
        ]

        for keyword in high_priority_keywords:
            if keyword in title:
                return True

        # Check content for high priority indicators
        content = announcement.get('content', '')
        if content:
            # Check for significant changes
            import re
            # Look for percentage changes > 50%
            matches = re.findall(r'(\d+)%', content)
            for match in matches:
                if int(match) >= 50:
                    return True

            # Look for "重大" keyword
            if '重大' in content:
                return True

        return False

    def _determine_priority(
        self,
        sentiment_score: float,
        impact_level: str
    ) -> PriorityLevel:
        """
        Determine priority level from sentiment and impact.

        Args:
            sentiment_score: Sentiment score (-1 to 1)
            impact_level: Impact level (high/medium/low)

        Returns:
            PriorityLevel enum value
        """
        # High impact + strong sentiment = high priority
        if impact_level == 'high':
            if abs(sentiment_score) >= 0.5:
                return PriorityLevel.HIGH
            else:
                return PriorityLevel.MEDIUM

        # Medium impact
        if impact_level == 'medium':
            if abs(sentiment_score) >= 0.7:
                return PriorityLevel.HIGH
            elif abs(sentiment_score) >= 0.3:
                return PriorityLevel.MEDIUM
            else:
                return PriorityLevel.LOW

        # Low impact
        return PriorityLevel.LOW

    # =========================================================================
    # Combined Analysis
    # =========================================================================

    async def analyze_full(
        self,
        news_item: Dict[str, Any],
        stock_code: str = None
    ) -> Dict[str, Any]:
        """
        Perform full analysis on a news item.

        Args:
            news_item: News item to analyze
            stock_code: Stock code for context

        Returns:
            Dict with sentiment, key_points, priority
        """
        sentiment_result = await self.analyze_sentiment(news_item, stock_code)
        key_points = await self.extract_key_points(news_item)

        priority = self._determine_priority(
            sentiment_result.get('sentiment_score', 0.0),
            sentiment_result.get('impact_level', 'low')
        )

        return {
            'sentiment': sentiment_result.get('sentiment'),
            'sentiment_score': sentiment_result.get('sentiment_score'),
            'key_points': key_points,
            'impact_level': sentiment_result.get('impact_level'),
            'priority': priority.value,
            'reasoning': sentiment_result.get('reasoning', ''),
        }

    async def analyze_announcements_batch(
        self,
        announcements: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Analyze batch of announcements.

        Args:
            announcements: List of announcements

        Returns:
            List of analysis results
        """
        results = []
        for ann in announcements:
            summary = await self.summarize_announcement(ann)
            is_high_priority = self.detect_high_priority(ann)
            summary['is_high_priority'] = is_high_priority
            results.append(summary)
        return results

    # =========================================================================
    # Rate Limit Status
    # =========================================================================

    def get_rate_limit_status(self) -> Dict[str, Any]:
        """Get current rate limit status."""
        return self._rate_limiter.get_status()


# =============================================================================
# Module-level convenience functions
# =============================================================================

_default_analyzer: Optional[NewsAnalyzer] = None


def get_news_analyzer() -> NewsAnalyzer:
    """Get default news analyzer instance."""
    global _default_analyzer
    if _default_analyzer is None:
        _default_analyzer = NewsAnalyzer()
    return _default_analyzer