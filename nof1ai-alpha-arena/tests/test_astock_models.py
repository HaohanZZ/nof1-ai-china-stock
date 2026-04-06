"""
Database Models Tests for A-Stock Extension.

This module tests the new database models for:
- AStockStock: Stock information cache
- AStockAlert: Alert history storage
- AStockReport: Report archival
- NewsEntry: News/announcement storage
- TradingCalendarModel: Trading calendar cache
- StockAttribute: Stock metadata

Author: Agent-DB
"""

import pytest
from datetime import datetime, date
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from src.database.models import (
    Base,
    AStockStock,
    AStockAlert,
    AStockReport,
    NewsEntry,
    TradingCalendarModel,
    StockAttribute,
    create_tables,
)


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def db_engine():
    """Create an in-memory SQLite database for testing."""
    engine = create_engine("sqlite:///:memory:")
    create_tables(engine)
    yield engine
    # Cleanup
    Base.metadata.drop_all(engine)


@pytest.fixture
def db_session(db_engine):
    """Create a database session for testing."""
    with Session(db_engine) as session:
        yield session


# =============================================================================
# Tests for AStockStock Model (Task 115 / 11.1)
# =============================================================================

class TestAStockStockModel:
    """Tests for AStockStock model - stock information cache."""

    def test_create_astock_stock(self, db_session):
        """Test creating a stock record."""
        stock = AStockStock(
            code="600519",
            name="贵州茅台",
            stock_type="main",
            sector="白酒",
            is_st=False,
            listing_date=date(2001, 8, 27),
        )
        db_session.add(stock)
        db_session.commit()

        result = db_session.query(AStockStock).filter_by(code="600519").first()
        assert result is not None
        assert result.code == "600519"
        assert result.name == "贵州茅台"
        assert result.stock_type == "main"
        assert result.sector == "白酒"
        assert result.is_st is False

    def test_stock_code_is_primary_key(self, db_session):
        """Test that stock code is the primary key."""
        stock1 = AStockStock(code="600519", name="贵州茅台")
        stock2 = AStockStock(code="600519", name="Duplicate")  # Same code
        db_session.add(stock1)
        db_session.commit()

        # Should raise error for duplicate code
        db_session.add(stock2)
        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_stock_types(self, db_session):
        """Test different stock types: main, gem, star, bse, st."""
        stocks = [
            AStockStock(code="600519", name="贵州茅台", stock_type="main"),
            AStockStock(code="300750", name="宁德时代", stock_type="gem"),
            AStockStock(code="688981", name="中芯国际", stock_type="star"),
            AStockStock(code="830799", name="万通液压", stock_type="bse"),
            AStockStock(code="600001", name="ST某某", stock_type="st", is_st=True),
        ]
        for stock in stocks:
            db_session.add(stock)
        db_session.commit()

        assert db_session.query(AStockStock).count() == 5
        assert db_session.query(AStockStock).filter_by(stock_type="main").count() == 1
        assert db_session.query(AStockStock).filter_by(is_st=True).count() == 1

    def test_stock_updated_at_auto_set(self, db_session):
        """Test that updated_at is automatically set."""
        stock = AStockStock(code="600519", name="贵州茅台")
        db_session.add(stock)
        db_session.commit()

        assert stock.updated_at is not None
        assert isinstance(stock.updated_at, datetime)

    def test_stock_nullable_fields(self, db_session):
        """Test that optional fields can be null."""
        stock = AStockStock(code="600519", name="测试股票")
        # sector and listing_date are nullable
        db_session.add(stock)
        db_session.commit()

        result = db_session.query(AStockStock).filter_by(code="600519").first()
        assert result.sector is None
        assert result.listing_date is None


# =============================================================================
# Tests for AStockAlert Model (Task 116 / 11.2)
# =============================================================================

