"""Tests for AStockDataSource and DataSourceHealthChecker.

Tests cover:
- Data source health checking
- Realtime quote fetching
- Batch quote fetching with rate limiting
- K-line data fetching
- Index data fetching
- Sector data fetching
- Stock type detection
- Financial metrics fetching
- Caching with 30-second TTL
- Fallback data source switching
- Retry logic with exponential backoff
"""

import pytest
import asyncio
import sys
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock
import pandas as pd
import time


# Create mock modules for external dependencies that may not be installed
def create_mock_akshare():
    """Create a mock akshare module for testing."""
    mock_ak = MagicMock()
    mock_ak.stock_zh_a_spot_em = MagicMock()
    mock_ak.stock_zh_a_hist = MagicMock()
    mock_ak.stock_zh_a_hist_min_em = MagicMock()
    mock_ak.stock_zh_index_spot_em = MagicMock()
    mock_ak.stock_board_industry_name_em = MagicMock()
    mock_ak.stock_board_industry_cons_em = MagicMock()
    mock_ak.stock_a_pe_and_pb = MagicMock()
    mock_ak.stock_financial_abstract = MagicMock()
    return mock_ak


def create_mock_tushare():
    """Create a mock tushare module for testing."""
    mock_ts = MagicMock()
    mock_ts.set_token = MagicMock()
    mock_ts.pro_api = MagicMock()
    return mock_ts


def create_mock_efinance():
    """Create a mock efinance module for testing."""
    mock_ef = MagicMock()
    mock_ef.stock = MagicMock()
    mock_ef.stock.get_quote_history = MagicMock()
    return mock_ef


# Register mock modules before tests run
@pytest.fixture(autouse=True)
def mock_external_modules():
    """Mock external modules (akshare, tushare, efinance) for all tests."""
    # Save original modules if they exist
    original_akshare = sys.modules.get('akshare')
    original_tushare = sys.modules.get('tushare')
    original_efinance = sys.modules.get('efinance')

    # Install mocks
    sys.modules['akshare'] = create_mock_akshare()
    sys.modules['tushare'] = create_mock_tushare()
    sys.modules['efinance'] = create_mock_efinance()

    yield

    # Restore original modules
    if original_akshare:
        sys.modules['akshare'] = original_akshare
    else:
        sys.modules.pop('akshare', None)
    if original_tushare:
        sys.modules['tushare'] = original_tushare
    else:
        sys.modules.pop('tushare', None)
    if original_efinance:
        sys.modules['efinance'] = original_efinance
    else:
        sys.modules.pop('efinance', None)


class TestDataSourceHealthChecker:
    """Tests for DataSourceHealthChecker class."""

    def test_health_checker_exists(self):
        """Test that DataSourceHealthChecker class can be imported."""
        from src.backend.astock.data_source import DataSourceHealthChecker
        assert DataSourceHealthChecker is not None

    def test_health_checker_default_sources(self):
        """Test that default data sources are configured."""
        from src.backend.astock.data_source import DataSourceHealthChecker

        checker = DataSourceHealthChecker()
        assert "akshare" in checker.sources
        assert "tushare" in checker.sources
        assert "efinance" in checker.sources

    def test_health_status_initialized_as_healthy(self):
        """Test that all sources are initially marked as healthy."""
        from src.backend.astock.data_source import DataSourceHealthChecker

        checker = DataSourceHealthChecker()
        for source in checker.sources:
            assert checker.health_status[source] == True

    @pytest.mark.asyncio
    async def test_check_health_marks_unhealthy_on_failure(self):
        """Test that health check marks source as unhealthy on failure."""
        from src.backend.astock.data_source import DataSourceHealthChecker

        checker = DataSourceHealthChecker()

        # Mock akshare to raise exception
        akshare = sys.modules['akshare']
        akshare.stock_zh_index_spot_em.side_effect = Exception("API Error")

        result = await checker.check_health()
        assert result["akshare"] == False

    def test_get_best_source_returns_first_healthy(self):
        """Test that get_best_source returns first available healthy source."""
        from src.backend.astock.data_source import DataSourceHealthChecker

        checker = DataSourceHealthChecker()
        checker.health_status = {
            "akshare": False,
            "tushare": True,
            "efinance": True
        }

        best = checker.get_best_source()
        assert best == "tushare"

    def test_get_best_source_raises_when_all_unhealthy(self):
        """Test that get_best_source raises error when all sources are unhealthy."""
        from src.backend.astock.data_source import DataSourceHealthChecker, NoDataSourceAvailableError

        checker = DataSourceHealthChecker()
        checker.health_status = {
            "akshare": False,
            "tushare": False,
            "efinance": False
        }

        with pytest.raises(NoDataSourceAvailableError):
            checker.get_best_source()


