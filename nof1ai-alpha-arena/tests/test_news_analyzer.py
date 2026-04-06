"""Tests for NewsAnalyzer class.

Tests cover:
- LLM news sentiment analysis
- Key points extraction (extract_key_points)
- Announcement summarization (summarize_announcement)
- High priority detection (detect_high_priority)
- Rate limiting (<=5 requests/minute)
- Mock LLM responses
"""

import pytest
import asyncio
import sys
import time
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, AsyncMock
import json


# =============================================================================
# Mock Modules
# =============================================================================

def create_mock_requests():
    """Create a mock requests module for testing."""
    mock_req = MagicMock()
    mock_req.post = MagicMock()
    mock_req.get = MagicMock()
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

def mock_llm_sentiment_response():
    """Generate mock LLM response for sentiment analysis."""
    return {
        "sentiment": "positive",
        "sentiment_score": 0.75,
        "key_points": [
            "公司业绩预期增长",
            "新产品发布",
            "市场份额提升"
        ],
        "impact_level": "high",
        "reasoning": "业绩预告显示净利润大幅增长，属于重大利好消息"
    }


def mock_llm_summary_response():
    """Generate mock LLM response for announcement summary."""
    return {
        "summary": "贵州茅台预计2024年第一季度净利润同比增长50%-80%",
        "key_data": {
            "net_profit_change": "50%-80%",
            "period": "2024Q1"
        },
        "impact": "positive",
        "priority": "high"
    }


# =============================================================================
# NewsAnalyzer Class Tests
# =============================================================================

