"""
可复用测试基类 - 用于A股监控系统测试

这个模块提供了功能测试和集成测试的基类，可以被所有测试用例继承复用。

使用方法:
    from openspec.shared.testing.framework.base_test import BaseFunctionalTest

    class TestDataSourceReal(BaseFunctionalTest):
        def test_get_realtime_quote(self):
            result = self.measure_performance(
                self.api_client.get_realtime_quote, "600519"
            )
            self.assert_valid_quote(result)
"""

import pytest
import asyncio
import json
import os
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Callable
from pathlib import Path
import time


class PerformanceMetrics:
    """性能指标收集器"""

    def __init__(self):
        self.response_times: List[float] = []
        self.start_time: Optional[datetime] = None

    def start(self):
        """开始计时"""
        self.start_time = datetime.now()

    def record_response_time(self, elapsed: float):
        """记录响应时间"""
        self.response_times.append(elapsed)

    def measure(self, func: Callable, *args, **kwargs) -> Any:
        """测量函数执行时间"""
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        self.record_response_time(elapsed)
        return result

    async def measure_async(self, func: Callable, *args, **kwargs) -> Any:
        """测量异步函数执行时间"""
        start = time.time()
        result = await func(*args, **kwargs)
        elapsed = time.time() - start
        self.record_response_time(elapsed)
        return result

    def report(self) -> Dict[str, Any]:
        """生成性能报告"""
        if not self.response_times:
            return {"total_tests": 0}

        return {
            "total_tests": len(self.response_times),
            "avg_response_time": sum(self.response_times) / len(self.response_times),
            "max_response_time": max(self.response_times),
            "min_response_time": min(self.response_times),
            "total_time": sum(self.response_times),
        }


class APIClient:
    """真实API客户端封装 - 用于功能测试"""

    def __init__(self):
        self._data_source = None
        self._config = self._load_config()

    def _load_config(self) -> Dict[str, Any]:
        """加载测试配置"""
        config_path = Path(__file__).parent.parent / "config" / "test_config.yaml"
        # 简化配置加载，实际使用时可以用pyyaml
        return {
            "test_stocks": ["600519", "300750", "688001", "000001"],
            "test_indices": ["sh000001", "sz399001", "sh000300"],
            "response_time_threshold": 3.0,
        }

    @property
    def data_source(self):
        """延迟加载数据源"""
        if self._data_source is None:
            try:
                from src.backend.astock.data_source import AStockDataSource
                self._data_source = AStockDataSource()
            except ImportError:
                raise ImportError("无法导入AStockDataSource，请确保项目路径正确")
        return self._data_source

    def get_realtime_quote(self, code: str) -> Dict[str, Any]:
        """获取实时行情（同步包装）"""
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(self.data_source.get_realtime_quote(code))
        finally:
            loop.close()

    async def get_realtime_quote_async(self, code: str) -> Dict[str, Any]:
        """获取实时行情（异步）"""
        return await self.data_source.get_realtime_quote(code)

    def get_batch_quotes(self, codes: List[str]) -> Dict[str, Dict]:
        """批量获取行情"""
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(self.data_source.get_batch_quotes(codes))
        finally:
            loop.close()

    def get_kline_data(self, code: str, interval: str = "daily", period: int = 60) -> Any:
        """获取K线数据"""
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(
                self.data_source.get_kline_data(code, interval, period)
            )
        finally:
            loop.close()

    def get_index_data(self, code: str = None) -> Any:
        """获取指数数据"""
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(self.data_source.get_index_data(code))
        finally:
            loop.close()


