"""
A-Stock State Manager - Global reactive state management for A-Stock UI
"""

from typing import Optional, Dict, List
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class AStockBotState:
    """State container for A-Stock monitoring"""

    # Core state
    is_running: bool = False
    error: Optional[str] = None
    last_update: Optional[str] = None

    # Watchlist
    watchlist: List[str] = field(default_factory=list)

    # Market data
    quotes: Dict[str, Dict] = field(default_factory=dict)
    indicators: Dict[str, Dict] = field(default_factory=dict)

    # Alerts
    alerts: List[Dict] = field(default_factory=list)

    # Analysis
    last_analysis: Optional[Dict] = None
    analysis_result: Optional[Dict] = None

    # Cycle info
    cycle_count: int = 0
    last_cycle_time: Optional[str] = None
    last_cycle_duration: Optional[float] = None

    # Failed components
    failed_components: List[str] = field(default_factory=list)

    # Market status
    is_trading_day: bool = False
    is_trading_hours: bool = False
    trading_phase: str = "closed"  # closed, call_auction, morning, afternoon, after_hours

    # Reports
    pending_report: Optional[Dict] = None


class AStockStateManager:
    """Manages global application state for A-Stock UI components"""

    def __init__(self):
        self._state: AStockBotState = AStockBotState()
        self._observers = []

    def update(self, new_state: AStockBotState):
        """
        Update state with new data from monitor engine.
        Called by astock_service when monitor state changes.
        """
        self._state = new_state
        # Notify observers (future enhancement)
        for observer in self._observers:
            try:
                observer(new_state)
            except Exception:
                pass

    def get_state(self) -> AStockBotState:
        """Get current application state"""
        return self._state

    def subscribe(self, callback):
        """Subscribe to state changes (future enhancement)"""
        if callback not in self._observers:
            self._observers.append(callback)

    def unsubscribe(self, callback):
        """Unsubscribe from state changes"""
        if callback in self._observers:
            self._observers.remove(callback)

    def set_watchlist(self, watchlist: List[str]):
        """Update watchlist in state"""
        self._state.watchlist = watchlist

    def add_alert(self, alert: Dict):
        """Add a new alert to state"""
        self._state.alerts.append(alert)
        # Keep only recent alerts (max 100)
        if len(self._state.alerts) > 100:
            self._state.alerts = self._state.alerts[-100:]