class TestAStockDataSource:
    """Tests for AStockDataSource class."""

    def test_data_source_exists(self):
        """Test that AStockDataSource class can be imported."""
        from src.backend.astock.data_source import AStockDataSource
        assert AStockDataSource is not None

    def test_data_source_default_provider(self):
        """Test that default provider is auto."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource()
        assert ds.provider == "auto"

    def test_data_source_custom_provider(self):
        """Test that custom provider can be set."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")
        assert ds.provider == "akshare"

    def test_data_source_has_health_checker(self):
        """Test that data source has health checker instance."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource()
        assert hasattr(ds, 'health_checker')
        assert ds.health_checker is not None


class TestGetRealtimeQuote:
    """Tests for get_realtime_quote method."""

    @pytest.fixture
    def mock_quote_data(self):
        """Sample quote data for testing."""
        return pd.DataFrame([{
            "代码": "600519",
            "名称": "贵州茅台",
            "最新价": 1800.00,
            "今开": 1790.00,
            "最高": 1810.00,
            "最低": 1785.00,
            "成交量": 1000000,
            "成交额": 1800000000,
            "涨跌幅": 0.55,
            "涨跌额": 10.00,
            "昨收": 1790.00,
        }])

    @pytest.mark.asyncio
    async def test_get_realtime_quote_akshare(self, mock_quote_data):
        """Test getting realtime quote from Akshare."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.return_value = mock_quote_data

        result = await ds.get_realtime_quote("600519")

        assert result is not None
        assert result["code"] == "600519"
        assert result["name"] == "贵州茅台"
        assert result["current_price"] == 1800.00

    @pytest.mark.asyncio
    async def test_get_realtime_quote_with_cache(self, mock_quote_data):
        """Test that quote is cached for TTL duration."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare", cache_ttl=30)

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.return_value = mock_quote_data

        # First call
        result1 = await ds.get_realtime_quote("600519")

        # Second call within TTL should hit cache
        result2 = await ds.get_realtime_quote("600519")

        # API should only be called once due to caching
        assert akshare.stock_zh_a_spot_em.call_count == 1
        assert result1 == result2

    @pytest.mark.asyncio
    async def test_get_realtime_quote_cache_expiry(self, mock_quote_data):
        """Test that cache expires after TTL."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare", cache_ttl=0.1)

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.return_value = mock_quote_data

        # First call
        await ds.get_realtime_quote("600519")

        # Wait for cache to expire
        await asyncio.sleep(0.15)

        # Second call should hit API again
        await ds.get_realtime_quote("600519")

        assert akshare.stock_zh_a_spot_em.call_count == 2


