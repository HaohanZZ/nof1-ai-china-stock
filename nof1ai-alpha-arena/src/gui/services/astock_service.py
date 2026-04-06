"""
A-Stock Bot Service - Manages A-Stock monitor lifecycle and provides data access for GUI
"""

import asyncio
import json
import logging
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

from src.backend.astock.monitor_engine import AStockMonitorEngine, AStockState
from src.backend.astock.data_source import get_data_source
from src.backend.astock.calendar import TradingCalendar, get_calendar
from src.backend.astock.risk_alert import get_risk_manager
from src.backend.config_loader import CONFIG
from src.gui.services.astock_state_manager import AStockStateManager, AStockBotState


class AStockBotService:
    """Service layer for A-Stock monitor management and data access"""

    def __init__(self):
        self.monitor_engine: Optional[AStockMonitorEngine] = None
        self.state_manager: Optional[AStockStateManager] = None  # Set externally
        self.recent_events: List[Dict] = []
        self.logger = logging.getLogger(__name__)

        # Configuration
        self.config = {
            'watchlist': CONFIG.get('astock_watchlist', '600519 000001').split() if CONFIG.get('astock_watchlist') else ['600519', '000001'],
            'interval': CONFIG.get('astock_interval', 300),  # 5 minutes
            'wecom_webhook': CONFIG.get('wecom_webhook', ''),
            'wecom_webhook_backup': CONFIG.get('wecom_webhook_backup', ''),
        }

        # Trading calendar
        self._calendar = TradingCalendar()

    async def start(self, watchlist: Optional[List[str]] = None, interval: Optional[int] = None):
        """
        Start the A-Stock monitor engine.

        Args:
            watchlist: List of stock codes to monitor
            interval: Monitoring interval in seconds
        """
        if self.monitor_engine and self.monitor_engine.is_running:
            self.logger.warning("Monitor already running")
            return

        # Use provided values or fall back to config
        watchlist = watchlist or self.config['watchlist']
        interval = interval or self.config['interval']

        if not watchlist:
            raise ValueError("Watchlist must be configured.")

        try:
            # Create monitor engine with callbacks
            self.monitor_engine = AStockMonitorEngine(
                watchlist=watchlist,
                interval_seconds=interval,
                on_state_update=self._on_state_update,
                on_error=self._on_error,
                on_alert=self._on_alert
            )

            # Start the monitor
            await self.monitor_engine.start()

            self.logger.info(f"A-Stock monitor started - Watchlist: {watchlist}, Interval: {interval}s")
            self._add_event("Monitor started successfully")

        except Exception as e:
            self.logger.error(f"Failed to start monitor: {e}", exc_info=True)
            raise

    async def stop(self):
        """Stop the A-Stock monitor engine"""
        if not self.monitor_engine:
            return

        try:
            await self.monitor_engine.stop()
            self.logger.info("Monitor stopped successfully")
            self._add_event("Monitor stopped")
        except Exception as e:
            self.logger.error(f"Error stopping monitor: {e}", exc_info=True)
            raise

    def is_running(self) -> bool:
        """Check if monitor is currently running"""
        return self.monitor_engine is not None and self.monitor_engine.is_running

    def get_state(self) -> AStockState:
        """Get current monitor state"""
        if self.monitor_engine:
            return self.monitor_engine.get_state()
        return AStockState()

    def get_recent_events(self, limit: int = 20) -> List[Dict]:
        """Get recent activity events for activity feed"""
        return self.recent_events[-limit:]

    def get_watchlist(self) -> List[str]:
        """Get current watchlist"""
        if self.monitor_engine:
            return self.monitor_engine.state.watchlist
        return self.config['watchlist']

    def set_watchlist(self, watchlist: List[str]):
        """Update watchlist"""
        if self.monitor_engine:
            self.monitor_engine.set_watchlist(watchlist)
        self.config['watchlist'] = watchlist
        self._add_event(f"Watchlist updated: {watchlist}")
        self.logger.info(f"Watchlist updated: {watchlist}")

    def add_to_watchlist(self, stock_code: str):
        """Add a stock to watchlist"""
        if self.monitor_engine:
            self.monitor_engine.add_to_watchlist(stock_code)
        elif stock_code not in self.config['watchlist']:
            self.config['watchlist'].append(stock_code)
        self._add_event(f"Added {stock_code} to watchlist")

    def remove_from_watchlist(self, stock_code: str):
        """Remove a stock from watchlist"""
        if self.monitor_engine:
            self.monitor_engine.remove_from_watchlist(stock_code)
        elif stock_code in self.config['watchlist']:
            self.config['watchlist'].remove(stock_code)
        self._add_event(f"Removed {stock_code} from watchlist")

    async def trigger_manual_refresh(self) -> Dict:
        """Trigger an immediate manual refresh"""
        if self.monitor_engine:
            result = await self.monitor_engine.trigger_manual_refresh()
            self._add_event("Manual refresh triggered")
            return result
        return {"status": "error", "message": "Monitor not running"}

    async def test_wecom_webhook(self, webhook_url: str) -> bool:
        """Test WeChat Work webhook connection"""
        try:
            from src.backend.push.wecom import WeComPusher
            pusher = WeComPusher(webhook_url)
            result = await pusher.test_connection()
            if result:
                self._add_event("WeChat Work webhook test successful")
            else:
                self._add_event("WeChat Work webhook test failed")
            return result
        except Exception as e:
            self.logger.error(f"Webhook test failed: {e}")
            self._add_event(f"Webhook test error: {e}")
            return False

    async def generate_report(self, report_type: str = "daily") -> Optional[Dict]:
        """Generate a monitoring report"""
        try:
            from src.backend.reports.generator import ReportGenerator
            generator = ReportGenerator()

            # Get monitor state data
            state = self.get_state()
            report_data = {
                'watchlist': state.watchlist,
                'quotes': state.quotes,
                'indicators': state.indicators,
                'alerts': state.alerts,
                'analysis': state.last_analysis,
            }

            if report_type == "daily":
                report = generator.generate_daily_report(report_data)
            elif report_type == "weekly":
                report = generator.generate_weekly_report(report_data)
            else:
                report = generator.generate_stock_report(report_data)

            self._add_event(f"Generated {report_type} report")
            return report

        except Exception as e:
            self.logger.error(f"Report generation failed: {e}")
            self._add_event(f"Report generation error: {e}")
            return None

    async def send_report(self, report: Dict, webhook_url: Optional[str] = None) -> bool:
        """Send report via WeChat Work webhook"""
        try:
            webhook = webhook_url or self.config['wecom_webhook']
            if not webhook:
                self.logger.warning("No webhook configured")
                return False

            from src.backend.push.wecom import WeComPusher
            pusher = WeComPusher(webhook)
            result = await pusher.send_report(report)
            if result:
                self._add_event("Report sent successfully")
            return result
        except Exception as e:
            self.logger.error(f"Failed to send report: {e}")
            self._add_event(f"Report send error: {e}")
            return False

    def update_config(self, config: Dict):
        """Update service configuration"""
        if 'watchlist' in config:
            self.config['watchlist'] = config['watchlist']
        if 'interval' in config:
            self.config['interval'] = config['interval']
        if 'wecom_webhook' in config:
            self.config['wecom_webhook'] = config['wecom_webhook']
        if 'wecom_webhook_backup' in config:
            self.config['wecom_webhook_backup'] = config['wecom_webhook_backup']
        self.logger.info(f"Configuration updated: {self.config}")

    def get_config(self) -> Dict:
        """Get current configuration"""
        return self.config.copy()

    # Trading calendar helpers
    def is_trading_day(self, date_obj: Optional[datetime] = None) -> bool:
        """Check if given date is a trading day"""
        if date_obj is None:
            date_obj = datetime.now()
        return self._calendar.is_trading_day(date_obj.date())

    def is_trading_hours(self, time_obj: Optional[datetime] = None) -> bool:
        """Check if current time is within trading hours"""
        if time_obj is None:
            time_obj = datetime.now()
        return self._calendar.is_trading_hours(time_obj)

    def get_trading_phase(self, time_obj: Optional[datetime] = None) -> str:
        """Get current trading phase"""
        if time_obj is None:
            time_obj = datetime.now()
        return self._calendar.get_trading_phase(time_obj)

    # Callback handlers
    def _on_state_update(self, state: AStockState):
        """Callback when monitor state updates"""
        if self.state_manager:
            # Convert AStockState to AStockBotState for UI
            bot_state = AStockBotState(
                is_running=self.is_running(),
                error=state.error,
                last_update=state.last_update,
                watchlist=state.watchlist,
                quotes=state.quotes,
                indicators=state.indicators,
                alerts=state.alerts,
                last_analysis=state.last_analysis,
                cycle_count=state.cycle_count,
                last_cycle_time=state.last_cycle_time,
                last_cycle_duration=state.last_cycle_duration,
                failed_components=state.failed_components,
                is_trading_day=self.is_trading_day(),
                is_trading_hours=self.is_trading_hours(),
                trading_phase=self.get_trading_phase(),
            )
            self.state_manager.update(bot_state)

    def _on_error(self, error: str):
        """Callback when error occurs"""
        self._add_event(f"ERROR: {error}", level="error")
        if self.state_manager:
            self.state_manager._state.error = error

    def _on_alert(self, alert):
        """Callback when alert is triggered"""
        from src.backend.astock.risk_alert import RiskAlert
        if isinstance(alert, RiskAlert):
            alert_dict = alert.to_dict()
        else:
            alert_dict = alert
        self._add_event(f"ALERT: {alert_dict.get('stock_code', 'N/A')} - {alert_dict.get('alert_type', 'N/A')}")

    def _add_event(self, message: str, level: str = "info"):
        """Add event to recent events feed"""
        self.recent_events.append({
            'time': datetime.utcnow().strftime("%H:%M:%S"),
            'message': message,
            'level': level
        })
        # Keep only last 200 events
        if len(self.recent_events) > 200:
            self.recent_events = self.recent_events[-200:]

    # Configuration persistence
    def _save_config_file(self):
        """Save configuration to data/astock_config.json"""
        try:
            config_path = Path('data/astock_config.json')
            config_path.parent.mkdir(parents=True, exist_ok=True)

            config_data = {
                'watchlist': self.config['watchlist'],
                'interval': self.config['interval'],
                'wecom_webhook': self.config['wecom_webhook'],
                'wecom_webhook_backup': self.config['wecom_webhook_backup'],
            }

            with open(config_path, 'w') as f:
                json.dump(config_data, f, indent=2)

            self.logger.debug(f"Configuration saved to {config_path}")
        except Exception as e:
            self.logger.error(f"Failed to save configuration file: {e}")

    def _load_config_file(self):
        """Load configuration from data/astock_config.json"""
        try:
            config_path = Path('data/astock_config.json')
            if config_path.exists():
                with open(config_path, 'r') as f:
                    data = json.load(f)

                if 'watchlist' in data:
                    self.config['watchlist'] = data['watchlist']
                if 'interval' in data:
                    self.config['interval'] = data['interval']
                if 'wecom_webhook' in data:
                    self.config['wecom_webhook'] = data['wecom_webhook']
                if 'wecom_webhook_backup' in data:
                    self.config['wecom_webhook_backup'] = data['wecom_webhook_backup']

                self.logger.debug(f"Configuration loaded from {config_path}")
        except Exception as e:
            self.logger.error(f"Failed to load configuration file: {e}")