class TestNewsAnalyzerExists:
    """Tests that NewsAnalyzer class exists and can be imported."""

    def test_news_analyzer_exists(self):
        """Test that NewsAnalyzer class can be imported."""
        from src.backend.news.analyzer import NewsAnalyzer
        assert NewsAnalyzer is not None

    def test_news_analyzer_has_required_methods(self):
        """Test that NewsAnalyzer has all required methods."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()
        assert hasattr(analyzer, 'analyze_sentiment')
        assert hasattr(analyzer, 'extract_key_points')
        assert hasattr(analyzer, 'summarize_announcement')
        assert hasattr(analyzer, 'detect_high_priority')


# =============================================================================
# Sentiment Analysis Tests (Task 47)
# =============================================================================

class TestAnalyzeSentiment:
    """Tests for analyze_sentiment method."""

    @pytest.fixture
    def mock_news_item(self):
        """Sample news item for testing."""
        return {
            'title': '贵州茅台发布业绩预告',
            'content': '公司预计2024年第一季度净利润同比增长50%-80%，主要受益于产品销量增长和价格提升。',
            'time': '2024-04-01 10:30',
            'source': '东方财富'
        }

    @pytest.mark.asyncio
    async def test_analyze_sentiment_success(self, mock_news_item):
        """Test successful sentiment analysis."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        # Mock LLM response
        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_sentiment_response()

            result = await analyzer.analyze_sentiment(mock_news_item)

            assert result is not None
            assert result['sentiment'] in ['positive', 'negative', 'neutral']
            assert 'sentiment_score' in result

    @pytest.mark.asyncio
    async def test_analyze_sentiment_positive(self, mock_news_item):
        """Test positive sentiment detection."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        positive_response = {
            "sentiment": "positive",
            "sentiment_score": 0.85,
            "key_points": ["业绩增长"],
            "impact_level": "high"
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = positive_response

            result = await analyzer.analyze_sentiment(mock_news_item)

            assert result['sentiment'] == 'positive'
            assert result['sentiment_score'] > 0.5

    @pytest.mark.asyncio
    async def test_analyze_sentiment_negative(self):
        """Test negative sentiment detection."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        negative_news = {
            'title': '茅台股价大跌',
            'content': '受市场影响，茅台股价今日下跌5%',
            'time': '2024-04-01',
            'source': '东方财富'
        }

        negative_response = {
            "sentiment": "negative",
            "sentiment_score": -0.6,
            "key_points": ["股价下跌"],
            "impact_level": "medium"
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = negative_response

            result = await analyzer.analyze_sentiment(negative_news)

            assert result['sentiment'] == 'negative'
            assert result['sentiment_score'] < 0

    @pytest.mark.asyncio
    async def test_analyze_sentiment_batch(self):
        """Test batch sentiment analysis."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        news_items = [
            {'title': 'News 1', 'content': 'Content 1'},
            {'title': 'News 2', 'content': 'Content 2'},
            {'title': 'News 3', 'content': 'Content 3'},
        ]

        mock_response = {
            "sentiment": "neutral",
            "sentiment_score": 0.0,
            "key_points": [],
            "impact_level": "low"
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            results = await analyzer.analyze_sentiment_batch(news_items)

            assert results is not None
            assert len(results) == 3


# =============================================================================
# Key Points Extraction Tests (Task 48)
# =============================================================================

class TestExtractKeyPoints:
    """Tests for extract_key_points method."""

    @pytest.mark.asyncio
    async def test_extract_key_points_success(self):
        """Test successful key points extraction."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        news_item = {
            'title': '贵州茅台业绩预告',
            'content': '预计净利润增长50%-80%，营收增长30%，主要由于产品提价和销量增加。'
        }

        mock_response = {
            "key_points": [
                "净利润增长50%-80%",
                "营收增长30%",
                "产品提价",
                "销量增加"
            ]
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            result = await analyzer.extract_key_points(news_item)

            assert result is not None
            assert len(result) >= 1

    @pytest.mark.asyncio
    async def test_extract_key_points_empty_content(self):
        """Test extraction from empty content."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        news_item = {
            'title': 'Test Title',
            'content': ''
        }

        result = await analyzer.extract_key_points(news_item)

        assert result == [] or result is None

    @pytest.mark.asyncio
    async def test_extract_key_points_max_limit(self):
        """Test that key points are limited to reasonable number."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        news_item = {
            'title': 'Long News',
            'content': 'Very long content with many points...'
        }

        mock_response = {
            "key_points": [f"Point {i}" for i in range(20)]  # 20 points
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            result = await analyzer.extract_key_points(news_item, max_points=5)

            # Should be limited to max_points
            assert len(result) <= 5


# =============================================================================
# Announcement Summarization Tests (Task 49)
# =============================================================================

class TestSummarizeAnnouncement:
    """Tests for summarize_announcement method."""

    @pytest.mark.asyncio
    async def test_summarize_announcement_success(self):
        """Test successful announcement summarization."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '2024年第一季度业绩预告',
            'content': '公司预计2024年第一季度实现归属于上市公司股东的净利润为人民币55亿元至60亿元，与上年同期相比增长50%至80%。',
            'type': '业绩预告',
            'date': '2024-04-01'
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_llm_summary_response()

            result = await analyzer.summarize_announcement(announcement)

            assert result is not None
            assert 'summary' in result
            assert len(result['summary']) > 0

    @pytest.mark.asyncio
    async def test_summarize_with_key_data(self):
        """Test that summary includes key data extraction."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '2024年年度报告摘要',
            'content': '2024年营业收入1000亿元，同比增长15%；净利润200亿元，同比增长20%；每股收益15元。',
            'type': '定期报告',
            'date': '2024-04-15'
        }

        mock_response = {
            "summary": "2024年营收1000亿(+15%)，净利润200亿(+20%)，EPS 15元",
            "key_data": {
                "revenue": "1000亿元",
                "revenue_change": "15%",
                "net_profit": "200亿元",
                "net_profit_change": "20%",
                "eps": "15元"
            },
            "impact": "positive"
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            result = await analyzer.summarize_announcement(announcement)

            assert result is not None
            assert 'key_data' in result

    @pytest.mark.asyncio
    async def test_summarize_share_reduction(self):
        """Test summarization of share reduction announcement."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '关于控股股东减持股份计划公告',
            'content': '控股股东茅台集团计划在6个月内减持不超过公司总股本的2%，减持原因系自身资金需求。',
            'type': '减持公告',
            'date': '2024-03-10'
        }

        mock_response = {
            "summary": "控股股东计划减持不超过2%",
            "key_data": {
                "reduction_pct": "2%",
                "period": "6个月",
                "reason": "自身资金需求"
            },
            "impact": "negative",
            "priority": "high"
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_response

            result = await analyzer.summarize_announcement(announcement)

            assert result is not None
            assert result['impact'] == 'negative'


# =============================================================================
# High Priority Detection Tests (Task 50-52)
# =============================================================================

class TestDetectHighPriority:
    """Tests for detect_high_priority method."""

    def test_detect_performance_preview_high_priority(self):
        """Test that performance preview is detected as high priority."""
        from src.backend.news.analyzer import NewsAnalyzer, AnnouncementType

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '2024年第一季度业绩预告',
            'type': AnnouncementType.PERFORMANCE_PREVIEW,
            'content': '预计净利润增长50%-80%'
        }

        result = analyzer.detect_high_priority(announcement)

        assert result == True

    def test_detect_major_event_high_priority(self):
        """Test that major event is detected as high priority."""
        from src.backend.news.analyzer import NewsAnalyzer, AnnouncementType

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '关于重大资产重组的公告',
            'type': AnnouncementType.MAJOR_EVENT,
            'content': '公司拟进行重大资产重组'
        }

        result = analyzer.detect_high_priority(announcement)

        assert result == True

    def test_detect_share_reduction_high_priority(self):
        """Test that share reduction is detected as high priority."""
        from src.backend.news.analyzer import NewsAnalyzer, AnnouncementType

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '关于控股股东减持股份的公告',
            'type': AnnouncementType.SHARE_REDUCTION,
            'content': '控股股东计划减持5%'
        }

        result = analyzer.detect_high_priority(announcement)

        assert result == True

    def test_detect_regular_report_not_high_priority(self):
        """Test that regular report is not high priority."""
        from src.backend.news.analyzer import NewsAnalyzer, AnnouncementType

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '2024年年度报告',
            'type': AnnouncementType.REGULAR_REPORT,
            'content': '公司年度报告'
        }

        result = analyzer.detect_high_priority(announcement)

        # Regular reports are medium priority, not high
        assert result == False

    def test_detect_other_not_high_priority(self):
        """Test that other announcements are not high priority."""
        from src.backend.news.analyzer import NewsAnalyzer, AnnouncementType

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '关于召开股东大会的通知',
            'type': AnnouncementType.OTHER,
            'content': '股东大会通知'
        }

        result = analyzer.detect_high_priority(announcement)

        assert result == False

    def test_detect_high_priority_from_content(self):
        """Test detecting high priority from content keywords."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        announcement = {
            'title': '重要公告',
            'content': '公司预计业绩将发生重大亏损，净利润同比下降超过50%'
        }

        result = analyzer.detect_high_priority(announcement)

        # Contains keywords indicating high priority
        assert result == True


