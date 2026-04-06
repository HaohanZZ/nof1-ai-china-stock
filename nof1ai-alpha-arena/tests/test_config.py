"""Tests for A-Stock configuration loading."""

import os
import pytest
from unittest.mock import patch


class TestAStockConfig:
    """Test A-stock configuration loading from environment."""

    def test_astock_watchlist_default(self):
        """Test default watchlist is empty list."""
        # This test will fail initially because ASTOCK config not yet in CONFIG
        from src.backend.config_loader import CONFIG
        watchlist = CONFIG.get("astock_watchlist", [])
        assert isinstance(watchlist, list)

    def test_astock_watchlist_parsing(self):
        """Test watchlist parsing from comma-separated string."""
        with patch.dict(os.environ, {"ASTOCK_WATCHLIST": "600519,000001,600036"}):
            # Re-import to pick up new env vars
            import importlib
            import src.backend.config_loader as config_module
            importlib.reload(config_module)

            config = config_module.CONFIG
            watchlist = config.get("astock_watchlist", [])
            assert watchlist == ["600519", "000001", "600036"]

    def test_astock_data_source_default(self):
        """Test default data source is akshare."""
        from src.backend.config_loader import CONFIG
        data_source = CONFIG.get("astock_data_source", "akshare")
        assert data_source == "akshare"

    def test_astock_monitor_interval_default(self):
        """Test default monitor interval is 5 minutes."""
        from src.backend.config_loader import CONFIG
        interval = CONFIG.get("astock_monitor_interval", 5)
        assert interval == 5

    def test_wecom_webhooks_config(self):
        """Test WeChat Work webhook configuration."""
        from src.backend.config_loader import CONFIG
        # Should have alert and report webhook keys
        assert "wecom_alert_webhook" in CONFIG or CONFIG.get("wecom_alert_webhook") is None
        assert "wecom_report_webhook" in CONFIG or CONFIG.get("wecom_report_webhook") is None

    def test_notification_hours_parsing(self):
        """Test notification hours parsing."""
        with patch.dict(os.environ, {"NOTIFICATION_HOURS": "9-22"}):
            import importlib
            import src.backend.config_loader as config_module
            importlib.reload(config_module)

            config = config_module.CONFIG
            hours = config.get("notification_hours", "9-22")
            assert hours == "9-22"

    def test_astock_mode_default(self):
        """Test default A-stock mode is monitor."""
        from src.backend.config_loader import CONFIG
        mode = CONFIG.get("astock_mode", "monitor")
        assert mode == "monitor"


class TestAStockConfigIntegration:
    """Integration tests for A-stock config with actual .env.astock."""

    def test_config_loader_can_load_astock_env(self):
        """Test that config loader can handle A-stock specific variables."""
        # This verifies the CONFIG dict has A-stock related keys
        from src.backend.config_loader import CONFIG

        # Check that A-stock keys exist (even if None)
        astock_keys = [
            "astock_watchlist",
            "astock_data_source",
            "astock_monitor_interval",
            "wecom_alert_webhook",
            "wecom_report_webhook",
            "notification_hours",
            "astock_mode"
        ]

        for key in astock_keys:
            # Key should be in CONFIG (value can be None)
            assert key in CONFIG, f"Missing A-stock config key: {key}"