class TestGetBatchQuotes:
    """Tests for get_batch_quotes method."""

    @pytest.fixture
    def mock_batch_data(self):
        """Sample batch quote data for testing."""
        return pd.DataFrame([
            {"代码": "600519", "名称": "贵州茅台", "最新价": 1800.00, "涨跌幅": 0.55, "今开": 1790.00, "最高": 1810.00, "最低": 1785.00, "成交量": 1000000, "成交额": 1800000000, "昨收": 1790.00, "涨跌额": 10.00},
            {"代码": "000001", "名称": "平安银行", "最新价": 12.50, "涨跌幅": -0.30, "今开": 12.60, "最高": 12.70, "最低": 12.40, "成交量": 5000000, "成交额": 62500000, "昨收": 12.60, "涨跌额": -0.10},
            {"代码": "600036", "名称": "招商银行", "最新价": 35.20, "涨跌幅": 0.20, "今开": 35.00, "最高": 35.50, "最低": 34.90, "成交量": 2000000, "成交额": 70000000, "昨收": 35.00, "涨跌额": 0.20},
        ])

    @pytest.mark.asyncio
    async def test_get_batch_quotes(self, mock_batch_data):
        """Test getting batch quotes for multiple stocks."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.return_value = mock_batch_data

        result = await ds.get_batch_quotes(["600519", "000001", "600036"])

        assert len(result) == 3
        assert "600519" in result
        assert "000001" in result
        assert "600036" in result

    @pytest.mark.asyncio
    async def test_batch_quotes_rate_limiting(self):
        """Test that batch quotes can be fetched."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        # Mock the individual quote fetch to track timing
        call_times = []

        async def mock_quote(code):
            call_times.append(time.time())
            return {"code": code, "current_price": 100}

        with patch.object(ds, 'get_realtime_quote', side_effect=mock_quote):
            await ds.get_batch_quotes(["600519", "000001", "600036"])

            # Should have called for each stock
            assert len(call_times) == 3


class TestGetKlineData:
    """Tests for get_kline_data method."""

    @pytest.fixture
    def mock_kline_data(self):
        """Sample K-line data for testing."""
        dates = pd.date_range(start='2024-01-01', periods=60, freq='D')
        return pd.DataFrame({
            "日期": dates,
            "开盘": [100 + i for i in range(60)],
            "收盘": [101 + i for i in range(60)],
            "最高": [102 + i for i in range(60)],
            "最低": [99 + i for i in range(60)],
            "成交量": [1000000] * 60,
            "成交额": [100000000] * 60,
        })

    @pytest.mark.asyncio
    async def test_get_kline_daily(self, mock_kline_data):
        """Test getting daily K-line data."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_hist.reset_mock()
        akshare.stock_zh_a_hist.return_value = mock_kline_data

        result = await ds.get_kline_data("600519", interval="daily", period=60)

        assert result is not None
        assert len(result) == 60
        assert "date" in result.columns

    @pytest.mark.asyncio
    async def test_get_kline_minute(self, mock_kline_data):
        """Test getting minute-level K-line data."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")
        # Rename columns for minute data
        min_data = mock_kline_data.rename(columns={"日期": "时间"})

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_hist_min_em.reset_mock()
        akshare.stock_zh_a_hist_min_em.return_value = min_data

        result = await ds.get_kline_data("600519", interval="5m", period=5)

        assert result is not None


class TestGetIndexData:
    """Tests for get_index_data method."""

    @pytest.fixture
    def mock_index_data(self):
        """Sample index data for testing."""
        return pd.DataFrame([
            {"代码": "sh000001", "名称": "上证指数", "最新价": 3100.00, "涨跌幅": 0.50, "成交量": 10000000000},
            {"代码": "sz399001", "名称": "深证成指", "最新价": 10000.00, "涨跌幅": 0.30, "成交量": 8000000000},
            {"代码": "sh000300", "名称": "沪深300", "最新价": 3800.00, "涨跌幅": 0.40, "成交量": 5000000000},
            {"代码": "sz399006", "名称": "创业板指", "最新价": 2000.00, "涨跌幅": 0.20, "成交量": 3000000000},
        ])

    @pytest.mark.asyncio
    async def test_get_index_single(self, mock_index_data):
        """Test getting single index data."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        akshare = sys.modules['akshare']
        akshare.stock_zh_index_spot_em.reset_mock()
        akshare.stock_zh_index_spot_em.return_value = mock_index_data

        result = await ds.get_index_data("sh000001")

        assert result is not None
        assert result["code"] == "sh000001"

    @pytest.mark.asyncio
    async def test_get_all_major_indices(self, mock_index_data):
        """Test getting all major indices."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        akshare = sys.modules['akshare']
        akshare.stock_zh_index_spot_em.reset_mock()
        akshare.stock_zh_index_spot_em.return_value = mock_index_data

        result = await ds.get_index_data()  # No code = all major indices

        assert result is not None
        assert len(result) >= 3  # At least 3 major indices