class BaseFunctionalTest:
    """
    功能测试基类 - 用于真实数据测试

    继承此类可以:
    - 自动获得API客户端
    - 使用性能测量工具
    - 使用通用断言方法

    Example:
        class TestDataSourceReal(BaseFunctionalTest):
            def test_get_realtime_quote(self):
                result = self.measure_performance(
                    self.api_client.get_realtime_quote, "600519"
                )
                self.assert_valid_quote(result)
    """

    api_client: APIClient
    metrics: PerformanceMetrics

    @pytest.fixture(autouse=True)
    def setup_client(self):
        """自动设置API客户端和性能指标收集器"""
        self.api_client = APIClient()
        self.metrics = PerformanceMetrics()
        self.metrics.start()
        yield
        # 测试结束后输出性能报告（可选）
        report = self.metrics.report()
        if report["total_tests"] > 0:
            print(f"\n性能报告: {report}")

    # ==================== 断言方法 ====================

    def assert_valid_quote(self, quote: Dict[str, Any]):
        """断言行情数据有效性"""
        assert quote is not None, "行情数据不应为None"
        assert quote.get("current_price", 0) > 0, f"价格应大于0: {quote}"
        assert quote.get("volume", 0) >= 0, f"成交量应>=0: {quote}"
        assert "change_pct" in quote, f"应包含涨跌幅: {quote}"

    def assert_valid_kline(self, kline_data: Any, expected_count: int = None):
        """断言K线数据有效性"""
        assert kline_data is not None, "K线数据不应为None"
        assert len(kline_data) > 0, "K线数据不应为空"
        if expected_count:
            assert len(kline_data) >= expected_count, \
                f"K线数据应至少{expected_count}条，实际{len(kline_data)}条"

    def assert_response_time(self, elapsed: float, threshold: float = 3.0):
        """断言响应时间"""
        assert elapsed <= threshold, \
            f"响应时间{elapsed:.2f}秒超过阈值{threshold}秒"
        self.metrics.record_response_time(elapsed)

    def assert_stock_type(self, code: str, expected_type: str):
        """断言股票类型"""
        from src.backend.astock.data_source import StockType
        stock_type = self.api_client.data_source.detect_stock_type(code)
        type_map = {
            "main": StockType.MAIN_BOARD,
            "gem": StockType.GEM,
            "star": StockType.STAR,
            "bse": StockType.BSE,
        }
        assert stock_type == type_map.get(expected_type.lower()), \
            f"股票{code}类型应为{expected_type}，实际为{stock_type}"

    def assert_risk_level(self, risk_score: float, expected_level: str):
        """断言风险等级"""
        from src.backend.astock.risk_alert import RiskLevel, classify_risk_level
        level = classify_risk_level(risk_score)
        level_map = {
            "low": RiskLevel.LOW,
            "medium": RiskLevel.MEDIUM,
            "high": RiskLevel.HIGH,
            "critical": RiskLevel.CRITICAL,
        }
        assert level == level_map.get(expected_level.lower()), \
            f"风险分数{risk_score}应为{expected_level}级别，实际为{level}"

    # ==================== 性能测量方法 ====================

    def measure_performance(self, func: Callable, *args, **kwargs) -> Any:
        """测量函数执行性能"""
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = time.time() - start
        self.assert_response_time(elapsed)
        return result

    async def measure_performance_async(self, func: Callable, *args, **kwargs) -> Any:
        """测量异步函数执行性能"""
        start = time.time()
        result = await func(*args, **kwargs)
        elapsed = time.time() - start
        self.assert_response_time(elapsed)
        return result

    # ==================== 辅助方法 ====================

    def get_test_stock(self, stock_type: str = "main") -> str:
        """获取测试用股票代码"""
        stocks = {
            "main": "600519",      # 贵州茅台
            "gem": "300750",       # 宁德时代
            "star": "688001",      # 科创板
            "bank": "000001",      # 平安银行
        }
        return stocks.get(stock_type, stocks["main"])

    def get_test_index(self, index_type: str = "sh") -> str:
        """获取测试用指数代码"""
        indices = {
            "sh": "sh000001",      # 上证指数
            "sz": "sz399001",      # 深证成指
            "hs300": "sh000300",   # 沪深300
        }
        return indices.get(index_type, indices["sh"])


class BaseIntegrationTest:
    """
    集成测试基类 - 用于Mock数据测试

    继承此类可以:
    - 自动获得Mock数据
    - 使用fixtures数据

    Example:
        class TestModuleIntegration(BaseIntegrationTest):
            def test_data_flow(self, mock_quote_data):
                # 使用mock数据测试
                pass
    """

    @pytest.fixture
    def mock_quote_data(self) -> Dict[str, Any]:
        """提供Mock行情数据"""
        return self._load_fixture("sample_quotes.json")

    @pytest.fixture
    def mock_kline_data(self) -> List[Dict]:
        """提供Mock K线数据"""
        return self._load_fixture("sample_klines.json")

    @pytest.fixture
    def mock_news_data(self) -> List[Dict]:
        """提供Mock新闻数据"""
        return self._load_fixture("sample_news.json")

    @pytest.fixture
    def mock_alert_data(self) -> Dict[str, Any]:
        """提供Mock预警数据"""
        return self._load_fixture("sample_alerts.json")

    def _load_fixture(self, filename: str) -> Any:
        """加载fixture数据"""
        fixture_path = Path(__file__).parent.parent / "fixtures" / filename
        if fixture_path.exists():
            with open(fixture_path, "r", encoding="utf-8") as f:
                return json.load(f)
        # 返回默认数据
        return {}

    def create_mock_data_source(self, mock_data: Dict):
        """创建Mock数据源"""
        from unittest.mock import MagicMock

        mock_ds = MagicMock()
        mock_ds.get_realtime_quote = MagicMock(return_value=mock_data)
        return mock_ds


class BaseE2ETest:
    """
    端到端测试基类 - 用于全链路测试

    Example:
        class TestTradingDayE2E(BaseE2ETest):
            def test_full_day_workflow(self):
                # 模拟完整交易日
                pass
    """

    @pytest.fixture
    def trading_day_context(self):
        """提供交易日上下文"""
        return {
            "pre_market": datetime.strptime("09:15", "%H:%M").time(),
            "market_open": datetime.strptime("09:30", "%H:%M").time(),
            "morning_close": datetime.strptime("11:30", "%H:%M").time(),
            "afternoon_open": datetime.strptime("13:00", "%H:%M").time(),
            "market_close": datetime.strptime("15:00", "%H:%M").time(),
            "after_hours_end": datetime.strptime("15:30", "%H:%M").time(),
        }

    def simulate_time(self, time_str: str):
        """模拟时间点"""
        return datetime.strptime(time_str, "%H:%M").time()


# 导出所有基类
__all__ = [
    "BaseFunctionalTest",
    "BaseIntegrationTest",
    "BaseE2ETest",
    "APIClient",
    "PerformanceMetrics",
]