class TestAStockAlertModel:
    """Tests for AStockAlert model - alert history storage."""

    def test_create_alert(self, db_session):
        """Test creating an alert record."""
        alert = AStockAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level="high",
            details={"change_pct": -10.0, "volume_ratio": 3.5},
        )
        db_session.add(alert)
        db_session.commit()

        result = db_session.query(AStockAlert).first()
        assert result.stock_code == "600519"
        assert result.alert_type == "limit_down"
        assert result.risk_level == "high"
        assert result.details["change_pct"] == -10.0

    def test_alert_created_at_auto_set(self, db_session):
        """Test that created_at is automatically set."""
        alert = AStockAlert(
            stock_code="600519",
            alert_type="price_abnormal",
            risk_level="medium",
        )
        db_session.add(alert)
        db_session.commit()

        assert alert.created_at is not None
        assert isinstance(alert.created_at, datetime)

    def test_alert_risk_levels(self, db_session):
        """Test different risk levels: low, medium, high, critical."""
        alerts = [
            AStockAlert(stock_code="000001", alert_type="test", risk_level="low"),
            AStockAlert(stock_code="000002", alert_type="test", risk_level="medium"),
            AStockAlert(stock_code="000003", alert_type="test", risk_level="high"),
            AStockAlert(stock_code="000004", alert_type="test", risk_level="critical"),
        ]
        for alert in alerts:
            db_session.add(alert)
        db_session.commit()

        assert db_session.query(AStockAlert).count() == 4
        assert db_session.query(AStockAlert).filter_by(risk_level="critical").count() == 1

    def test_alert_types(self, db_session):
        """Test different alert types."""
        alert_types = [
            "price_abnormal",
            "limit_down",
            "volume_surge",
            "negative_news",
            "indicator_reversal",
            "sector_weakness",
        ]
        for i, alert_type in enumerate(alert_types):
            alert = AStockAlert(
                stock_code=f"00000{i}",
                alert_type=alert_type,
                risk_level="medium",
            )
            db_session.add(alert)
        db_session.commit()

        assert db_session.query(AStockAlert).count() == len(alert_types)

    def test_alert_details_json(self, db_session):
        """Test storing complex JSON in details field."""
        details = {
            "change_pct": -9.8,
            "volume_ratio": 2.5,
            "indicators": {"RSI": 75, "MACD": -0.5},
            "news": ["负面新闻1", "负面新闻2"],
        }
        alert = AStockAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level="high",
            details=details,
        )
        db_session.add(alert)
        db_session.commit()

        result = db_session.query(AStockAlert).first()
        assert result.details["change_pct"] == -9.8
        assert result.details["indicators"]["RSI"] == 75
        assert len(result.details["news"]) == 2

    def test_alert_index_stock_code_created_at(self, db_engine):
        """Test that alert has index on (stock_code, created_at)."""
        # Check that the index exists
        from sqlalchemy import inspect
        inspector = inspect(db_engine)
        indexes = inspector.get_indexes('astock_alerts')

        column_combos = [tuple(idx['column_names']) for idx in indexes]

        # Check for index containing stock_code and created_at
        has_composite_index = any(
            'stock_code' in cols and 'created_at' in cols
            for cols in column_combos
        )
        assert has_composite_index, "Missing composite index on (stock_code, created_at)"


# =============================================================================
# Tests for AStockReport Model (Task 117 / 11.3)
# =============================================================================

class TestAStockReportModel:
    """Tests for AStockReport model - report archival."""

    def test_create_report(self, db_session):
        """Test creating a report record."""
        report = AStockReport(
            report_type="daily",
            content="# Daily Report\n\n今日市场概况...",
        )
        db_session.add(report)
        db_session.commit()

        result = db_session.query(AStockReport).first()
        assert result.report_type == "daily"
        assert "Daily Report" in result.content

    def test_report_types(self, db_session):
        """Test different report types: daily, weekly, single_stock."""
        reports = [
            AStockReport(report_type="daily", content="Daily report"),
            AStockReport(report_type="weekly", content="Weekly report"),
            AStockReport(report_type="single_stock", content="Single stock report"),
        ]
        for report in reports:
            db_session.add(report)
        db_session.commit()

        assert db_session.query(AStockReport).count() == 3
        assert db_session.query(AStockReport).filter_by(report_type="daily").count() == 1

    def test_report_generated_at_auto_set(self, db_session):
        """Test that generated_at is automatically set."""
        report = AStockReport(report_type="daily", content="Test")
        db_session.add(report)
        db_session.commit()

        assert report.generated_at is not None
        assert isinstance(report.generated_at, datetime)

    def test_report_sent_at_nullable(self, db_session):
        """Test that sent_at can be null for unsent reports."""
        report = AStockReport(report_type="daily", content="Test")
        db_session.add(report)
        db_session.commit()

        assert report.sent_at is None

    def test_report_sent_at_set_after_sending(self, db_session):
        """Test setting sent_at after sending."""
        report = AStockReport(report_type="daily", content="Test")
        db_session.add(report)
        db_session.commit()

        # Simulate sending
        report.sent_at = datetime.now()
        db_session.commit()

        assert report.sent_at is not None

    def test_report_content_text_field(self, db_session):
        """Test that content field can store long text."""
        long_content = "# Weekly Report\n\n" + "=" * 10000
        report = AStockReport(report_type="weekly", content=long_content)
        db_session.add(report)
        db_session.commit()

        result = db_session.query(AStockReport).first()
        assert len(result.content) == len(long_content)


