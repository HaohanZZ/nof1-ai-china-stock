"""
News Fetcher Module

Provides unified interface for fetching news and announcements from multiple sources:
- RSS feeds (primary)
- Akshare news API (backup)
- efinance news API (additional)
- East Money announcements

Features:
- Rate limiting (respects API limits)
- Caching with configurable TTL
- Automatic fallback on source failure
- Announcement type detection and parsing

Tasks covered: 42-46
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, Dict, List, Any, Callable

import pandas as pd

from src.backend.config_loader import CONFIG


# =============================================================================
# Exceptions
# =============================================================================

class NewsFetcherError(Exception):
    """Base exception for news fetcher errors."""
    pass


class RateLimitExceededError(NewsFetcherError):
    """Raised when rate limit is exceeded."""
    pass


class SourceUnavailableError(NewsFetcherError):
    """Raised when a news source is unavailable."""
    pass


# =============================================================================
# Announcement Type Enum
# =============================================================================

class AnnouncementType(Enum):
    """Announcement type classification for A-share market."""
    PERFORMANCE_PREVIEW = "performance_preview"    # 业绩预告
    PERFORMANCE_CORRECTION = "performance_correction"  # 业绩修正公告
    MAJOR_EVENT = "major_event"              # 重大事项（重组、收购等）
    SHARE_REDUCTION = "share_reduction"      # 减持公告
    SHARE_INCREASE = "share_increase"        # 增持公告
    REGULAR_REPORT = "regular_report"        # 定期报告（年报、季报）
    DIVIDEND = "dividend"                    # 分红公告
    BOARD_CHANGE = "board_change"            # 董事高管变动
    LITIGATION = "litigation"                # 法律诉讼
    OTHER = "other"                          # 其他公告


# =============================================================================
# Rate Limiter
# =============================================================================

class RateLimiter:
    """
    Rate limiter for API calls.

    Enforces minimum delay between requests to avoid rate limiting.
    """

    def __init__(self, min_interval: float = 12.0):
        """
        Initialize rate limiter.

        Args:
            min_interval: Minimum seconds between requests (default: 12 = 5 req/min)
        """
        self.min_interval = min_interval
        self._last_request_times: Dict[str, float] = {}
        self._request_counts: Dict[str, int] = {}
        self._window_start: Dict[str, float] = {}
        self.logger = logging.getLogger(self.__class__.__name__)

    async def wait(self, source: str = "default"):
        """
        Wait if necessary to respect rate limit.

        Args:
            source: Source identifier for separate rate limiting
        """
        current_time = time.time()
        last_time = self._last_request_time.get(source, 0)

        elapsed = current_time - last_time

        if elapsed < self.min_interval:
            wait_time = self.min_interval - elapsed
            self.logger.debug(f"Rate limiting: waiting {wait_time:.2f}s for {source}")
            await asyncio.sleep(wait_time)

        self._last_request_time[source] = time.time()

    @property
    def _last_request_time(self) -> Dict[str, float]:
        """Get last request times dict."""
        return self._last_request_times

    def get_request_count(self, source: str = "default") -> int:
        """Get number of requests made in current window."""
        return self._request_counts.get(source, 0)

    def can_request(self, source: str = "default", max_per_window: int = 5) -> bool:
        """Check if we can make a request without exceeding rate limit."""
        current_time = time.time()
        window_start = self._window_start.get(source, current_time)

        # Reset window if it's been more than 60 seconds
        if current_time - window_start >= 60:
            self._window_start[source] = current_time
            self._request_counts[source] = 0
            return True

        return self._request_counts.get(source, 0) < max_per_window


# =============================================================================
# Cache Manager
# =============================================================================

@dataclass
class CacheEntry:
    """Cached data entry with timestamp."""
    data: Any
    timestamp: datetime
    ttl_seconds: int

    def is_expired(self) -> bool:
        """Check if cache entry has expired."""
        elapsed = (datetime.now() - self.timestamp).total_seconds()
        return elapsed > self.ttl_seconds


class NewsCache:
    """
    Simple in-memory cache for news data.

    Supports configurable TTL per data type.
    """

    def __init__(self, default_ttl: int = 300):
        """
        Initialize cache.

        Args:
            default_ttl: Default TTL in seconds (default: 300 = 5 minutes)
        """
        self._cache: Dict[str, CacheEntry] = {}
        self.default_ttl = default_ttl
        self.logger = logging.getLogger(self.__class__.__name__)

    def get(self, key: str) -> Optional[Any]:
        """
        Get cached data if not expired.

        Args:
            key: Cache key

        Returns:
            Cached data or None if expired/missing
        """
        entry = self._cache.get(key)
        if entry is None:
            return None

        if entry.is_expired():
            self.logger.debug(f"Cache expired for key: {key}")
            del self._cache[key]
            return None

        self.logger.debug(f"Cache hit for key: {key}")
        return entry.data

    def set(self, key: str, data: Any, ttl: int = None):
        """
        Store data in cache.

        Args:
            key: Cache key
            data: Data to cache
            ttl: TTL in seconds (default: use default_ttl)
        """
        ttl = ttl or self.default_ttl
        self._cache[key] = CacheEntry(
            data=data,
            timestamp=datetime.now(),
            ttl_seconds=ttl
        )
        self.logger.debug(f"Cache set for key: {key}, TTL: {ttl}s")

    def clear(self):
        """Clear all cached data."""
        self._cache.clear()


# =============================================================================
# Announcement Parser
# =============================================================================

class AnnouncementParser:
    """
    Parser for company announcements.

    Detects announcement type and extracts key information.
    """

    # Keywords for announcement type detection
    TYPE_KEYWORDS = {
        AnnouncementType.PERFORMANCE_PREVIEW: [
            '业绩预告', '业绩预增', '业绩预减', '预计业绩', '预计净利润',
            '预计营业收入', '业绩大幅增长', '业绩大幅下降'
        ],
        AnnouncementType.PERFORMANCE_CORRECTION: [
            '业绩修正', '业绩预告修正', '业绩更正'
        ],
        AnnouncementType.MAJOR_EVENT: [
            '重大资产重组', '重大事项', '收购', '并购', '重组',
            '重大投资', '重大合同', '战略合作'
        ],
        AnnouncementType.SHARE_REDUCTION: [
            '减持', '减持计划', '减持股份', '股东减持', '减持公告'
        ],
        AnnouncementType.SHARE_INCREASE: [
            '增持', '增持计划', '增持股份', '股东增持', '增持公告'
        ],
        AnnouncementType.REGULAR_REPORT: [
            '年度报告', '半年度报告', '季度报告', '年报', '半年报', '季报',
            '一季报', '三季报', '年度报告摘要'
        ],
        AnnouncementType.DIVIDEND: [
            '分红', '派息', '股利', '利润分配', '现金分红', '送股'
        ],
        AnnouncementType.BOARD_CHANGE: [
            '董事变动', '高管变动', '董事长', '总经理', '董秘', '辞职', '任命'
        ],
        AnnouncementType.LITIGATION: [
            '诉讼', '仲裁', '法律纠纷', '法院', '判决'
        ],
    }

    def detect_type(self, title: str) -> AnnouncementType:
        """
        Detect announcement type from title.

        Args:
            title: Announcement title

        Returns:
            AnnouncementType enum value
        """
        for ann_type, keywords in self.TYPE_KEYWORDS.items():
            for keyword in keywords:
                if keyword in title:
                    return ann_type

        return AnnouncementType.OTHER

    def parse(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse raw announcement data.

        Args:
            raw: Raw announcement dict with title, content, etc.

        Returns:
            Parsed announcement with type, summary, etc.
        """
        title = raw.get('title', '')
        content = raw.get('content', '')

        ann_type = self.detect_type(title)

        # Generate summary from content
        summary = self._generate_summary(title, content, ann_type)

        return {
            'title': title,
            'content': content,
            'type': ann_type,
            'type_name': self._get_type_name(ann_type),
            'summary': summary,
            'date': raw.get('date', ''),
            'url': raw.get('url', ''),
            'is_high_priority': self._is_high_priority(ann_type)
        }

    def _generate_summary(self, title: str, content: str, ann_type: AnnouncementType) -> str:
        """Generate a brief summary of the announcement."""
        # For high-priority types, extract key numbers from content
        if ann_type in [AnnouncementType.PERFORMANCE_PREVIEW, AnnouncementType.REGULAR_REPORT]:
            # Look for percentage changes
            import re
            matches = re.findall(r'增长(\d+[%％]-\d+[%％]|超过\d+[%％]|\d+[%％])', content)
            if matches:
                return f"{title}: 关键数据 {matches[0]}"

        # For share reduction/increase
        if ann_type in [AnnouncementType.SHARE_REDUCTION, AnnouncementType.SHARE_INCREASE]:
            import re
            matches = re.findall(r'(\d+[%％])', content)
            if matches:
                action = "减持" if ann_type == AnnouncementType.SHARE_REDUCTION else "增持"
                return f"{action}比例: {matches[0]}"

        # Default: return first 100 chars of content
        if content:
            return content[:100] + '...' if len(content) > 100 else content

        return title

    def _get_type_name(self, ann_type: AnnouncementType) -> str:
        """Get Chinese name for announcement type."""
        type_names = {
            AnnouncementType.PERFORMANCE_PREVIEW: "业绩预告",
            AnnouncementType.PERFORMANCE_CORRECTION: "业绩修正",
            AnnouncementType.MAJOR_EVENT: "重大事项",
            AnnouncementType.SHARE_REDUCTION: "减持公告",
            AnnouncementType.SHARE_INCREASE: "增持公告",
            AnnouncementType.REGULAR_REPORT: "定期报告",
            AnnouncementType.DIVIDEND: "分红公告",
            AnnouncementType.BOARD_CHANGE: "董监高变动",
            AnnouncementType.LITIGATION: "法律诉讼",
            AnnouncementType.OTHER: "其他公告",
        }
        return type_names.get(ann_type, "其他公告")

    def _is_high_priority(self, ann_type: AnnouncementType) -> bool:
        """Check if announcement type is high priority."""
        high_priority_types = [
            AnnouncementType.PERFORMANCE_PREVIEW,
            AnnouncementType.MAJOR_EVENT,
            AnnouncementType.SHARE_REDUCTION,
            AnnouncementType.SHARE_INCREASE,
            AnnouncementType.LITIGATION,
        ]
        return ann_type in high_priority_types


