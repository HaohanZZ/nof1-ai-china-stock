"""
Tests for A-stock market rules module.

Tests for:
- StockType enum
- get_limit_threshold() dynamic threshold calculation
- detect_stock_type() stock type detection by code
"""

import pytest
from datetime import date, datetime, time
from unittest.mock import patch, MagicMock

# These imports will fail initially - that's expected in TDD RED phase
from src.backend.astock.market_rules import (
    StockType,
    get_limit_threshold,
    detect_stock_type,
    is_limit_up,
    is_limit_down,
    get_alert_threshold,
)


class TestStockTypeEnum:
    """Test StockType enum definition."""

    def test_stock_type_values(self):
        """Test that StockType enum has all required values."""
        assert StockType.MAIN_BOARD.value == "main"
        assert StockType.GEM.value == "gem"
        assert StockType.STAR.value == "star"
        assert StockType.BSE.value == "bse"
        assert StockType.ST.value == "st"
        assert StockType.NEW_STOCK.value == "new"


class TestGetLimitThreshold:
    """Test get_limit_threshold() for different stock types."""

    def test_main_board_threshold(self):
        """Main board limit is +/-10%."""
        result = get_limit_threshold(StockType.MAIN_BOARD)
        assert result["up"] == 0.10
        assert result["down"] == -0.10
        assert result["alert"] == 0.09

    def test_gem_threshold(self):
        """GEM (创业板) limit is +/-20%."""
        result = get_limit_threshold(StockType.GEM)
        assert result["up"] == 0.20
        assert result["down"] == -0.20
        assert result["alert"] == 0.18

    def test_star_threshold(self):
        """STAR market (科创板) limit is +/-20%."""
        result = get_limit_threshold(StockType.STAR)
        assert result["up"] == 0.20
        assert result["down"] == -0.20
        assert result["alert"] == 0.18

    def test_bse_threshold(self):
        """BSE (北交所) limit is +/-30%."""
        result = get_limit_threshold(StockType.BSE)
        assert result["up"] == 0.30
        assert result["down"] == -0.30
        assert result["alert"] == 0.27

    def test_st_threshold(self):
        """ST stock limit is +/-5%."""
        result = get_limit_threshold(StockType.ST)
        assert result["up"] == 0.05
        assert result["down"] == -0.05
        assert result["alert"] == 0.045

    def test_new_stock_threshold(self):
        """New stock (first 5 days) has no limit but alert threshold."""
        result = get_limit_threshold(StockType.NEW_STOCK)
        assert result["up"] is None
        assert result["down"] is None
        assert result["alert"] == 0.15

    def test_unknown_type_defaults_to_main(self):
        """Unknown stock type should return main board thresholds."""
        # Create a mock enum value that doesn't match known types
        with patch('src.backend.astock.market_rules.StockType') as mock_type:
            mock_type.MAIN_BOARD = StockType.MAIN_BOARD
            # Pass a value that's not in the enum
            result = get_limit_threshold("unknown_type")
            # Should default to main board thresholds
            assert result["up"] == 0.10


