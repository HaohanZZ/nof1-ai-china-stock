"""
BaseMonitorEngine - Abstract base class for monitoring engines.

Provides common functionality for both crypto trading bot and A-stock monitor:
- State management
- Callback mechanisms
- Start/stop controls
- Main loop structure

Refactored from TradingBotEngine to support multiple market types.
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, UTC
from typing import Optional, Callable, Any


@dataclass
class MonitorState:
    """
    Base state class for monitoring engines.

    Extended by specific implementations (BotState for crypto, AStockState for A-stock).
    """
    is_running: bool = False
    last_update: str = ""
    error: Optional[str] = None


class BaseMonitorEngine(ABC):
    """
    Abstract base class for monitoring engines.

    Subclasses must implement:
    - _main_loop(): Main monitoring loop
    - _should_run(): Condition check for whether to run (e.g., trading hours)

    Provides:
    - start()/stop() controls
    - State update callbacks
    - Error handling callbacks
    - State management
    """

    def __init__(
        self,
        on_state_update: Optional[Callable[[MonitorState], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ):
        """
        Initialize monitor engine.

        Args:
            on_state_update: Callback for state updates
            on_error: Callback for errors
        """
        self.on_state_update = on_state_update
        self.on_error = on_error

        # Initialize state
        self.state = MonitorState()
        self.is_running = False

        # Internal task reference
        self._task: Optional[asyncio.Task] = None

        # Logging
        self.logger = logging.getLogger(self.__class__.__name__)

    @abstractmethod
    async def _main_loop(self):
        """
        Main monitoring loop.

        Subclasses implement the actual monitoring logic here.
        This method should run in a loop while self.is_running is True.
        """
        pass

    @abstractmethod
    def _should_run(self) -> bool:
        """
        Check if monitoring should run.

        Subclasses implement condition checks:
        - TradingBotEngine: Always True (24/7 crypto market)
        - AStockMonitorEngine: Check trading day and trading hours

        Returns:
            True if monitoring should run, False otherwise
        """
        pass

    async def start(self):
        """
        Start the monitoring engine.

        Sets is_running to True and creates the main loop task.
        """
        if self.is_running:
            self.logger.warning("Monitor already running")
            return

        self.is_running = True
        self.state.is_running = True
        self._task = asyncio.create_task(self._main_loop())

        self.logger.info(f"Monitor started: {self.__class__.__name__}")
        self._notify_state_update()

    async def stop(self):
        """
        Stop the monitoring engine.

        Sets is_running to False and cancels the main loop task.
        """
        if not self.is_running:
            return

        self.is_running = False
        self.state.is_running = False

        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        self.logger.info(f"Monitor stopped: {self.__class__.__name__}")
        self._notify_state_update()

    def _notify_state_update(self):
        """
        Notify callback of state update.

        Called by subclasses when state changes.
        """
        self.state.last_update = datetime.now(UTC).isoformat()

        if self.on_state_update:
            try:
                self.on_state_update(self.state)
            except Exception as e:
                self.logger.error(f"Error in state update callback: {e}")

    def _notify_error(self, error: str):
        """
        Notify callback of error.

        Args:
            error: Error message
        """
        self.state.error = error

        if self.on_error:
            try:
                self.on_error(error)
            except Exception as e:
                self.logger.error(f"Error in error callback: {e}")

    def get_state(self) -> MonitorState:
        """
        Get current monitor state.

        Returns:
            Current MonitorState instance
        """
        return self.state