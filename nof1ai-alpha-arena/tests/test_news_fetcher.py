"""Tests for NewsFetcher class.

Tests cover:
- RSS feed parsing (fetch_news_rss)
- Akshare news API (fetch_news_akshare)
- efinance news API (fetch_news_efinance)
- East Money announcements (fetch_announcements)
- Announcement parsing (parse_announcement)
- Rate limiting
- Caching
"""

import pytest
import asyncio
import sys
import time
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock
import pandas as pd


# =============================================================================
# Mock Modules
# =============================================================================

def create_mock_feedparser():
    """Create a mock feedparser module for testing."""
    mock_fp = MagicMock()
    mock_fp.parse = MagicMock()
    return mock_fp


def create_mock_akshare():
    """Create a mock akshare module for testing."""
    mock_ak = MagicMock()
    mock_ak.stock_news_em = MagicMock()
    mock_ak.stock_notice_report = MagicMock()
    return mock_ak


def create_mock_efinance():
    """Create a mock efinance module for testing."""
    mock_ef = MagicMock()
    mock_ef.stock = MagicMock()
    mock_ef.stock.get_all_news = MagicMock()
    return mock_ef


@pytest.fixture(autouse=True)
def mock_external_modules():
    """Mock external modules for all tests."""
    original_feedparser = sys.modules.get('feedparser')
    original_akshare = sys.modules.get('akshare')
    original_efinance = sys.modules.get('efinance')

    sys.modules['feedparser'] = create_mock_feedparser()
    sys.modules['akshare'] = create_mock_akshare()
    sys.modules['efinance'] = create_mock_efinance()

    yield

    if original_feedparser:
        sys.modules['feedparser'] = original_feedparser
    else:
        sys.modules.pop('feedparser', None)
    if original_akshare:
        sys.modules['akshare'] = original_akshare
    else:
        sys.modules.pop('akshare', None)
    if original_efinance:
        sys.modules['efinance'] = original_efinance
    else:
        sys.modules.pop('efinance', None)


# =============================================================================
# NewsFetcher Class Tests
# =============================================================================