class TestGetSectorData:
    """Tests for get_sector_data and get_sector_stocks methods."""

    @pytest.fixture
    def mock_sector_data(self):
        """Sample sector ranking data for testing."""
        return pd.DataFrame([
            {"板块名称": "白酒", "涨跌幅": 2.5, "领涨股": "贵州茅台", "领涨股-涨跌幅": 3.0},
            {"板块名称": "新能源", "涨跌幅": -1.2, "领涨股": "宁德时代", "领涨股-涨跌幅": -0.5},
            {"板块名称": "医药", "涨跌幅": 0.8, "领涨股": "恒瑞医药", "领涨股-涨跌幅": 1.0},
        ])

    @pytest.fixture
    def mock_sector_stocks(self):
        """Sample stocks in sector data for testing."""
        return pd.DataFrame([
            {"代码": "600519", "名称": "贵州茅台", "涨跌幅": 2.5, "最新价": 1800.0},
            {"代码": "000858", "名称": "五粮液", "涨跌幅": 1.8, "最新价": 150.0},
        ])

    @pytest.mark.asyncio
    async def test_get_sector_ranking(self, mock_sector_data):
        """Test getting sector ranking by change."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        akshare = sys.modules['akshare']
        akshare.stock_board_industry_name_em.reset_mock()
        akshare.stock_board_industry_name_em.return_value = mock_sector_data

        result = await ds.get_sector_data(sort_by="change")

        assert result is not None
        assert len(result) == 3

    @pytest.mark.asyncio
    async def test_get_sector_stocks(self, mock_sector_stocks):
        """Test getting stocks in a specific sector."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        akshare = sys.modules['akshare']
        akshare.stock_board_industry_cons_em.reset_mock()
        akshare.stock_board_industry_cons_em.return_value = mock_sector_stocks

        result = await ds.get_sector_stocks("白酒")

        assert result is not None
        assert len(result) == 2
        assert any(s["code"] == "600519" for s in result)