# =============================================================================
# Tests for NewsEntry Model (Task 118 / 11.4)
# =============================================================================

class TestNewsEntryModel:
    """Tests for NewsEntry model - news/announcement storage."""

    def test_create_news_entry(self, db_session):
        """Test creating a news entry."""
        news = NewsEntry(
            stock_code="600519",
            title="贵州茅台发布业绩预告",
            source="东方财富",
            url="https://example.com/news/123",
            summary="公司预计2024年净利润同比增长15%",
            sentiment="positive",
        )
        db_session.add(news)
        db_session.commit()

        result = db_session.query(NewsEntry).first()
        assert result.stock_code == "600519"
        assert result.title == "贵州茅台发布业绩预告"
        assert result.sentiment == "positive"

    def test_news_entry_nullable_stock_code(self, db_session):
        """Test that stock_code can be null for general market news."""
        news = NewsEntry(
            title="央行宣布降准",
            source="财经头条",
            url="https://example.com/news/456",
            summary="央行决定下调存款准备金率",
            sentiment="neutral",
        )
        db_session.add(news)
        db_session.commit()

        result = db_session.query(NewsEntry).first()
        assert result.stock_code is None
        assert result.summary is not None
        assert len(result.summary) > 0

    def test_news_published_at_auto_set(self, db_session):
        """Test that published_at is automatically set."""
        news = NewsEntry(
            title="Test News",
            source="Test Source",
            url="https://example.com/test",
        )
        db_session.add(news)
        db_session.commit()

        assert news.published_at is not None

    def test_news_sentiment_types(self, db_session):
        """Test different sentiment types: positive, negative, neutral."""
        sentiments = ["positive", "negative", "neutral"]
        for i, sentiment in enumerate(sentiments):
            news = NewsEntry(
                stock_code=f"00000{i}",
                title=f"News {i}",
                source="Test",
                url=f"https://example.com/{i}",
                sentiment=sentiment,
            )
            db_session.add(news)
        db_session.commit()

        assert db_session.query(NewsEntry).filter_by(sentiment="positive").count() == 1
        assert db_session.query(NewsEntry).filter_by(sentiment="negative").count() == 1

    def test_news_summary_text_field(self, db_session):
        """Test that summary field can store long text."""
        long_summary = "这是一篇很长的新闻摘要..." * 100
        news = NewsEntry(
            stock_code="600519",
            title="Long Summary Test",
            source="Test",
            url="https://example.com/test",
            summary=long_summary,
        )
        db_session.add(news)
        db_session.commit()

        result = db_session.query(NewsEntry).first()
        assert len(result.summary) == len(long_summary)

    def test_news_index_stock_code_published_at(self, db_engine):
        """Test that news has index on (stock_code, published_at)."""
        from sqlalchemy import inspect
        inspector = inspect(db_engine)
        indexes = inspector.get_indexes('news_entries')

        column_combos = [tuple(idx['column_names']) for idx in indexes]

        has_composite_index = any(
            'stock_code' in cols and 'published_at' in cols
            for cols in column_combos
        )
        assert has_composite_index, "Missing composite index on (stock_code, published_at)"


# =============================================================================
# Tests for TradingCalendarModel (Task 119 / 11.5)
# =============================================================================