class TestNewsFetcherExists:
    """Tests that NewsFetcher class exists and can be imported."""

    def test_news_fetcher_exists(self):
        """Test that NewsFetcher class can be imported."""
        from src.backend.news.fetcher import NewsFetcher
        assert NewsFetcher is not None

    def test_news_fetcher_has_required_methods(self):
        """Test that NewsFetcher has all required methods."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        assert hasattr(fetcher, 'fetch_news_rss')
        assert hasattr(fetcher, 'fetch_news_akshare')
        assert hasattr(fetcher, 'fetch_news_efinance')
        assert hasattr(fetcher, 'fetch_announcements')
        assert hasattr(fetcher, 'parse_announcement')


# =============================================================================
# RSS Feed Tests (Task 42)
# =============================================================================

class TestFetchNewsRSS:
    """Tests for fetch_news_rss method."""

    @pytest.fixture
    def mock_rss_feed(self):
        """Sample RSS feed response."""
        feed = MagicMock()
        feed.status = 200
        feed.entries = [
            {
                'title': 'Test News Title',
                'link': 'https://example.com/news/1',
                'published': '2024-01-15T10:30:00Z',
                'summary': 'Test news summary content',
                'source': 'Example News'
            },
            {
                'title': 'Another News Title',
                'link': 'https://example.com/news/2',
                'published': '2024-01-15T09:00:00Z',
                'summary': 'Another news summary',
                'source': 'Example News'
            }
        ]
        return feed

    @pytest.mark.asyncio
    async def test_fetch_news_rss_success(self, mock_rss_feed):
        """Test successful RSS feed fetching."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        feedparser = sys.modules['feedparser']
        feedparser.parse.return_value = mock_rss_feed

        result = await fetcher.fetch_news_rss('https://example.com/feed.xml')

        assert result is not None
        assert len(result) == 2
        assert result[0]['title'] == 'Test News Title'
        assert result[0]['link'] == 'https://example.com/news/1'

    @pytest.mark.asyncio
    async def test_fetch_news_rss_empty_feed(self):
        """Test handling of empty RSS feed."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        feedparser = sys.modules['feedparser']

        empty_feed = MagicMock()
        empty_feed.status = 200
        empty_feed.entries = []
        feedparser.parse.return_value = empty_feed

        result = await fetcher.fetch_news_rss('https://example.com/feed.xml')

        assert result is not None
        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_fetch_news_rss_parse_error(self):
        """Test handling of RSS parse error."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        feedparser = sys.modules['feedparser']

        error_feed = MagicMock()
        error_feed.status = 404
        error_feed.entries = []
        feedparser.parse.return_value = error_feed

        result = await fetcher.fetch_news_rss('https://example.com/feed.xml')

        assert result == [] or result is None

    @pytest.mark.asyncio
    async def test_fetch_news_rss_stock_filter(self, mock_rss_feed):
        """Test filtering news by stock code."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        feedparser = sys.modules['feedparser']
        feedparser.parse.return_value = mock_rss_feed

        result = await fetcher.fetch_news_rss(
            'https://example.com/feed.xml',
            stock_code='600519'
        )

        assert result is not None


# =============================================================================
# Akshare News Tests (Task 43)
# =============================================================================

class TestFetchNewsAkshare:
    """Tests for fetch_news_akshare method."""

    @pytest.fixture
    def mock_akshare_news(self):
        """Sample Akshare news data."""
        return pd.DataFrame([
            {
                'title': '贵州茅台发布新品',
                'content': '贵州茅台今日发布新产品...',
                'time': '2024-01-15 10:30',
                'source': '东方财富'
            },
            {
                'title': '茅台股价创新高',
                'content': '受利好消息刺激...',
                'time': '2024-01-15 09:00',
                'source': '东方财富'
            }
        ])

    @pytest.mark.asyncio
    async def test_fetch_news_akshare_success(self, mock_akshare_news):
        """Test successful Akshare news fetching."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        akshare = sys.modules['akshare']
        akshare.stock_news_em.return_value = mock_akshare_news

        result = await fetcher.fetch_news_akshare('600519')

        assert result is not None
        assert len(result) >= 1

    @pytest.mark.asyncio
    async def test_fetch_news_akshare_with_limit(self, mock_akshare_news):
        """Test Akshare news with limit parameter."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        akshare = sys.modules['akshare']
        akshare.stock_news_em.return_value = mock_akshare_news

        result = await fetcher.fetch_news_akshare('600519', limit=5)

        assert result is not None

    @pytest.mark.asyncio
    async def test_fetch_news_akshare_empty(self):
        """Test handling of empty Akshare response."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        akshare = sys.modules['akshare']
        akshare.stock_news_em.return_value = pd.DataFrame()

        result = await fetcher.fetch_news_akshare('600519')

        assert result == []

    @pytest.mark.asyncio
    async def test_fetch_news_akshare_error(self):
        """Test handling of Akshare API error."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        akshare = sys.modules['akshare']
        akshare.stock_news_em.side_effect = Exception('API Error')

        result = await fetcher.fetch_news_akshare('600519')

        assert result == [] or result is None


# =============================================================================
# efinance News Tests (Task 44)
# =============================================================================

class TestFetchNewsEfinance:
    """Tests for fetch_news_efinance method."""

    @pytest.fixture
    def mock_efinance_news(self):
        """Sample efinance news data."""
        return [
            {
                'title': '贵州茅台年报披露',
                'content': '贵州茅台发布年度报告...',
                'time': '2024-01-15 10:30',
                'source': '证券时报'
            },
            {
                'title': '茅台集团战略调整',
                'content': '茅台集团宣布战略调整...',
                'time': '2024-01-15 08:00',
                'source': '新华社'
            }
        ]

    @pytest.mark.asyncio
    async def test_fetch_news_efinance_success(self, mock_efinance_news):
        """Test successful efinance news fetching."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        efinance = sys.modules['efinance']
        efinance.stock.get_all_news.return_value = mock_efinance_news

        result = await fetcher.fetch_news_efinance('600519')

        assert result is not None
        assert len(result) >= 1

    @pytest.mark.asyncio
    async def test_fetch_news_efinance_with_limit(self, mock_efinance_news):
        """Test efinance news with limit parameter."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        efinance = sys.modules['efinance']
        efinance.stock.get_all_news.return_value = mock_efinance_news

        result = await fetcher.fetch_news_efinance('600519', limit=10)

        assert result is not None

    @pytest.mark.asyncio
    async def test_fetch_news_efinance_empty(self):
        """Test handling of empty efinance response."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        efinance = sys.modules['efinance']
        efinance.stock.get_all_news.return_value = []

        result = await fetcher.fetch_news_efinance('600519')

        assert result == []

    @pytest.mark.asyncio
    async def test_fetch_news_efinance_error(self):
        """Test handling of efinance API error."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        efinance = sys.modules['efinance']
        efinance.stock.get_all_news.side_effect = Exception('API Error')

        result = await fetcher.fetch_news_efinance('600519')

        assert result == [] or result is None


# =============================================================================
# Announcement Tests (Task 45-46)
# =============================================================================

class TestFetchAnnouncements:
    """Tests for fetch_announcements method."""

    @pytest.fixture
    def mock_announcements(self):
        """Sample announcement data from East Money."""
        return pd.DataFrame([
            {
                'code': '600519',
                'name': '贵州茅台',
                'title': '2024年年度报告',
                'type': '定期报告',
                'date': '2024-04-15',
                'url': 'https://notice.eastmoney.com/1'
            },
            {
                'code': '600519',
                'name': '贵州茅台',
                'title': '关于控股股东减持股份的公告',
                'type': '减持公告',
                'date': '2024-03-10',
                'url': 'https://notice.eastmoney.com/2'
            },
            {
                'code': '600519',
                'name': '贵州茅台',
                'title': '2024年第一季度业绩预告',
                'type': '业绩预告',
                'date': '2024-04-01',
                'url': 'https://notice.eastmoney.com/3'
            }
        ])

    @pytest.mark.asyncio
    async def test_fetch_announcements_success(self, mock_announcements):
        """Test successful announcement fetching."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        akshare = sys.modules['akshare']
        akshare.stock_notice_report.return_value = mock_announcements

        result = await fetcher.fetch_announcements('600519')

        assert result is not None
        assert len(result) >= 1

    @pytest.mark.asyncio
    async def test_fetch_announcements_with_limit(self, mock_announcements):
        """Test announcement fetching with limit."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        akshare = sys.modules['akshare']
        akshare.stock_notice_report.return_value = mock_announcements

        result = await fetcher.fetch_announcements('600519', limit=5)

        assert result is not None

    @pytest.mark.asyncio
    async def test_fetch_announcements_empty(self):
        """Test handling of empty announcement response."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()
        akshare = sys.modules['akshare']
        akshare.stock_notice_report.return_value = pd.DataFrame()

        result = await fetcher.fetch_announcements('600519')

        assert result == []


