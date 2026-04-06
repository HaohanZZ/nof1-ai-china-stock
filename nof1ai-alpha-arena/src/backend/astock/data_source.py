"""
A-Stock Data Source Module

Provides unified interface for fetching A-share market data from multiple sources:
- Akshare (primary)
- Tushare (backup, requires token)
- efinance (minute-level data)

Features:
- Health checking for data sources
- Automatic fallback on source failure
- Retry logic with exponential backoff
- Rate limiting to avoid API blocks
- Caching with configurable TTL
- Stock type detection (主板/创业板/科创板/北交所/ST)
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

class DataSourceError(Exception):
    """Base exception for data source errors."""
    pass


class NoDataSourceAvailableError(DataSourceError):
    """Raised when all data sources are unavailable."""
    pass


class RetryExhaustedError(DataSourceError):
    """Raised when max retries exceeded."""
    pass


# =============================================================================
# Stock Type Enum
# =============================================================================

class StockType(Enum):
    """Stock type classification for A-share market."""
    MAIN_BOARD = "main"        # 主板 (Shanghai/Shenzhen main board)
    GEM = "gem"               # 创业板 (ChiNext, 300xxx)
    STAR = "star"             # 科创板 (STAR Market, 688xxx)
    BSE = "bse"               # 北交所 (Beijing Stock Exchange, 8xxx/4xx)
    ST = "st"                 # ST股票 (Special Treatment, ±5% limit)
    NEW_STOCK = "new"         # 新股 (New listing, no limit for first 5 days)


# =============================================================================
# Limit Threshold Configuration
# =============================================================================

def get_limit_threshold(stock_type: StockType) -> Dict[str, Optional[float]]:
    """
    Get limit-up/down thresholds based on stock type.

    Args:
        stock_type: Type of stock (MAIN_BOARD, GEM, STAR, BSE, ST, NEW_STOCK)

    Returns:
        Dict with 'up', 'down', 'alert' thresholds (as percentages)

    Example:
        >>> get_limit_threshold(StockType.GEM)
        {'up': 0.20, 'down': -0.20, 'alert': 0.18}
    """
    limits = {
        StockType.MAIN_BOARD: {"up": 0.10, "down": -0.10, "alert": 0.09},
        StockType.GEM: {"up": 0.20, "down": -0.20, "alert": 0.18},
        StockType.STAR: {"up": 0.20, "down": -0.20, "alert": 0.18},
        StockType.BSE: {"up": 0.30, "down": -0.30, "alert": 0.27},
        StockType.ST: {"up": 0.05, "down": -0.05, "alert": 0.045},
        StockType.NEW_STOCK: {"up": None, "down": None, "alert": 0.15},
    }
    return limits.get(stock_type, limits[StockType.MAIN_BOARD])


# =============================================================================
# Data Source Health Checker
# =============================================================================

class DataSourceHealthChecker:
    """
    Monitors health status of multiple data sources.

    Periodically checks each source's availability and maintains
    health status for intelligent source selection.
    """

    def __init__(
        self,
        sources: List[str] = None,
        health_check_interval: int = 300  # 5 minutes
    ):
        """
        Initialize health checker.

        Args:
            sources: List of data source names (default: akshare, tushare, efinance)
            health_check_interval: Seconds between health checks
        """
        self.sources = sources or ["akshare", "tushare", "efinance"]
        self.health_status: Dict[str, bool] = {s: True for s in self.sources}
        self.health_check_interval = health_check_interval
        self._last_check: Dict[str, datetime] = {}
        self.logger = logging.getLogger(self.__class__.__name__)

    async def check_health(self) -> Dict[str, bool]:
        """
        Check health of all data sources.

        Returns:
            Dict mapping source name to health status (True/False)
        """
        for source in self.sources:
            try:
                result = await self._test_request(source)
                self.health_status[source] = result is not None
                self._last_check[source] = datetime.now()
            except Exception as e:
                self.logger.warning(f"Health check failed for {source}: {e}")
                self.health_status[source] = False

        return self.health_status

    async def _test_request(self, source: str) -> Optional[Any]:
        """
        Send test request to a data source.

        Args:
            source: Name of data source to test

        Returns:
            Test result or None on failure
        """
        try:
            if source == "akshare":
                import akshare as ak
                # Test with a simple index query
                df = ak.stock_zh_index_spot_em()
                return df is not None and len(df) > 0

            elif source == "tushare":
                import tushare as ts
                token = CONFIG.get("tushare_token")
                if not token:
                    return None
                ts.set_token(token)
                pro = ts.pro_api()
                # Test with a simple query
                df = pro.trade_cal(exchange='', start_date='20240101', end_date='20240110')
                return df is not None and len(df) > 0

            elif source == "efinance":
                import efinance as ef
                # Test with a simple quote query
                df = ef.stock.get_quote_history('600519')
                return df is not None and len(df) > 0

        except Exception as e:
            self.logger.debug(f"Test request failed for {source}: {e}")
            return None

    def get_best_source(self) -> str:
        """
        Get the best available data source.

        Returns first healthy source in priority order (akshare > tushare > efinance).

        Returns:
            Name of best available source

        Raises:
            NoDataSourceAvailableError: If all sources are unhealthy
        """
        for source in self.sources:
            if self.health_status.get(source, False):
                return source

        raise NoDataSourceAvailableError(
            f"All data sources unavailable: {self.health_status}"
        )

    def mark_unhealthy(self, source: str):
        """Mark a specific source as unhealthy."""
        self.health_status[source] = False
        self.logger.warning(f"Marked {source} as unhealthy")

    def mark_healthy(self, source: str):
        """Mark a specific source as healthy."""
        self.health_status[source] = True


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


class DataCache:
    """
    Simple in-memory cache for stock data.

    Supports configurable TTL per data type.
    """

    def __init__(self, default_ttl: int = 30):
        """
        Initialize cache.

        Args:
            default_ttl: Default TTL in seconds (default: 30 for realtime quotes)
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
# Rate Limiter
# =============================================================================