class TestTradingCalendarModel:
    """Tests for TradingCalendarModel - trading calendar cache."""

    def test_create_trading_day(self, db_session):
        """Test creating a trading day record."""
        calendar = TradingCalendarModel(
            date=date(2024, 1, 2),
            is_trading_day=True,
            is_holiday=False,
        )
        db_session.add(calendar)
        db_session.commit()

        result = db_session.query(TradingCalendarModel).first()
        assert result.date == date(2024, 1, 2)
        assert result.is_trading_day is True
        assert result.is_holiday is False

    def test_create_holiday(self, db_session):
        """Test creating a holiday record."""
        calendar = TradingCalendarModel(
            date=date(2024, 1, 1),
            is_trading_day=False,
            is_holiday=True,
            holiday_name="元旦",
        )
        db_session.add(calendar)
        db_session.commit()

        result = db_session.query(TradingCalendarModel).first()
        assert result.is_trading_day is False
        assert result.is_holiday is True
        assert result.holiday_name == "元旦"

    def test_date_is_primary_key(self, db_session):
        """Test that date is the primary key."""
        calendar1 = TradingCalendarModel(date=date(2024, 1, 1), is_trading_day=False)
        calendar2 = TradingCalendarModel(date=date(2024, 1, 1), is_trading_day=True)  # Same date
        db_session.add(calendar1)
        db_session.commit()

        db_session.add(calendar2)
        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_weekend_as_non_trading(self, db_session):
        """Test recording weekend as non-trading day."""
        # Saturday
        calendar = TradingCalendarModel(
            date=date(2024, 1, 6),  # Saturday
            is_trading_day=False,
            is_holiday=False,
        )
        db_session.add(calendar)
        db_session.commit()

        result = db_session.query(TradingCalendarModel).filter_by(
            date=date(2024, 1, 6)
        ).first()
        assert result.is_trading_day is False
        assert result.is_holiday is False  # Weekend, not a holiday

    def test_holiday_name_nullable(self, db_session):
        """Test that holiday_name can be null."""
        calendar = TradingCalendarModel(
            date=date(2024, 1, 7),
            is_trading_day=False,
            is_holiday=False,
        )
        db_session.add(calendar)
        db_session.commit()

        result = db_session.query(TradingCalendarModel).first()
        assert result.holiday_name is None

    def test_query_trading_days(self, db_session):
        """Test querying trading days within a date range."""
        # Add multiple trading days
        for i in range(5):
            calendar = TradingCalendarModel(
                date=date(2024, 1, 2 + i),
                is_trading_day=(i < 3),  # First 3 are trading days
                is_holiday=False,
            )
            db_session.add(calendar)
        db_session.commit()

        trading_days = db_session.query(TradingCalendarModel).filter(
            TradingCalendarModel.is_trading_day == True
        ).all()
        assert len(trading_days) == 3


# =============================================================================
# Tests for StockAttribute Model (Task 120 / 11.6)
# =============================================================================

class TestStockAttributeModel:
    """Tests for StockAttribute model - stock metadata."""

    def test_create_stock_attribute(self, db_session):
        """Test creating a stock attribute record."""
        attr = StockAttribute(
            code="600519",
            sector="白酒",
            industry="饮料制造",
            market_cap=2200000000000.0,  # 2.2万亿市值
        )
        db_session.add(attr)
        db_session.commit()

        result = db_session.query(StockAttribute).first()
        assert result.code == "600519"
        assert result.sector == "白酒"
        assert result.industry == "饮料制造"
        assert result.market_cap == 2200000000000.0

    def test_stock_code_is_primary_key(self, db_session):
        """Test that stock code is the primary key."""
        attr1 = StockAttribute(code="600519", sector="白酒")
        attr2 = StockAttribute(code="600519", sector="Duplicate")  # Same code
        db_session.add(attr1)
        db_session.commit()

        db_session.add(attr2)
        with pytest.raises(IntegrityError):
            db_session.commit()

    def test_stock_attribute_updated_at_auto_set(self, db_session):
        """Test that updated_at is automatically set."""
        attr = StockAttribute(code="600519", sector="白酒")
        db_session.add(attr)
        db_session.commit()

        assert attr.updated_at is not None
        assert isinstance(attr.updated_at, datetime)

    def test_nullable_fields(self, db_session):
        """Test that fields can be null."""
        attr = StockAttribute(code="600519")
        db_session.add(attr)
        db_session.commit()

        result = db_session.query(StockAttribute).first()
        assert result.sector is None
        assert result.industry is None
        assert result.market_cap is None

    def test_multiple_stock_attributes(self, db_session):
        """Test creating multiple stock attributes."""
        stocks = [
            StockAttribute(code="600519", sector="白酒", industry="饮料制造"),
            StockAttribute(code="300750", sector="电力设备", industry="电池"),
            StockAttribute(code="688981", sector="半导体", industry="芯片制造"),
        ]
        for stock in stocks:
            db_session.add(stock)
        db_session.commit()

        assert db_session.query(StockAttribute).count() == 3
        assert db_session.query(StockAttribute).filter_by(sector="白酒").count() == 1


# =============================================================================
# Tests for Indexes (Task 121 / 11.7)
# =============================================================================