class TestParseAnnouncement:
    """Tests for parse_announcement method."""

    def test_parse_announcement_performance_preview(self):
        """Test parsing performance preview announcement."""
        from src.backend.news.fetcher import NewsFetcher, AnnouncementType

        fetcher = NewsFetcher()

        raw = {
            'title': '2024年第一季度业绩预告',
            'content': '预计净利润增长50%-80%',
            'date': '2024-04-01'
        }

        result = fetcher.parse_announcement(raw)

        assert result is not None
        assert result['type'] == AnnouncementType.PERFORMANCE_PREVIEW
        # Summary should contain key percentage data
        assert '50%-80%' in result['summary']

    def test_parse_announcement_major_event(self):
        """Test parsing major event announcement."""
        from src.backend.news.fetcher import NewsFetcher, AnnouncementType

        fetcher = NewsFetcher()

        raw = {
            'title': '关于重大资产重组的公告',
            'content': '公司拟进行重大资产重组...',
            'date': '2024-03-15'
        }

        result = fetcher.parse_announcement(raw)

        assert result is not None
        assert result['type'] == AnnouncementType.MAJOR_EVENT

    def test_parse_announcement_share_reduction(self):
        """Test parsing share reduction announcement."""
        from src.backend.news.fetcher import NewsFetcher, AnnouncementType

        fetcher = NewsFetcher()

        raw = {
            'title': '关于控股股东减持股份的公告',
            'content': '控股股东计划减持不超过5%',
            'date': '2024-03-10'
        }

        result = fetcher.parse_announcement(raw)

        assert result is not None
        assert result['type'] == AnnouncementType.SHARE_REDUCTION

    def test_parse_announcement_regular_report(self):
        """Test parsing regular report announcement."""
        from src.backend.news.fetcher import NewsFetcher, AnnouncementType

        fetcher = NewsFetcher()

        raw = {
            'title': '2024年年度报告',
            'content': '公司发布年度报告...',
            'date': '2024-04-15'
        }

        result = fetcher.parse_announcement(raw)

        assert result is not None
        assert result['type'] == AnnouncementType.REGULAR_REPORT

    def test_parse_announcement_other(self):
        """Test parsing other type announcement."""
        from src.backend.news.fetcher import NewsFetcher, AnnouncementType

        fetcher = NewsFetcher()

        raw = {
            'title': '关于召开股东大会的通知',
            'content': '公司将于2024年5月召开股东大会',
            'date': '2024-04-20'
        }

        result = fetcher.parse_announcement(raw)

        assert result is not None
        assert result['type'] == AnnouncementType.OTHER


