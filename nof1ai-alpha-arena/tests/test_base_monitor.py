"""Tests for BaseMonitorEngine abstract class."""

import pytest
import asyncio
from abc import ABC
from datetime import datetime


class TestBaseMonitorEngine:
    """Test BaseMonitorEngine abstract class structure."""

    def test_base_monitor_is_abstract(self):
        """Test that BaseMonitorEngine is an abstract class."""
        from src.core.base_monitor import BaseMonitorEngine
        assert ABC in BaseMonitorEngine.__bases__ or any(
            ABC in base.__bases__ for base in BaseMonitorEngine.__bases__
        )

    def test_has_abstract_main_loop(self):
        """Test that _main_loop is an abstract method."""
        from src.core.base_monitor import BaseMonitorEngine
        import inspect

        # Check that _main_loop is defined
        assert hasattr(BaseMonitorEngine, '_main_loop')

        # Check it's abstract (has __isabstractmethod__ attribute)
        main_loop = BaseMonitorEngine._main_loop
        assert getattr(main_loop, '__isabstractmethod__', False), "_main_loop should be abstract"

    def test_has_abstract_should_run(self):
        """Test that _should_run is an abstract method."""
        from src.core.base_monitor import BaseMonitorEngine

        assert hasattr(BaseMonitorEngine, '_should_run')
        should_run = BaseMonitorEngine._should_run
        assert getattr(should_run, '__isabstractmethod__', False), "_should_run should be abstract"

    def test_cannot_instantiate_directly(self):
        """Test that BaseMonitorEngine cannot be instantiated directly."""
        from src.core.base_monitor import BaseMonitorEngine

        with pytest.raises(TypeError, match="abstract"):
            # Try to instantiate without implementing abstract methods
            engine = BaseMonitorEngine(
                on_state_update=lambda x: None,
                on_error=lambda x: None
            )

    def test_start_method_exists(self):
        """Test that start() method exists."""
        from src.core.base_monitor import BaseMonitorEngine

        assert hasattr(BaseMonitorEngine, 'start')
        assert callable(BaseMonitorEngine.start)

    def test_stop_method_exists(self):
        """Test that stop() method exists."""
        from src.core.base_monitor import BaseMonitorEngine

        assert hasattr(BaseMonitorEngine, 'stop')
        assert callable(BaseMonitorEngine.stop)

    def test_is_running_attribute(self):
        """Test that is_running attribute is initialized."""
        from src.core.base_monitor import BaseMonitorEngine

        # Create a concrete implementation for testing
        class ConcreteMonitor(BaseMonitorEngine):
            async def _main_loop(self):
                pass

            def _should_run(self) -> bool:
                return True

        engine = ConcreteMonitor(on_state_update=lambda x: None, on_error=lambda x: None)
        assert hasattr(engine, 'is_running')
        assert engine.is_running == False

    def test_callbacks_stored(self):
        """Test that callbacks are properly stored."""
        from src.core.base_monitor import BaseMonitorEngine

        class ConcreteMonitor(BaseMonitorEngine):
            async def _main_loop(self):
                pass

            def _should_run(self) -> bool:
                return True

        state_callback = lambda x: print(f"State: {x}")
        error_callback = lambda x: print(f"Error: {x}")

        engine = ConcreteMonitor(on_state_update=state_callback, on_error=error_callback)

        assert engine.on_state_update == state_callback
        assert engine.on_error == error_callback


class TestConcreteMonitorImplementation:
    """Test that concrete implementation works correctly."""

    @pytest.fixture
    def concrete_monitor(self):
        """Create a concrete monitor for testing."""
        from src.core.base_monitor import BaseMonitorEngine, MonitorState

        class TestMonitor(BaseMonitorEngine):
            async def _main_loop(self):
                while self.is_running:
                    self._notify_state_update()
                    await asyncio.sleep(0.1)

            def _should_run(self) -> bool:
                return True

        return TestMonitor(on_state_update=lambda x: None, on_error=lambda x: None)

    @pytest.mark.asyncio
    async def test_start_sets_is_running(self, concrete_monitor):
        """Test that start() sets is_running to True."""
        assert concrete_monitor.is_running == False

        # Start the monitor
        await concrete_monitor.start()
        await asyncio.sleep(0.05)  # Let it start

        assert concrete_monitor.is_running == True

        # Clean up
        await concrete_monitor.stop()

    @pytest.mark.asyncio
    async def test_stop_sets_is_running_false(self, concrete_monitor):
        """Test that stop() sets is_running to False."""
        # Start then stop
        await concrete_monitor.start()
        await asyncio.sleep(0.05)

        await concrete_monitor.stop()

        assert concrete_monitor.is_running == False


class TestMonitorState:
    """Test MonitorState dataclass."""

    def test_monitor_state_exists(self):
        """Test that MonitorState is defined."""
        from src.core.base_monitor import MonitorState

        state = MonitorState()
        assert state is not None

    def test_monitor_state_default_values(self):
        """Test MonitorState default values."""
        from src.core.base_monitor import MonitorState

        state = MonitorState()
        assert state.is_running == False
        assert state.last_update == ""

    def test_monitor_state_is_dataclass(self):
        """Test that MonitorState is a dataclass."""
        from src.core.base_monitor import MonitorState
        from dataclasses import is_dataclass

        assert is_dataclass(MonitorState)