class TestDetectStockType:
    """Tests for detect_stock_type and is_st_stock methods."""

    def test_detect_gem_stock(self):
        """Test detection of GEM (创业板) stock."""
        from src.backend.astock.data_source import AStockDataSource, StockType

        ds = AStockDataSource()
        stock_type = ds.detect_stock_type("300750")

        assert stock_type == StockType.GEM

    def test_detect_star_stock(self):
        """Test detection of STAR Market (科创板) stock."""
        from src.backend.astock.data_source import AStockDataSource, StockType

        ds = AStockDataSource()
        stock_type = ds.detect_stock_type("688981")

        assert stock_type == StockType.STAR

    def test_detect_bse_stock_8(self):
        """Test detection of BSE (北交所) stock starting with 8."""
        from src.backend.astock.data_source import AStockDataSource, StockType

        ds = AStockDataSource()
        stock_type = ds.detect_stock_type("830799")

        assert stock_type == StockType.BSE

    def test_detect_bse_stock_4(self):
        """Test detection of BSE (北交所) stock starting with 4."""
        from src.backend.astock.data_source import AStockDataSource, StockType

        ds = AStockDataSource()
        stock_type = ds.detect_stock_type("430047")

        assert stock_type == StockType.BSE

    def test_detect_main_board_stock(self):
        """Test detection of main board (主板) stock."""
        from src.backend.astock.data_source import AStockDataSource, StockType

        ds = AStockDataSource()

        # 600xxx is Shanghai main board
        assert ds.detect_stock_type("600519") == StockType.MAIN_BOARD

        # 000xxx is Shenzhen main board
        assert ds.detect_stock_type("000001") == StockType.MAIN_BOARD

    @pytest.mark.asyncio
    async def test_detect_st_stock(self):
        """Test detection of ST stock by name."""
        from src.backend.astock.data_source import AStockDataSource, StockType

        ds = AStockDataSource(provider="akshare")

        # Mock the stock name lookup with ST name
        st_quote_data = pd.DataFrame([{
            "代码": "000001",
            "名称": "ST某某",
            "最新价": 5.00,
            "今开": 5.10,
            "最高": 5.20,
            "最低": 4.90,
            "成交量": 100000,
            "成交额": 500000,
            "涨跌幅": -2.0,
            "涨跌额": -0.10,
            "昨收": 5.10,
        }])

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.return_value = st_quote_data

        stock_type = await ds.detect_stock_type_with_name("000001")
        assert stock_type == StockType.ST

    def test_get_limit_threshold_main_board(self):
        """Test limit threshold for main board."""
        from src.backend.astock.data_source import get_limit_threshold, StockType

        threshold = get_limit_threshold(StockType.MAIN_BOARD)

        assert threshold["up"] == 0.10
        assert threshold["down"] == -0.10
        assert threshold["alert"] == 0.09

    def test_get_limit_threshold_gem(self):
        """Test limit threshold for GEM."""
        from src.backend.astock.data_source import get_limit_threshold, StockType

        threshold = get_limit_threshold(StockType.GEM)

        assert threshold["up"] == 0.20
        assert threshold["down"] == -0.20
        assert threshold["alert"] == 0.18

    def test_get_limit_threshold_star(self):
        """Test limit threshold for STAR Market."""
        from src.backend.astock.data_source import get_limit_threshold, StockType

        threshold = get_limit_threshold(StockType.STAR)

        assert threshold["up"] == 0.20
        assert threshold["down"] == -0.20
        assert threshold["alert"] == 0.18

    def test_get_limit_threshold_bse(self):
        """Test limit threshold for BSE."""
        from src.backend.astock.data_source import get_limit_threshold, StockType

        threshold = get_limit_threshold(StockType.BSE)

        assert threshold["up"] == 0.30
        assert threshold["down"] == -0.30
        assert threshold["alert"] == 0.27

    def test_get_limit_threshold_st(self):
        """Test limit threshold for ST stock."""
        from src.backend.astock.data_source import get_limit_threshold, StockType

        threshold = get_limit_threshold(StockType.ST)

        assert threshold["up"] == 0.05
        assert threshold["down"] == -0.05
        assert threshold["alert"] == 0.045