# =============================================================================
# Rate Limiting Tests (Task 53)
# =============================================================================

class TestRateLimiting:
    """Tests for rate limiting (<=5 requests/minute)."""

    @pytest.mark.asyncio
    async def test_rate_limit_enforced(self):
        """Test that rate limiting is enforced."""
        from src.backend.news.analyzer import NewsAnalyzer, LLMRateLimiter

        # Create rate limiter directly and test its behavior
        limiter = LLMRateLimiter(max_per_minute=5)

        # Initially should be able to request
        assert limiter.can_request() == True

        # Simulate 5 requests
        for i in range(5):
            limiter._request_times.append(time.time())

        # Should not be able to request after 5 requests
        assert limiter.can_request() == False

        # Get status should show correct count
        status = limiter.get_status()
        assert status['requests_in_window'] == 5
        assert status['can_request'] == False

    @pytest.mark.asyncio
    async def test_rate_limit_batch_requests(self):
        """Test that batch requests respect rate limit."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer(rate_limit_per_minute=5)

        news_items = [
            {'title': f'News {i}', 'content': f'Content {i}'}
            for i in range(5)
        ]

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = {"sentiment": "neutral"}

            results = await analyzer.analyze_sentiment_batch(news_items)

            assert len(results) == 5

    def test_get_rate_limit_status(self):
        """Test getting current rate limit status."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer(rate_limit_per_minute=5)

        status = analyzer.get_rate_limit_status()

        assert status is not None
        assert 'requests_in_window' in status
        assert 'can_request' in status


# =============================================================================
# LLM Integration Tests
# =============================================================================