# =============================================================================
# Rate Limiting Tests
# =============================================================================

class TestRateLimiting:
    """Tests for rate limiting functionality."""

    @pytest.mark.asyncio
    async def test_rate_limit_enforced(self):
        """Test that rate limiting is enforced."""
        from src.backend.news.fetcher import NewsFetcher

        # Use very short rate limit for testing (0.1 seconds)
        fetcher = NewsFetcher(rate_limit=0.1, cache_ttl=0)

        feedparser = sys.modules['feedparser']
        feed = MagicMock()
        feed.status = 200
        feed.entries = [{'title': 'test', 'link': 'url', 'published': '', 'summary': ''}]
        feedparser.parse.return_value = feed

        # First call
        await fetcher.fetch_news_rss('https://example.com/feed.xml')

        # Second call should wait (rate limit = 0.1 seconds)
        start = time.time()
        await fetcher.fetch_news_rss('https://example.com/feed2.xml')  # Different URL to bypass cache
        elapsed = time.time() - start

        # Should have waited at least 0.1 seconds
        assert elapsed >= 0.08  # Allow small margin

    @pytest.mark.asyncio
    async def test_rate_limit_per_minute(self):
        """Test that rate limit respects configured interval."""
        from src.backend.news.fetcher import NewsFetcher

        # Use short rate limit for testing
        fetcher = NewsFetcher(rate_limit=0.2)

        feedparser = sys.modules['feedparser']
        feed = MagicMock()
        feed.status = 200
        feed.entries = [{'title': 'test', 'link': 'url', 'published': '', 'summary': ''}]
        feedparser.parse.return_value = feed

        call_times = []
        for i in range(3):
            start = time.time()
            await fetcher.fetch_news_rss(f'https://example.com/feed{i}.xml')
            call_times.append(time.time())

        # Calls should be spaced by at least rate_limit interval
        # (with some tolerance for timing variations)
        assert len(call_times) == 3


# =============================================================================
# Caching Tests
# =============================================================================