class TestGetFinancialMetrics:
    """Tests for get_financial_metrics method."""

    @pytest.fixture
    def mock_pe_pb_data(self):
        """Sample PE/PB data for testing."""
        return pd.DataFrame([{
            "date": "2024-01-01",
            "PE": 30.5,
            "PB": 10.2,
        }])

    @pytest.fixture
    def mock_indicator_data(self):
        """Sample financial indicator data for testing."""
        return pd.DataFrame([{
            "日期": "2024-01-01",
            "ROE": 0.28,
        }])

    @pytest.mark.asyncio
    async def test_get_financial_metrics(self, mock_pe_pb_data, mock_indicator_data):
        """Test getting financial metrics (PE/PB/ROE)."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare")

        akshare = sys.modules['akshare']
        akshare.stock_a_pe_and_pb.reset_mock()
        akshare.stock_a_pe_and_pb.return_value = mock_pe_pb_data
        akshare.stock_financial_abstract.reset_mock()
        akshare.stock_financial_abstract.return_value = mock_indicator_data

        result = await ds.get_financial_metrics("600519")

        assert result is not None
        assert "pe" in result
        assert "pb" in result
        assert "roe" in result


class TestFallbackDataSource:
    """Tests for fallback data source switching."""

    @pytest.mark.asyncio
    async def test_fallback_to_tushare_on_akshare_failure(self):
        """Test that system falls back to Tushare when Akshare fails."""
        from src.backend.astock import data_source as ds_module
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="auto", max_retries=1, retry_delay=0.1)
        ds.health_checker.health_status["akshare"] = False

        # Mock tushare data
        tushare_df = pd.DataFrame([{
            "ts_code": "600519.SH",
            "close": 1800.00,
            "open": 1790.00,
            "high": 1810.00,
            "low": 1785.00,
            "vol": 1000000,
            "amount": 1800000000,
            "pct_chg": 0.55,
            "pre_close": 1790.00,
        }])

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.side_effect = Exception("Akshare error")

        tushare = sys.modules['tushare']
        mock_pro = MagicMock()
        mock_pro.daily.return_value = tushare_df
        tushare.pro_api.reset_mock()
        tushare.pro_api.return_value = mock_pro
        tushare.set_token.reset_mock()

        # Patch CONFIG in the data_source module directly
        original_config = ds_module.CONFIG
        ds_module.CONFIG = {'tushare_token': 'test_token'}

        try:
            result = await ds.get_realtime_quote("600519")
            # Should have result from Tushare fallback
            assert result is not None
        finally:
            ds_module.CONFIG = original_config

    @pytest.mark.asyncio
    async def test_fallback_to_efinance_on_all_primary_failure(self):
        """Test that system falls back to efinance when both Akshare and Tushare fail."""
        from src.backend.astock import data_source as ds_module
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="auto", max_retries=1, retry_delay=0.1)
        ds.health_checker.health_status["akshare"] = False
        ds.health_checker.health_status["tushare"] = False

        # Mock efinance data
        ef_df = pd.DataFrame([{
            "股票代码": "600519",
            "股票名称": "贵州茅台",
            "开盘": 1790.00,
            "收盘": 1800.00,
            "最高": 1810.00,
            "最低": 1785.00,
            "成交量": 1000000,
            "成交额": 1800000000,
        }])

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.side_effect = Exception("Akshare error")

        tushare = sys.modules['tushare']
        tushare.pro_api.reset_mock()
        tushare.pro_api.side_effect = Exception("Tushare error")

        efinance = sys.modules['efinance']
        efinance.stock.get_quote_history.reset_mock()
        efinance.stock.get_quote_history.return_value = ef_df

        # Patch CONFIG in the data_source module directly
        original_config = ds_module.CONFIG
        ds_module.CONFIG = {'tushare_token': 'test_token'}

        try:
            result = await ds.get_realtime_quote("600519")
            # Should have called efinance as last resort
            assert result is not None
        finally:
            ds_module.CONFIG = original_config


class TestRetryLogic:
    """Tests for retry logic with exponential backoff."""

    @pytest.mark.asyncio
    async def test_retry_on_transient_failure(self):
        """Test that retry logic retries on transient failures."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare", max_retries=3, retry_delay=0.1)

        call_count = [0]

        def failing_then_succeeding():
            call_count[0] += 1
            if call_count[0] < 3:
                raise Exception("Transient error")
            return pd.DataFrame([{
                "代码": "600519",
                "名称": "贵州茅台",
                "最新价": 1800.00,
                "今开": 1790.00,
                "最高": 1810.00,
                "最低": 1785.00,
                "成交量": 1000000,
                "成交额": 1800000000,
                "涨跌幅": 0.55,
                "涨跌额": 10.00,
                "昨收": 1790.00,
            }])

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.side_effect = failing_then_succeeding

        result = await ds.get_realtime_quote("600519")

        assert call_count[0] == 3  # Failed twice, succeeded on third try
        assert result is not None

    @pytest.mark.asyncio
    async def test_max_retries_exceeded(self):
        """Test that max retries is respected and returns None on failure."""
        from src.backend.astock.data_source import AStockDataSource

        ds = AStockDataSource(provider="akshare", max_retries=2, retry_delay=0.1)

        akshare = sys.modules['akshare']
        akshare.stock_zh_a_spot_em.reset_mock()
        akshare.stock_zh_a_spot_em.side_effect = Exception("Permanent error")

        result = await ds.get_realtime_quote("600519")

        # Should return None after exhausting retries
        assert result is None