class RateLimiter:
    """
    Simple rate limiter for API calls.

    Enforces minimum delay between requests to avoid rate limiting.
    """

    def __init__(self, min_interval: float = 1.0):
        """
        Initialize rate limiter.

        Args:
            min_interval: Minimum seconds between requests
        """
        self.min_interval = min_interval
        self._last_request_time: Dict[str, float] = {}
        self.logger = logging.getLogger(self.__class__.__name__)

    async def wait(self, source: str = "default"):
        """
        Wait if necessary to respect rate limit.

        Args:
            source: Source identifier for separate rate limiting
        """
        last_time = self._last_request_time.get(source, 0)
        elapsed = time.time() - last_time

        if elapsed < self.min_interval:
            wait_time = self.min_interval - elapsed
            self.logger.debug(f"Rate limiting: waiting {wait_time:.2f}s for {source}")
            await asyncio.sleep(wait_time)

        self._last_request_time[source] = time.time()


# =============================================================================
# A-Stock Data Source
# =============================================================================

class AStockDataSource:
    """
    Unified interface for A-share market data.

    Supports multiple data sources with automatic fallback,
    retry logic, caching, and rate limiting.
    """

    def __init__(
        self,
        provider: str = "auto",
        cache_ttl: int = 30,
        max_retries: int = 3,
        retry_delay: float = 1.0,
        rate_limit_interval: float = 1.0
    ):
        """
        Initialize data source.

        Args:
            provider: Data provider ("auto", "akshare", "tushare", "efinance")
            cache_ttl: Cache TTL in seconds for realtime quotes
            max_retries: Maximum retry attempts
            retry_delay: Initial retry delay (exponential backoff)
            rate_limit_interval: Minimum seconds between API requests
        """
        self.provider = provider
        self.health_checker = DataSourceHealthChecker()

        # Caching
        self._cache = DataCache(default_ttl=cache_ttl)
        self._cache_ttl = cache_ttl

        # Retry configuration
        self._max_retries = max_retries
        self._retry_delay = retry_delay

        # Rate limiting
        self._rate_limiter = RateLimiter(min_interval=rate_limit_interval)

        # Stock name cache for ST detection
        self._stock_name_cache: Dict[str, str] = {}

        self.logger = logging.getLogger(self.__class__.__name__)

    async def _retry_with_backoff(
        self,
        func: Callable,
        *args,
        **kwargs
    ) -> Any:
        """
        Execute function with exponential backoff retry.

        Args:
            func: Function to execute
            *args: Function arguments
            **kwargs: Function keyword arguments

        Returns:
            Function result

        Raises:
            RetryExhaustedError: If all retries fail
        """
        last_error = None

        for attempt in range(self._max_retries):
            try:
                return await func(*args, **kwargs)
            except Exception as e:
                last_error = e
                if attempt < self._max_retries - 1:
                    delay = self._retry_delay * (2 ** attempt)  # Exponential backoff
                    self.logger.warning(
                        f"Retry {attempt + 1}/{self._max_retries} after {delay}s: {e}"
                    )
                    await asyncio.sleep(delay)

        raise RetryExhaustedError(
            f"Max retries ({self._max_retries}) exceeded: {last_error}"
        )

    def _get_provider(self) -> str:
        """Get the active provider (resolves 'auto' to best available)."""
        if self.provider == "auto":
            return self.health_checker.get_best_source()
        return self.provider

    async def _fetch_with_fallback(
        self,
        fetch_func: Callable[[str], Any],
        stock_code: str
    ) -> Any:
        """
        Fetch data with fallback to alternative sources.

        Args:
            fetch_func: Function to fetch data (takes provider name)
            stock_code: Stock code for logging

        Returns:
            Fetched data

        Raises:
            DataSourceError: If all sources fail
        """
        providers_to_try = []

        if self.provider == "auto":
            # Try all healthy sources in order
            for source in self.health_checker.sources:
                if self.health_checker.health_status.get(source, False):
                    providers_to_try.append(source)
        else:
            # Try specified provider first, then fallbacks
            providers_to_try = [self.provider]
            for source in self.health_checker.sources:
                if source != self.provider:
                    providers_to_try.append(source)

        for provider in providers_to_try:
            try:
                await self._rate_limiter.wait(provider)
                return await self._retry_with_backoff(fetch_func, provider)
            except Exception as e:
                self.logger.warning(f"Failed with {provider}: {e}")
                self.health_checker.mark_unhealthy(provider)
                continue

        raise DataSourceError(f"All data sources failed for {stock_code}")

    # =========================================================================
    # Quote Data Methods
    # =========================================================================

    async def get_realtime_quote(self, stock_code: str) -> Optional[Dict[str, Any]]:
        """
        Get realtime quote for a single stock.

        Args:
            stock_code: Stock code (e.g., "600519")

        Returns:
            Dict with quote data or None on failure

        Example:
            >>> await ds.get_realtime_quote("600519")
            {'code': '600519', 'name': '贵州茅台', 'current_price': 1800.0, ...}
        """
        cache_key = f"quote:{stock_code}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        async def fetch(provider: str) -> Dict[str, Any]:
            return await self._fetch_quote_from_provider(provider, stock_code)

        try:
            result = await self._fetch_with_fallback(fetch, stock_code)
            if result:
                # Cache stock name for ST detection
                self._stock_name_cache[stock_code] = result.get("name", "")
                self._cache.set(cache_key, result, ttl=self._cache_ttl)
            return result
        except DataSourceError:
            return None

    async def _fetch_quote_from_provider(
        self,
        provider: str,
        stock_code: str
    ) -> Dict[str, Any]:
        """Fetch quote from specific provider."""
        if provider == "akshare":
            import akshare as ak
            df = ak.stock_zh_a_spot_em()
            row = df[df["代码"] == stock_code]
            if len(row) == 0:
                raise DataSourceError(f"Stock {stock_code} not found")
            row = row.iloc[0]
            return {
                "code": row["代码"],
                "name": row["名称"],
                "current_price": float(row["最新价"]) if row["最新价"] else 0,
                "open_price": float(row["今开"]) if row["今开"] else 0,
                "high_price": float(row["最高"]) if row["最高"] else 0,
                "low_price": float(row["最低"]) if row["最低"] else 0,
                "volume": float(row["成交量"]) if row["成交量"] else 0,
                "turnover": float(row["成交额"]) if row["成交额"] else 0,
                "change_pct": float(row["涨跌幅"]) if row["涨跌幅"] else 0,
                "change_amount": float(row["涨跌额"]) if row["涨跌额"] else 0,
                "prev_close": float(row["昨收"]) if row["昨收"] else 0,
            }

        elif provider == "tushare":
            import tushare as ts
            token = CONFIG.get("tushare_token")
            if not token:
                raise DataSourceError("Tushare token not configured")
            ts.set_token(token)
            pro = ts.pro_api()
            df = pro.daily(ts_code=f"{stock_code}.SH", start_date=datetime.now().strftime("%Y%m%d"))
            if df.empty:
                df = pro.daily(ts_code=f"{stock_code}.SZ", start_date=datetime.now().strftime("%Y%m%d"))
            if df.empty:
                raise DataSourceError(f"Stock {stock_code} not found in Tushare")
            row = df.iloc[0]
            return {
                "code": stock_code,
                "name": "",  # Tushare daily doesn't include name
                "current_price": float(row["close"]) if row["close"] else 0,
                "open_price": float(row["open"]) if row["open"] else 0,
                "high_price": float(row["high"]) if row["high"] else 0,
                "low_price": float(row["low"]) if row["low"] else 0,
                "volume": float(row["vol"]) if row["vol"] else 0,
                "turnover": float(row["amount"]) if row["amount"] else 0,
                "change_pct": float(row["pct_chg"]) if row["pct_chg"] else 0,
                "prev_close": float(row["pre_close"]) if row["pre_close"] else 0,
            }

        elif provider == "efinance":
            import efinance as ef
            df = ef.stock.get_quote_history(stock_code)
            if df.empty:
                raise DataSourceError(f"Stock {stock_code} not found in efinance")
            row = df.iloc[-1]  # Latest row
            return {
                "code": stock_code,
                "name": row.get("股票名称", ""),
                "current_price": float(row["收盘"]) if row["收盘"] else 0,
                "open_price": float(row["开盘"]) if row["开盘"] else 0,
                "high_price": float(row["最高"]) if row["最高"] else 0,
                "low_price": float(row["最低"]) if row["最低"] else 0,
                "volume": float(row["成交量"]) if row["成交量"] else 0,
                "turnover": float(row["成交额"]) if row["成交额"] else 0,
            }

        raise DataSourceError(f"Unknown provider: {provider}")

    async def get_batch_quotes(
        self,
        stock_codes: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get realtime quotes for multiple stocks.

        Args:
            stock_codes: List of stock codes

        Returns:
            Dict mapping stock code to quote data

        Note:
            Applies rate limiting between requests.
        """
        results = {}
        for code in stock_codes:
            try:
                quote = await self.get_realtime_quote(code)
                if quote:
                    results[code] = quote
            except Exception as e:
                self.logger.error(f"Failed to fetch quote for {code}: {e}")

        return results

    # =========================================================================
    # K-Line Data Methods
    # =========================================================================

    async def get_kline_data(
        self,
        stock_code: str,
        interval: str = "daily",
        period: int = 60
    ) -> Optional[pd.DataFrame]:
        """
        Get historical K-line (OHLCV) data.

        Args:
            stock_code: Stock code
            interval: Time interval ("daily", "weekly", "monthly", "5m", "15m", "30m", "60m")
            period: Number of periods to fetch

        Returns:
            DataFrame with K-line data or None on failure
        """
        cache_key = f"kline:{stock_code}:{interval}:{period}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        async def fetch(provider: str) -> pd.DataFrame:
            return await self._fetch_kline_from_provider(provider, stock_code, interval, period)

        try:
            result = await self._fetch_with_fallback(fetch, stock_code)
            if result is not None:
                # Cache for longer (until next trading day = ~24 hours during market hours)
                self._cache.set(cache_key, result, ttl=86400)
            return result
        except DataSourceError:
            return None

    async def _fetch_kline_from_provider(
        self,
        provider: str,
        stock_code: str,
        interval: str,
        period: int
    ) -> pd.DataFrame:
        """Fetch K-line from specific provider."""
        if provider == "akshare":
            import akshare as ak

            if interval in ["daily", "weekly", "monthly"]:
                # Calculate start date
                end_date = datetime.now().strftime("%Y%m%d")
                start_date = (datetime.now() - timedelta(days=period * 2)).strftime("%Y%m%d")

                df = ak.stock_zh_a_hist(
                    symbol=stock_code,
                    period=interval,
                    start_date=start_date,
                    end_date=end_date,
                    adjust="qfq"  # Forward adjusted
                )

                # Standardize column names
                df = df.rename(columns={
                    "日期": "date",
                    "开盘": "open",
                    "收盘": "close",
                    "最高": "high",
                    "最低": "low",
                    "成交量": "volume",
                    "成交额": "turnover",
                    "振幅": "amplitude",
                    "涨跌幅": "change_pct",
                    "涨跌额": "change_amount",
                    "换手率": "turnover_rate"
                })

                return df.tail(period)

            elif interval.endswith("m"):
                # Minute-level data
                minutes = int(interval[:-1])
                df = ak.stock_zh_a_hist_min_em(
                    symbol=stock_code,
                    period=interval,
                    adjust="qfq"
                )

                df = df.rename(columns={
                    "时间": "datetime",
                    "开盘": "open",
                    "收盘": "close",
                    "最高": "high",
                    "最低": "low",
                    "成交量": "volume",
                    "成交额": "turnover"
                })

                return df.tail(period)

        elif provider == "efinance":
            import efinance as ef

            ktype = 101 if interval == "daily" else {
                "5m": 5, "15m": 15, "30m": 30, "60m": 60
            }.get(interval, 101)

            df = ef.stock.get_quote_history(
                stock_code,
                ktype=ktype,
                count=period
            )

            df = df.rename(columns={
                "日期": "date",
                "开盘": "open",
                "收盘": "close",
                "最高": "high",
                "最低": "low",
                "成交量": "volume",
                "成交额": "turnover"
            })

            return df.tail(period)

        raise DataSourceError(f"Provider {provider} doesn't support K-line")

    # =========================================================================
    # Index Data Methods
    # =========================================================================

    async def get_index_data(
        self,
        index_code: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """
        Get index data.

        Args:
            index_code: Index code (e.g., "sh000001") or None for all major indices

        Returns:
            Single index dict if code provided, or dict of all major indices
        """
        cache_key = f"index:{index_code or 'all'}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            import akshare as ak
            df = ak.stock_zh_index_spot_em()

            major_indices = {
                "sh000001": "上证指数",
                "sz399001": "深证成指",
                "sh000300": "沪深300",
                "sz399006": "创业板指",
            }

            if index_code:
                row = df[df["代码"] == index_code]
                if len(row) == 0:
                    return None
                row = row.iloc[0]
                result = {
                    "code": index_code,
                    "name": row["名称"],
                    "current_value": float(row["最新价"]) if row["最新价"] else 0,
                    "change_pct": float(row["涨跌幅"]) if row["涨跌幅"] else 0,
                    "volume": float(row["成交量"]) if row["成交量"] else 0,
                }
            else:
                result = {}
                for code, name in major_indices.items():
                    row = df[df["代码"] == code]
                    if len(row) > 0:
                        row = row.iloc[0]
                        result[code] = {
                            "code": code,
                            "name": name,
                            "current_value": float(row["最新价"]) if row["最新价"] else 0,
                            "change_pct": float(row["涨跌幅"]) if row["涨跌幅"] else 0,
                        }

            self._cache.set(cache_key, result, ttl=60)
            return result

        except Exception as e:
            self.logger.error(f"Failed to fetch index data: {e}")
            return None

    # =========================================================================
    # Sector Data Methods
    # =========================================================================

    async def get_sector_data(
        self,
        sort_by: str = "change"
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Get sector/board ranking data.

        Args:
            sort_by: Sort criterion ("change" for top gainers/losers)

        Returns:
            List of sector data dicts
        """
        cache_key = f"sector:ranking:{sort_by}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            import akshare as ak

            # Get industry board ranking
            df = ak.stock_board_industry_name_em()

            sectors = []
            for _, row in df.iterrows():
                sectors.append({
                    "sector_name": row["板块名称"],
                    "change_pct": float(row["涨跌幅"]) if row.get("涨跌幅") else 0,
                    "leading_stock": row.get("领涨股", ""),
                    "leading_stock_change": float(row.get("领涨股-涨跌幅", 0)) if row.get("领涨股-涨跌幅") else 0,
                })

            # Sort by change percentage
            if sort_by == "change":
                sectors.sort(key=lambda x: x["change_pct"], reverse=True)

            self._cache.set(cache_key, sectors, ttl=60)
            return sectors

        except Exception as e:
            self.logger.error(f"Failed to fetch sector data: {e}")
            return None

    async def get_sector_stocks(
        self,
        sector_name: str
    ) -> Optional[List[Dict[str, Any]]]:
        """
        Get stocks belonging to a sector.

        Args:
            sector_name: Sector name (e.g., "白酒")

        Returns:
            List of stock data in the sector
        """
        cache_key = f"sector:stocks:{sector_name}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            import akshare as ak

            df = ak.stock_board_industry_cons_em(symbol=sector_name)

            stocks = []
            for _, row in df.iterrows():
                stocks.append({
                    "code": row["代码"],
                    "name": row["名称"],
                    "change_pct": float(row["涨跌幅"]) if row.get("涨跌幅") else 0,
                    "current_price": float(row["最新价"]) if row.get("最新价") else 0,
                })

            self._cache.set(cache_key, stocks, ttl=60)
            return stocks

        except Exception as e:
            self.logger.error(f"Failed to fetch sector stocks for {sector_name}: {e}")
            return None

    # =========================================================================
    # Stock Type Detection
    # =========================================================================

    def detect_stock_type(self, stock_code: str) -> StockType:
        """
        Detect stock type from code pattern.

        Args:
            stock_code: Stock code (e.g., "688981")

        Returns:
            StockType enum value

        Note:
            For ST detection, use detect_stock_type_with_name() which checks name.
        """
        # 科创板: 688xxx
        if stock_code.startswith("688"):
            return StockType.STAR

        # 创业板: 300xxx
        if stock_code.startswith("300"):
            return StockType.GEM

        # 北交所: 8xxx or 4xx (but not 600-687 which are Shanghai main board)
        if stock_code.startswith("8") and len(stock_code) == 6:
            return StockType.BSE
        if stock_code.startswith("4") and len(stock_code) == 6:
            return StockType.BSE

        # Default to main board for 600xxx, 000xxx, 002xxx, etc.
        return StockType.MAIN_BOARD

    async def detect_stock_type_with_name(self, stock_code: str) -> StockType:
        """
        Detect stock type including ST status from name.

        Args:
            stock_code: Stock code

        Returns:
            StockType enum value
        """
        # First check code pattern
        base_type = self.detect_stock_type(stock_code)

        # Check for ST status from cached name
        name = self._stock_name_cache.get(stock_code)

        if not name:
            # Fetch name if not cached
            quote = await self.get_realtime_quote(stock_code)
            if quote:
                name = quote.get("name", "")
                self._stock_name_cache[stock_code] = name

        if name and ("ST" in name or "*ST" in name):
            return StockType.ST

        return base_type

    # =========================================================================
    # Financial Metrics
    # =========================================================================

    async def get_financial_metrics(
        self,
        stock_code: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get financial metrics (PE, PB, ROE).

        Args:
            stock_code: Stock code

        Returns:
            Dict with financial metrics or None on failure
        """
        cache_key = f"financial:{stock_code}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            import akshare as ak

            # Get PE/PB data
            df_pe = ak.stock_a_pe_and_pb(symbol=stock_code)

            # Get ROE from financial indicators
            df_indicator = ak.stock_financial_abstract(symbol=stock_code)

            result = {
                "pe": None,
                "pb": None,
                "roe": None,
            }

            if df_pe is not None and len(df_pe) > 0:
                latest = df_pe.iloc[-1]
                result["pe"] = float(latest.get("PE", 0)) if latest.get("PE") else None
                result["pb"] = float(latest.get("PB", 0)) if latest.get("PB") else None

            if df_indicator is not None and len(df_indicator) > 0:
                for _, row in df_indicator.iterrows():
                    if "ROE" in row or "净资产收益率" in row:
                        result["roe"] = float(row.get("ROE") or row.get("净资产收益率", 0))
                        break

            self._cache.set(cache_key, result, ttl=86400)  # Daily update
            return result

        except Exception as e:
            self.logger.error(f"Failed to fetch financial metrics for {stock_code}: {e}")
            return None


# =============================================================================
# Module-level convenience functions
# =============================================================================

_default_data_source: Optional[AStockDataSource] = None


def get_data_source() -> AStockDataSource:
    """Get default data source instance."""
    global _default_data_source
    if _default_data_source is None:
        _default_data_source = AStockDataSource()
    return _default_data_source