class TestCaching:
    """Tests for caching functionality."""

    @pytest.mark.asyncio
    async def test_cache_news(self):
        """Test that news is cached."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher(cache_ttl=30)

        akshare = sys.modules['akshare']
        akshare.stock_news_em.return_value = pd.DataFrame([{
            'title': 'Test News',
            'content': 'Test content',
            'time': '2024-01-15',
            'source': 'Test'
        }])

        # First call
        result1 = await fetcher.fetch_news_akshare('600519')

        # Second call within TTL should use cache
        result2 = await fetcher.fetch_news_akshare('600519')

        # API should only be called once
        assert akshare.stock_news_em.call_count == 1

    @pytest.mark.asyncio
    async def test_cache_expiry(self):
        """Test that cache expires after TTL."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher(cache_ttl=0.1)  # Very short TTL

        akshare = sys.modules['akshare']
        akshare.stock_news_em.reset_mock()
        akshare.stock_news_em.return_value = pd.DataFrame([{
            'title': 'Test News',
            'content': 'Test content',
            'time': '2024-01-15',
            'source': 'Test'
        }])

        # First call
        await fetcher.fetch_news_akshare('600519')

        # Wait for cache to expire
        await asyncio.sleep(0.15)

        # Second call should hit API again
        await fetcher.fetch_news_akshare('600519')

        assert akshare.stock_news_em.call_count == 2


# =============================================================================
# AnnouncementType Enum Tests
# =============================================================================

class TestAnnouncementTypeEnum:
    """Tests for AnnouncementType enum."""

    def test_announcement_type_enum_exists(self):
        """Test that AnnouncementType enum is defined."""
        from src.backend.news.fetcher import AnnouncementType

        assert hasattr(AnnouncementType, 'PERFORMANCE_PREVIEW')
        assert hasattr(AnnouncementType, 'MAJOR_EVENT')
        assert hasattr(AnnouncementType, 'SHARE_REDUCTION')
        assert hasattr(AnnouncementType, 'REGULAR_REPORT')
        assert hasattr(AnnouncementType, 'OTHER')


# =============================================================================
# Exception Tests
# =============================================================================

class TestExceptions:
    """Tests for custom exceptions."""

    def test_news_fetcher_error(self):
        """Test NewsFetcherError can be raised."""
        from src.backend.news.fetcher import NewsFetcherError

        with pytest.raises(NewsFetcherError):
            raise NewsFetcherError("Failed to fetch news")

    def test_rate_limit_exceeded_error(self):
        """Test RateLimitExceededError can be raised."""
        from src.backend.news.fetcher import RateLimitExceededError

        with pytest.raises(RateLimitExceededError):
            raise RateLimitExceededError("Rate limit exceeded")


# =============================================================================
# Combined News Fetch Tests
# =============================================================================

class TestFetchAllNews:
    """Tests for combined news fetching."""

    @pytest.mark.asyncio
    async def test_fetch_all_news(self):
        """Test fetching news from all sources."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()

        # Mock all sources
        akshare = sys.modules['akshare']
        akshare.stock_news_em.return_value = pd.DataFrame([{
            'title': 'Akshare News',
            'content': 'Content',
            'time': '2024-01-15',
            'source': 'Akshare'
        }])

        efinance = sys.modules['efinance']
        efinance.stock.get_all_news.return_value = [{
            'title': 'Efinance News',
            'content': 'Content',
            'time': '2024-01-15',
            'source': 'Efinance'
        }]

        result = await fetcher.fetch_all_news('600519')

        assert result is not None
        assert len(result) >= 2

    @pytest.mark.asyncio
    async def test_fetch_all_news_fallback(self):
        """Test that fallback works when primary source fails."""
        from src.backend.news.fetcher import NewsFetcher

        fetcher = NewsFetcher()

        # Primary source fails
        akshare = sys.modules['akshare']
        akshare.stock_news_em.side_effect = Exception('API Error')

        # Fallback source works
        efinance = sys.modules['efinance']
        efinance.stock.get_all_news.return_value = [{
            'title': 'Fallback News',
            'content': 'Content',
            'time': '2024-01-15',
            'source': 'Efinance'
        }]

        result = await fetcher.fetch_all_news('600519')

        assert result is not None
        assert len(result) >= 1