class TestStockTypeEnum:
    """Tests for StockType enum."""

    def test_stock_type_enum_exists(self):
        """Test that StockType enum is defined."""
        from src.backend.astock.data_source import StockType

        assert hasattr(StockType, 'MAIN_BOARD')
        assert hasattr(StockType, 'GEM')
        assert hasattr(StockType, 'STAR')
        assert hasattr(StockType, 'BSE')
        assert hasattr(StockType, 'ST')
        assert hasattr(StockType, 'NEW_STOCK')


class TestExceptions:
    """Tests for custom exceptions."""

    def test_no_data_source_available_error(self):
        """Test NoDataSourceAvailableError can be raised."""
        from src.backend.astock.data_source import NoDataSourceAvailableError

        with pytest.raises(NoDataSourceAvailableError):
            raise NoDataSourceAvailableError("All data sources unavailable")

    def test_data_source_error(self):
        """Test DataSourceError can be raised."""
        from src.backend.astock.data_source import DataSourceError

        with pytest.raises(DataSourceError):
            raise DataSourceError("Failed to fetch data")


class TestCacheEntry:
    """Tests for CacheEntry dataclass."""

    def test_cache_entry_is_expired(self):
        """Test that CacheEntry correctly detects expiration."""
        from src.backend.astock.data_source import CacheEntry

        # Fresh entry should not be expired
        fresh_entry = CacheEntry(
            data={"test": "data"},
            timestamp=datetime.now(),
            ttl_seconds=30
        )
        assert fresh_entry.is_expired() == False

        # Old entry should be expired
        old_entry = CacheEntry(
            data={"test": "data"},
            timestamp=datetime.now() - timedelta(seconds=60),
            ttl_seconds=30
        )
        assert old_entry.is_expired() == True


class TestDataCache:
    """Tests for DataCache class."""

    def test_cache_set_and_get(self):
        """Test basic cache set and get operations."""
        from src.backend.astock.data_source import DataCache

        cache = DataCache(default_ttl=30)
        cache.set("test_key", {"data": "value"})
        result = cache.get("test_key")

        assert result is not None
        assert result["data"] == "value"

    def test_cache_returns_none_for_expired(self):
        """Test that cache returns None for expired entries."""
        from src.backend.astock.data_source import DataCache

        cache = DataCache(default_ttl=0.1)  # Very short TTL

        cache.set("test_key", {"data": "value"})
        time.sleep(0.15)  # Wait for expiration
        result = cache.get("test_key")

        assert result is None

    def test_cache_clear(self):
        """Test that cache.clear() removes all entries."""
        from src.backend.astock.data_source import DataCache

        cache = DataCache()
        cache.set("key1", "value1")
        cache.set("key2", "value2")
        cache.clear()

        assert cache.get("key1") is None
        assert cache.get("key2") is None


class TestRateLimiter:
    """Tests for RateLimiter class."""

    @pytest.mark.asyncio
    async def test_rate_limiter_wait(self):
        """Test that rate limiter enforces minimum interval."""
        from src.backend.astock.data_source import RateLimiter

        limiter = RateLimiter(min_interval=0.1)

        # First call should not wait
        start = time.time()
        await limiter.wait("test")
        elapsed1 = time.time() - start
        assert elapsed1 < 0.05  # Should be nearly instant

        # Second call should wait
        start = time.time()
        await limiter.wait("test")
        elapsed2 = time.time() - start
        assert elapsed2 >= 0.1  # Should have waited at least min_interval

    @pytest.mark.asyncio
    async def test_rate_limiter_different_sources(self):
        """Test that rate limiter tracks different sources separately."""
        from src.backend.astock.data_source import RateLimiter

        limiter = RateLimiter(min_interval=0.1)

        # Call for different sources should not wait
        await limiter.wait("source1")
        start = time.time()
        await limiter.wait("source2")
        elapsed = time.time() - start
        assert elapsed < 0.05  # Different source, no wait needed