class TestDetectStockType:
    """Test detect_stock_type() for various stock code patterns."""

    def test_star_market_code(self):
        """688xxx codes are STAR market (科创板)."""
        assert detect_stock_type("688001") == StockType.STAR
        assert detect_stock_type("688123") == StockType.STAR
        assert detect_stock_type("688999") == StockType.STAR

    def test_gem_code(self):
        """300xxx codes are GEM (创业板)."""
        assert detect_stock_type("300001") == StockType.GEM
        assert detect_stock_type("300750") == StockType.GEM
        assert detect_stock_type("300999") == StockType.GEM

    def test_bse_code_8_prefix(self):
        """8xxxxx codes are BSE (北交所)."""
        assert detect_stock_type("830001") == StockType.BSE
        assert detect_stock_type("870123") == StockType.BSE
        assert detect_stock_type("899999") == StockType.BSE

    def test_bse_code_4_prefix(self):
        """4xxxxx codes are BSE (北交所)."""
        assert detect_stock_type("430001") == StockType.BSE
        assert detect_stock_type("450123") == StockType.BSE
        assert detect_stock_type("499999") == StockType.BSE

    def test_main_board_shanghai(self):
        """60xxxx codes are main board."""
        assert detect_stock_type("600000") == StockType.MAIN_BOARD
        assert detect_stock_type("601318") == StockType.MAIN_BOARD
        assert detect_stock_type("603999") == StockType.MAIN_BOARD

    def test_main_board_shenzhen(self):
        """000xxx, 001xxx, 002xxx, 003xxx codes are main board."""
        assert detect_stock_type("000001") == StockType.MAIN_BOARD
        assert detect_stock_type("001001") == StockType.MAIN_BOARD
        assert detect_stock_type("002001") == StockType.MAIN_BOARD
        assert detect_stock_type("003001") == StockType.MAIN_BOARD

    def test_st_stock_by_name(self):
        """ST stocks should be detected by name lookup."""
        # This test requires mocking get_stock_name
        with patch('src.backend.astock.market_rules.get_stock_name') as mock_name:
            mock_name.return_value = "ST某某"
            assert detect_stock_type("000001", name="ST某某") == StockType.ST
            mock_name.return_value = "*ST某某"
            assert detect_stock_type("600000", name="*ST某某") == StockType.ST

    def test_st_stock_priority_over_type(self):
        """ST stock detection should take priority over code-based detection."""
        with patch('src.backend.astock.market_rules.get_stock_name') as mock_name:
            mock_name.return_value = "ST某某"
            # Even if code is GEM pattern, ST should take priority
            assert detect_stock_type("300001", name="ST某某") == StockType.ST


class TestIsLimitUp:
    """Test is_limit_up() function."""

    def test_main_board_limit_up(self):
        """Main board limit up at 10%."""
        assert is_limit_up(0.099, StockType.MAIN_BOARD) == False
        assert is_limit_up(0.10, StockType.MAIN_BOARD) == True
        assert is_limit_up(0.105, StockType.MAIN_BOARD) == True

    def test_gem_limit_up(self):
        """GEM limit up at 20%."""
        assert is_limit_up(0.19, StockType.GEM) == False
        assert is_limit_up(0.20, StockType.GEM) == True

    def test_st_limit_up(self):
        """ST limit up at 5%."""
        assert is_limit_up(0.049, StockType.ST) == False
        assert is_limit_up(0.05, StockType.ST) == True


class TestIsLimitDown:
    """Test is_limit_down() function."""

    def test_main_board_limit_down(self):
        """Main board limit down at -10%."""
        assert is_limit_down(-0.099, StockType.MAIN_BOARD) == False
        assert is_limit_down(-0.10, StockType.MAIN_BOARD) == True
        assert is_limit_down(-0.105, StockType.MAIN_BOARD) == True

    def test_gem_limit_down(self):
        """GEM limit down at -20%."""
        assert is_limit_down(-0.19, StockType.GEM) == False
        assert is_limit_down(-0.20, StockType.GEM) == True

    def test_st_limit_down(self):
        """ST limit down at -5%."""
        assert is_limit_down(-0.049, StockType.ST) == False
        assert is_limit_down(-0.05, StockType.ST) == True


class TestGetAlertThreshold:
    """Test get_alert_threshold() for alert level detection."""

    def test_main_board_alert(self):
        """Main board alert at 9%."""
        assert get_alert_threshold(StockType.MAIN_BOARD) == 0.09

    def test_gem_alert(self):
        """GEM alert at 18%."""
        assert get_alert_threshold(StockType.GEM) == 0.18

    def test_star_alert(self):
        """STAR alert at 18%."""
        assert get_alert_threshold(StockType.STAR) == 0.18

    def test_bse_alert(self):
        """BSE alert at 27%."""
        assert get_alert_threshold(StockType.BSE) == 0.27

    def test_st_alert(self):
        """ST alert at 4.5%."""
        assert get_alert_threshold(StockType.ST) == 0.045

    def test_new_stock_alert(self):
        """New stock alert at 15%."""
        assert get_alert_threshold(StockType.NEW_STOCK) == 0.15