class TestLLMIntegration:
    """Tests for LLM integration."""

    @pytest.mark.asyncio
    async def test_llm_prompt_sentiment(self):
        """Test that correct prompt is sent for sentiment analysis."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        news_item = {
            'title': 'Test Title',
            'content': 'Test Content'
        }

        captured_prompt = None

        async def capture_prompt(prompt, **kwargs):
            captured_prompt = prompt
            return {"sentiment": "neutral"}

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = {"sentiment": "neutral"}

            await analyzer.analyze_sentiment(news_item)

            # Verify LLM was called
            assert mock_llm.called

    @pytest.mark.asyncio
    async def test_llm_fallback_on_error(self):
        """Test that fallback is used when LLM fails."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        news_item = {'title': 'Test', 'content': 'Content'}

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.side_effect = Exception('LLM Error')

            result = await analyzer.analyze_sentiment(news_item)

            # Should return fallback result on error
            assert result is not None
            assert result['sentiment'] == 'unknown' or result.get('error')


# =============================================================================
# Sentiment Score Tests
# =============================================================================

class TestSentimentScore:
    """Tests for sentiment score calculation."""

    def test_sentiment_score_range(self):
        """Test that sentiment score is in valid range."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        # Mock response with score outside typical range
        result = analyzer._validate_sentiment_result({
            'sentiment': 'positive',
            'sentiment_score': 1.5  # Should be clamped to [-1, 1]
        })

        assert result['sentiment_score'] <= 1.0
        assert result['sentiment_score'] >= -1.0

    def test_sentiment_score_clamping(self):
        """Test that extreme scores are clamped."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        result = analyzer._validate_sentiment_result({
            'sentiment': 'negative',
            'sentiment_score': -2.0  # Should be clamped to -1
        })

        assert result['sentiment_score'] >= -1.0


# =============================================================================
# Priority Level Tests
# =============================================================================

class TestPriorityLevels:
    """Tests for priority level determination."""

    def test_get_priority_levels(self):
        """Test that priority levels are defined."""
        from src.backend.news.analyzer import PriorityLevel

        assert hasattr(PriorityLevel, 'HIGH')
        assert hasattr(PriorityLevel, 'MEDIUM')
        assert hasattr(PriorityLevel, 'LOW')

    def test_priority_from_sentiment(self):
        """Test determining priority from sentiment and impact."""
        from src.backend.news.analyzer import NewsAnalyzer, PriorityLevel

        analyzer = NewsAnalyzer()

        result = analyzer._determine_priority(
            sentiment_score=0.8,
            impact_level='high'
        )

        assert result == PriorityLevel.HIGH


# =============================================================================
# Combined Analysis Tests
# =============================================================================

class TestCombinedAnalysis:
    """Tests for combined analysis workflow."""

    @pytest.mark.asyncio
    async def test_full_analysis_workflow(self):
        """Test complete analysis workflow for a news item."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        news_item = {
            'title': '贵州茅台发布业绩预告',
            'content': '预计净利润增长50%-80%',
            'time': '2024-04-01',
            'source': '东方财富'
        }

        mock_sentiment = {
            'sentiment': 'positive',
            'sentiment_score': 0.75,
            'key_points': ['业绩增长'],
            'impact_level': 'high'
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_sentiment

            result = await analyzer.analyze_full(news_item)

            assert result is not None
            assert 'sentiment' in result
            assert 'key_points' in result
            assert 'priority' in result

    @pytest.mark.asyncio
    async def test_analyze_announcements_batch(self):
        """Test batch analysis of announcements."""
        from src.backend.news.analyzer import NewsAnalyzer

        analyzer = NewsAnalyzer()

        announcements = [
            {'title': f'Announcement {i}', 'content': f'Content {i}'}
            for i in range(3)
        ]

        mock_summary = {
            'summary': 'Test summary',
            'impact': 'neutral',
            'priority': 'medium'
        }

        with patch.object(analyzer, '_call_llm', new_callable=AsyncMock) as mock_llm:
            mock_llm.return_value = mock_summary

            results = await analyzer.analyze_announcements_batch(announcements)

            assert results is not None
            assert len(results) == 3


# =============================================================================
# Exception Tests
# =============================================================================

class TestExceptions:
    """Tests for custom exceptions."""

    def test_news_analyzer_error(self):
        """Test NewsAnalyzerError can be raised."""
        from src.backend.news.analyzer import NewsAnalyzerError

        with pytest.raises(NewsAnalyzerError):
            raise NewsAnalyzerError("Analysis failed")

    def test_llm_rate_limit_error(self):
        """Test LLMRateLimitError can be raised."""
        from src.backend.news.analyzer import LLMRateLimitError

        with pytest.raises(LLMRateLimitError):
            raise LLMRateLimitError("Rate limit exceeded")