# =============================================================================
# News Fetcher
# =============================================================================

class NewsFetcher:
    """
    Unified interface for fetching news and announcements.

    Supports multiple sources with automatic fallback,
    rate limiting, and caching.
    """

    # RSS feed URLs for major news sources
    RSS_FEEDS = {
        'eastmoney': 'https://news.eastmoney.com/rss_feed.xml',
        'sina_finance': 'https://finance.sina.com.cn/rss_feed.xml',
        'sse': 'https://www.sse.com.cn/rss/news.xml',
    }

    def __init__(
        self,
        rate_limit: float = 12.0,  # 5 requests per minute
        cache_ttl: int = 300,      # 5 minutes
        max_retries: int = 3,
        retry_delay: float = 1.0
    ):
        """
        Initialize news fetcher.

        Args:
            rate_limit: Minimum seconds between requests (default: 12 = 5 req/min)
            cache_ttl: Cache TTL in seconds (default: 300)
            max_retries: Maximum retry attempts
            retry_delay: Initial retry delay (exponential backoff)
        """
        self._rate_limiter = RateLimiter(min_interval=rate_limit)
        self._cache = NewsCache(default_ttl=cache_ttl)
        self._parser = AnnouncementParser()

        self._max_retries = max_retries
        self._retry_delay = retry_delay

        self.logger = logging.getLogger(self.__class__.__name__)

    # =========================================================================
    # RSS Feed Fetching (Task 42)
    # =========================================================================

    async def fetch_news_rss(
        self,
        feed_url: str,
        stock_code: Optional[str] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Fetch news from RSS feed.

        Args:
            feed_url: RSS feed URL
            stock_code: Optional stock code to filter news
            limit: Maximum number of news items to return

        Returns:
            List of news items with title, link, published, summary
        """
        cache_key = f"rss:{feed_url}:{stock_code}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached[:limit]

        try:
            await self._rate_limiter.wait('rss')

            import feedparser
            feed = await asyncio.to_thread(feedparser.parse, feed_url)

            if feed.status != 200 and feed.status != 304:
                self.logger.warning(f"RSS feed returned status {feed.status}")
                return []

            news_items = []
            for entry in feed.entries[:limit]:
                source_val = entry.get('source', 'RSS Feed')
                # Handle source as either dict or string
                if isinstance(source_val, dict):
                    source_name = source_val.get('title', 'RSS Feed')
                else:
                    source_name = source_val

                item = {
                    'title': entry.get('title', ''),
                    'link': entry.get('link', ''),
                    'published': entry.get('published', ''),
                    'summary': entry.get('summary', ''),
                    'source': source_name
                }

                # Filter by stock code if provided
                if stock_code:
                    # Check if news mentions the stock
                    title = item['title']
                    summary = item['summary']
                    if stock_code not in title and stock_code not in summary:
                        continue

                news_items.append(item)

            self._cache.set(cache_key, news_items)
            return news_items[:limit]

        except Exception as e:
            self.logger.error(f"Failed to fetch RSS feed {feed_url}: {e}")
            return []

    # =========================================================================
    # Akshare News Fetching (Task 43)
    # =========================================================================

    async def fetch_news_akshare(
        self,
        stock_code: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Fetch news from Akshare API.

        Args:
            stock_code: Stock code (e.g., "600519")
            limit: Maximum number of news items

        Returns:
            List of news items
        """
        cache_key = f"akshare:{stock_code}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached[:limit]

        try:
            await self._rate_limiter.wait('akshare')

            import akshare as ak

            # Fetch stock news from East Money via Akshare
            df = await asyncio.to_thread(ak.stock_news_em, symbol=stock_code)

            if df is None or df.empty:
                return []

            news_items = []
            for _, row in df.head(limit).iterrows():
                item = {
                    'title': row.get('title', ''),
                    'content': row.get('content', ''),
                    'time': row.get('time', ''),
                    'source': row.get('source', '东方财富'),
                    'url': row.get('url', '')
                }
                news_items.append(item)

            self._cache.set(cache_key, news_items)
            return news_items

        except Exception as e:
            self.logger.error(f"Failed to fetch Akshare news for {stock_code}: {e}")
            return []

    # =========================================================================
    # efinance News Fetching (Task 44)
    # =========================================================================

    async def fetch_news_efinance(
        self,
        stock_code: str,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Fetch news from efinance API.

        Args:
            stock_code: Stock code (e.g., "600519")
            limit: Maximum number of news items

        Returns:
            List of news items
        """
        cache_key = f"efinance:{stock_code}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached[:limit]

        try:
            await self._rate_limiter.wait('efinance')

            import efinance as ef

            # Fetch all news for the stock
            news_data = await asyncio.to_thread(
                ef.stock.get_all_news,
                stock_code
            )

            if news_data is None or len(news_data) == 0:
                return []

            news_items = []
            for item in news_data[:limit]:
                news_items.append({
                    'title': item.get('title', ''),
                    'content': item.get('content', ''),
                    'time': item.get('time', ''),
                    'source': item.get('source', 'efinance'),
                    'url': item.get('url', '')
                })

            self._cache.set(cache_key, news_items)
            return news_items

        except Exception as e:
            self.logger.error(f"Failed to fetch efinance news for {stock_code}: {e}")
            return []

    # =========================================================================
    # Announcement Fetching (Task 45)
    # =========================================================================

    async def fetch_announcements(
        self,
        stock_code: str,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Fetch company announcements from East Money.

        Args:
            stock_code: Stock code (e.g., "600519")
            limit: Maximum number of announcements

        Returns:
            List of announcement items
        """
        cache_key = f"announcements:{stock_code}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached[:limit]

        try:
            await self._rate_limiter.wait('announcements')

            import akshare as ak

            # Fetch stock notices/reports
            df = await asyncio.to_thread(
                ak.stock_notice_report,
                symbol=stock_code
            )

            if df is None or df.empty:
                return []

            announcements = []
            for _, row in df.head(limit).iterrows():
                item = {
                    'code': row.get('code', stock_code),
                    'name': row.get('name', ''),
                    'title': row.get('title', ''),
                    'type': row.get('type', ''),
                    'date': row.get('date', ''),
                    'url': row.get('url', ''),
                    'content': ''  # Content needs separate fetch
                }
                announcements.append(item)

            self._cache.set(cache_key, announcements)
            return announcements

        except Exception as e:
            self.logger.error(f"Failed to fetch announcements for {stock_code}: {e}")
            return []

    # =========================================================================
    # Announcement Parsing (Task 46)
    # =========================================================================

    def parse_announcement(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse a raw announcement and detect its type.

        Args:
            raw: Raw announcement dict

        Returns:
            Parsed announcement with type, summary, priority
        """
        return self._parser.parse(raw)

    # =========================================================================
    # Combined News Fetching
    # =========================================================================

    async def fetch_all_news(
        self,
        stock_code: str,
        limit_per_source: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Fetch news from all available sources.

        Args:
            stock_code: Stock code
            limit_per_source: Maximum items per source

        Returns:
            Combined list of news items from all sources
        """
        all_news = []

        # Try Akshare first (most comprehensive for Chinese stocks)
        akshare_news = await self.fetch_news_akshare(stock_code, limit_per_source)
        all_news.extend(akshare_news)

        # Fallback to efinance if Akshare returns few results
        if len(akshare_news) < 3:
            efinance_news = await self.fetch_news_efinance(stock_code, limit_per_source)
            all_news.extend(efinance_news)

        # Deduplicate by title
        seen_titles = set()
        unique_news = []
        for item in all_news:
            title = item.get('title', '')
            if title not in seen_titles:
                seen_titles.add(title)
                unique_news.append(item)

        # Sort by time (most recent first)
        unique_news.sort(
            key=lambda x: x.get('time', ''),
            reverse=True
        )

        return unique_news

    async def fetch_all_announcements(
        self,
        stock_code: str,
        parse: bool = True,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Fetch and optionally parse all announcements.

        Args:
            stock_code: Stock code
            parse: Whether to parse announcements
            limit: Maximum items

        Returns:
            List of (parsed) announcements
        """
        announcements = await self.fetch_announcements(stock_code, limit)

        if parse:
            parsed = []
            for ann in announcements:
                parsed_ann = self.parse_announcement(ann)
                parsed.append(parsed_ann)
            return parsed

        return announcements

    # =========================================================================
    # Rate Limit Status
    # =========================================================================

    def get_rate_limit_status(self) -> Dict[str, Any]:
        """Get current rate limit status."""
        return {
            'sources': {
                'rss': self._rate_limiter.get_request_count('rss'),
                'akshare': self._rate_limiter.get_request_count('akshare'),
                'efinance': self._rate_limiter.get_request_count('efinance'),
                'announcements': self._rate_limiter.get_request_count('announcements'),
            },
            'min_interval': self._rate_limiter.min_interval,
            'requests_per_minute': 60 / self._rate_limiter.min_interval,
        }

    def clear_cache(self):
        """Clear all cached data."""
        self._cache.clear()


# =============================================================================
# Module-level convenience functions
# =============================================================================

_default_fetcher: Optional[NewsFetcher] = None


def get_news_fetcher() -> NewsFetcher:
    """Get default news fetcher instance."""
    global _default_fetcher
    if _default_fetcher is None:
        _default_fetcher = NewsFetcher()
    return _default_fetcher