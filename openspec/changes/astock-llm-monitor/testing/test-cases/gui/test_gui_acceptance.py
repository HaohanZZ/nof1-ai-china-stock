"""
A股GUI前端验收测试

测试目标：验证A股GUI模块独立于加密货币模块可正常导入和运行
执行命令：pytest openspec/changes/astock-llm-monitor/testing/test-cases/gui/test_gui_acceptance.py -v

Author: Test Engineer
Date: 2026-04-06
"""

import pytest
import sys
import os
import inspect

# Add project root to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../../../../../../nof1ai-alpha-arena')))


class TestAStockGUIAcceptance:
    """A股GUI前端验收测试"""

    # =========================================================================
    # 模块导入测试
    # =========================================================================

    def test_app_entry_import(self):
        """GUI-ACC-01: A股应用入口导入"""
        from main_astock import create_app, astock_service, astock_service_ref
        assert create_app is not None
        assert astock_service is not None

    def test_dashboard_page_import(self):
        """GUI-ACC-02: Dashboard页面导入"""
        from src.gui.pages.astock_dashboard import create_astock_dashboard
        assert callable(create_astock_dashboard)

    def test_watchlist_page_import(self):
        """GUI-ACC-03: Watchlist页面导入"""
        from src.gui.pages.watchlist import create_watchlist
        assert callable(create_watchlist)

    def test_alerts_page_import(self):
        """GUI-ACC-04: Alerts页面导入"""
        from src.gui.pages.alerts import create_alerts
        assert callable(create_alerts)

    def test_settings_page_import(self):
        """GUI-ACC-05: Settings页面导入"""
        from src.gui.pages.astock_settings import create_astock_settings
        assert callable(create_astock_settings)

    def test_astock_service_import(self):
        """GUI-ACC-06: A股服务层导入"""
        from src.gui.services.astock_service import AStockBotService
        service = AStockBotService()
        assert hasattr(service, 'start')
        assert hasattr(service, 'stop')
        assert hasattr(service, 'get_state')
        assert hasattr(service, 'is_running')

    def test_state_manager_import(self):
        """GUI-ACC-07: 状态管理器导入"""
        from src.gui.services.astock_state_manager import AStockStateManager, AStockBotState
        manager = AStockStateManager()
        state = manager.get_state()
        assert hasattr(state, 'is_running')
        assert hasattr(state, 'watchlist')
        assert hasattr(state, 'quotes')
        assert hasattr(state, 'alerts')
        assert hasattr(state, 'is_trading_day')
        assert hasattr(state, 'is_trading_hours')

    # =========================================================================
    # CSS样式验证
    # =========================================================================

    def test_css_up_down_colors(self):
        """GUI-ACC-08: CSS涨跌颜色验证"""
        from src.gui.app_astock import create_app
        source = inspect.getsource(create_app)
        # A股惯例：涨=绿色，跌=红色
        assert '.astock-up' in source, "Missing .astock-up CSS class"
        assert '.astock-down' in source, "Missing .astock-down CSS class"
        assert '#10b981' in source, "Missing green color for price increase"
        assert '#ef4444' in source, "Missing red color for price decrease"

    def test_stock_type_css(self):
        """GUI-ACC-09: 股票类型标签CSS验证"""
        from src.gui.app_astock import create_app
        source = inspect.getsource(create_app)
        assert '.stock-type-main' in source, "Missing .stock-type-main CSS"
        assert '.stock-type-gem' in source, "Missing .stock-type-gem CSS"
        assert '.stock-type-star' in source, "Missing .stock-type-star CSS"
        assert '.stock-type-bse' in source, "Missing .stock-type-bse CSS"
        assert '.stock-type-st' in source, "Missing .stock-type-st CSS"

    def test_trading_status_css(self):
        """GUI-ACC-10: 交易状态CSS验证"""
        from src.gui.app_astock import create_app
        source = inspect.getsource(create_app)
        assert '.trading-active' in source, "Missing .trading-active CSS"
        assert '.trading-pending' in source, "Missing .trading-pending CSS"
        assert '.trading-closed' in source, "Missing .trading-closed CSS"

    def test_risk_level_css(self):
        """GUI-ACC-11: 风险等级CSS验证"""
        from src.gui.app_astock import create_app
        source = inspect.getsource(create_app)
        assert '.risk-low' in source, "Missing .risk-low CSS"
        assert '.risk-medium' in source, "Missing .risk-medium CSS"
        assert '.risk-high' in source, "Missing .risk-high CSS"
        assert '.risk-critical' in source, "Missing .risk-critical CSS"

    # =========================================================================
    # 组件验证
    # =========================================================================

    def test_sidebar_navigation(self):
        """GUI-ACC-12: 侧边栏导航组件"""
        from src.gui.app_astock import create_app
        source = inspect.getsource(create_app)
        # 验证四个导航入口
        assert 'Dashboard' in source, "Missing Dashboard navigation"
        assert 'Watchlist' in source, "Missing Watchlist navigation"
        assert 'Alerts' in source, "Missing Alerts navigation"
        assert 'Settings' in source, "Missing Settings navigation"

    def test_header_component(self):
        """GUI-ACC-15: Header组件"""
        from src.gui.app_astock import create_astock_header
        assert callable(create_astock_header)

    def test_navigation_function(self):
        """GUI-ACC-16: 页面导航函数"""
        from src.gui.app_astock import navigate
        assert callable(navigate)

    # =========================================================================
    # 状态管理器功能测试
    # =========================================================================

    def test_state_manager_initial_state(self):
        """测试状态管理器初始状态"""
        from src.gui.services.astock_state_manager import AStockStateManager, AStockBotState
        manager = AStockStateManager()
        state = manager.get_state()

        assert state.is_running == False
        assert state.error is None
        assert state.watchlist == []
        assert state.quotes == {}
        assert state.alerts == []
        assert state.is_trading_day == False
        assert state.is_trading_hours == False

    def test_state_manager_update(self):
        """测试状态管理器更新"""
        from src.gui.services.astock_state_manager import AStockStateManager, AStockBotState
        manager = AStockStateManager()

        new_state = AStockBotState(
            is_running=True,
            watchlist=['600519', '000001'],
            is_trading_day=True
        )
        manager.update(new_state)

        state = manager.get_state()
        assert state.is_running == True
        assert state.watchlist == ['600519', '000001']
        assert state.is_trading_day == True

    def test_state_manager_set_watchlist(self):
        """测试状态管理器设置监控列表"""
        from src.gui.services.astock_state_manager import AStockStateManager
        manager = AStockStateManager()

        manager.set_watchlist(['600519', '000001', '300750'])

        state = manager.get_state()
        assert state.watchlist == ['600519', '000001', '300750']

    def test_state_manager_add_alert(self):
        """测试状态管理器添加预警"""
        from src.gui.services.astock_state_manager import AStockStateManager
        manager = AStockStateManager()

        alert = {
            'stock_code': '600519',
            'alert_type': 'limit_down',
            'risk_level': 'high'
        }
        manager.add_alert(alert)

        state = manager.get_state()
        assert len(state.alerts) == 1
        assert state.alerts[0]['stock_code'] == '600519'