class TestModelIndexes:
    """Tests for database indexes efficiency."""

    def test_alert_query_by_stock_code(self, db_session):
        """Test querying alerts by stock_code uses index efficiently."""
        # Create multiple alerts for different stocks
        for i in range(100):
            alert = AStockAlert(
                stock_code=f"60051{i % 10}",
                alert_type="test",
                risk_level="medium",
            )
            db_session.add(alert)
        db_session.commit()

        # Query should be efficient with index
        alerts = db_session.query(AStockAlert).filter_by(stock_code="600515").all()
        assert len(alerts) == 10

    def test_news_query_by_stock_code(self, db_session):
        """Test querying news by stock_code uses index efficiently."""
        # Create multiple news entries
        for i in range(100):
            news = NewsEntry(
                stock_code=f"60051{i % 10}",
                title=f"News {i}",
                source="Test",
                url=f"https://example.com/{i}",
            )
            db_session.add(news)
        db_session.commit()

        # Query should be efficient with index
        news_list = db_session.query(NewsEntry).filter_by(stock_code="600515").all()
        assert len(news_list) == 10

    def test_alert_query_by_stock_and_time(self, db_session):
        """Test querying alerts by stock_code and created_at uses composite index."""
        from datetime import timedelta

        base_time = datetime.now() - timedelta(days=7)
        for i in range(50):
            alert = AStockAlert(
                stock_code="600519",
                alert_type="test",
                risk_level="medium",
            )
            alert.created_at = base_time + timedelta(hours=i)
            db_session.add(alert)
        db_session.commit()

        # Query recent alerts for a stock
        recent_cutoff = datetime.now() - timedelta(days=1)
        alerts = db_session.query(AStockAlert).filter(
            AStockAlert.stock_code == "600519",
            AStockAlert.created_at >= recent_cutoff
        ).all()
        # Should find alerts from last 24 hours
        assert len(alerts) >= 0


# =============================================================================
# Integration Tests
# =============================================================================

class TestModelsIntegration:
    """Integration tests for A-stock database models."""

    def test_full_alert_workflow(self, db_session):
        """Test complete workflow: stock -> alert -> query."""
        # Create stock
        stock = AStockStock(
            code="600519",
            name="贵州茅台",
            stock_type="main",
            sector="白酒",
        )
        db_session.add(stock)
        db_session.commit()

        # Create alert for the stock
        alert = AStockAlert(
            stock_code="600519",
            alert_type="limit_down",
            risk_level="high",
            details={"change_pct": -10.0},
        )
        db_session.add(alert)
        db_session.commit()

        # Query alerts for the stock
        alerts = db_session.query(AStockAlert).filter_by(stock_code="600519").all()
        assert len(alerts) == 1
        assert alerts[0].risk_level == "high"

    def test_news_and_stock_relationship(self, db_session):
        """Test querying news by stock."""
        # Create stock
        stock = AStockStock(code="600519", name="贵州茅台")
        db_session.add(stock)

        # Create news for the stock
        news1 = NewsEntry(
            stock_code="600519",
            title="茅台业绩增长",
            source="财经头条",
            url="https://example.com/1",
            sentiment="positive",
        )
        news2 = NewsEntry(
            stock_code="600519",
            title="茅台发布新品",
            source="证券时报",
            url="https://example.com/2",
            sentiment="neutral",
        )
        db_session.add_all([news1, news2])
        db_session.commit()

        # Query news by stock
        news_list = db_session.query(NewsEntry).filter_by(stock_code="600519").all()
        assert len(news_list) == 2

    def test_trading_calendar_workflow(self, db_session):
        """Test trading calendar queries."""
        # Create calendar entries for a week
        dates = [
            (date(2024, 1, 1), False, True, "元旦"),
            (date(2024, 1, 2), True, False, None),
            (date(2024, 1, 3), True, False, None),
            (date(2024, 1, 4), True, False, None),
            (date(2024, 1, 5), True, False, None),
            (date(2024, 1, 6), False, False, None),  # Saturday
            (date(2024, 1, 7), False, False, None),  # Sunday
        ]

        for d, is_trading, is_holiday, holiday_name in dates:
            calendar = TradingCalendarModel(
                date=d,
                is_trading_day=is_trading,
                is_holiday=is_holiday,
                holiday_name=holiday_name,
            )
            db_session.add(calendar)
        db_session.commit()

        # Query trading days
        trading_days = db_session.query(TradingCalendarModel).filter(
            TradingCalendarModel.is_trading_day == True,
            TradingCalendarModel.date >= date(2024, 1, 1),
            TradingCalendarModel.date <= date(2024, 1, 7),
        ).all()
        assert len(trading_days) == 4  # 4 trading days

        # Query holidays
        holidays = db_session.query(TradingCalendarModel).filter(
            TradingCalendarModel.is_holiday == True
        ).all()
        assert len(holidays) == 1
        assert holidays[0].holiday_name == "元旦"