class TestAStockServiceBasic:
    """A股服务基础功能测试"""

    def test_service_initialization(self):
        """测试服务初始化"""
        from src.gui.services.astock_service import AStockBotService
        service = AStockBotService()

        assert service.monitor_engine is None
        assert service.state_manager is None
        assert service.is_running() == False

    def test_service_config(self):
        """测试服务配置"""
        from src.gui.services.astock_service import AStockBotService
        service = AStockBotService()

        config = service.get_config()
        assert 'watchlist' in config
        assert 'interval' in config
        assert 'wecom_webhook' in config

    def test_service_update_config(self):
        """测试服务更新配置"""
        from src.gui.services.astock_service import AStockBotService
        service = AStockBotService()

        service.update_config({
            'interval': 600,
            'wecom_webhook': 'https://test.com/webhook'
        })

        config = service.get_config()
        assert config['interval'] == 600
        assert config['wecom_webhook'] == 'https://test.com/webhook'

    def test_service_watchlist_management(self):
        """测试服务监控列表管理"""
        from src.gui.services.astock_service import AStockBotService
        service = AStockBotService()

        service.add_to_watchlist('600519')
        service.add_to_watchlist('000001')

        watchlist = service.get_watchlist()
        assert '600519' in watchlist
        assert '000001' in watchlist

        service.remove_from_watchlist('600519')
        watchlist = service.get_watchlist()
        assert '600519' not in watchlist
        assert '000001' in watchlist


if __name__ == '__main__':
    pytest.main([__file__, '-v'])