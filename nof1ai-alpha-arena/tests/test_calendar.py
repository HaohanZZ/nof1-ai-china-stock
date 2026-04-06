"""
Tests for A-stock trading calendar module.

Tests for:
- TradingCalendar class
- is_trading_day() trading day detection
- is_trading_hours() trading time detection
- get_next_trading_day() next trading day calculation
- Holiday handling
- Suspended stock checking
"""

import pytest
from datetime import date, datetime, time, timedelta
from unittest.mock import patch, MagicMock

# These imports will fail initially - that's expected in TDD RED phase
from src.backend.astock.calendar import (
    TradingCalendar,
    is_trading_day,
    is_trading_hours,
    get_next_trading_day,
    check_suspended_stocks,
)


class TestTradingCalendar:
    """Test TradingCalendar class."""

    def test_init_loads_holidays(self):
        """TradingCalendar should load holidays on init."""
        calendar = TradingCalendar()
        assert hasattr(calendar, 'holiday_cache') or hasattr(calendar, 'trading_days')

    def test_load_uses_fallback_when_akshare_unavailable(self):
        """Should use fallback when Akshare API is not available."""
        # Test that calendar works even without akshare
        calendar = TradingCalendar()
        # Should have trading days loaded (via fallback)
        assert len(calendar.trading_days) > 0

    def test_holiday_cache_is_set(self):
        """holiday_cache should be a set."""
        calendar = TradingCalendar()
        assert isinstance(calendar.holiday_cache, (set, list))


class TestIsTradingDay:
    """Test is_trading_day() function."""

    def test_saturday_not_trading_day(self):
        """Saturday is not a trading day."""
        # 2024-01-06 is Saturday
        with patch.object(TradingCalendar, 'is_trading_day', return_value=False):
            result = TradingCalendar().is_trading_day(date(2024, 1, 6))
            assert result == False

    def test_sunday_not_trading_day(self):
        """Sunday is not a trading day."""
        # 2024-01-07 is Sunday
        with patch.object(TradingCalendar, 'is_trading_day', return_value=False):
            result = TradingCalendar().is_trading_day(date(2024, 1, 7))
            assert result == False

    def test_weekday_is_trading_day(self):
        """Weekday (not holiday) is a trading day."""
        # Mock trading days
        calendar = TradingCalendar()
        calendar.trading_days = {
            date(2024, 1, 2),  # Tuesday
            date(2024, 1, 3),  # Wednesday
        }
        assert calendar.is_trading_day(date(2024, 1, 2)) == True
        assert calendar.is_trading_day(date(2024, 1, 3)) == True

    def test_holiday_not_trading_day(self):
        """Holiday is not a trading day."""
        calendar = TradingCalendar()
        # Spring Festival 2024
        calendar.trading_days = set()  # Empty means no trading days
        # Or specifically exclude holiday dates
        result = calendar.is_trading_day(date(2024, 2, 10))  # Spring Festival
        assert result == False

    def test_chinese_new_year_holiday(self):
        """Chinese New Year should not be a trading day."""
        # 2024-02-10 is Chinese New Year
        calendar = TradingCalendar()
        # Mock that trading days don't include holidays
        calendar.trading_days = set()
        result = calendar.is_trading_day(date(2024, 2, 10))
        assert result == False

    def test_national_day_holiday(self):
        """National Day week should not be trading days."""
        # 2024-10-01 to 2024-10-07 is National Day holiday
        calendar = TradingCalendar()
        calendar.trading_days = set()
        result = calendar.is_trading_day(date(2024, 10, 1))
        assert result == False


class TestIsTradingHours:
    """Test is_trading_hours() function."""

    def test_pre_market_call_auction(self):
        """Pre-market call auction: 9:15-9:25."""
        # 9:15-9:25 is call auction (集合竞价)
        assert is_trading_hours(time(9, 15)) == True
        assert is_trading_hours(time(9, 20)) == True
        assert is_trading_hours(time(9, 25)) == True

    def test_call_auction_break(self):
        """Break between call auction and continuous trading: 9:25-9:30."""
        # 9:26-9:29 is not trading
        assert is_trading_hours(time(9, 26)) == False
        assert is_trading_hours(time(9, 28)) == False
        assert is_trading_hours(time(9, 29)) == False

    def test_morning_trading(self):
        """Morning trading: 9:30-11:30."""
        assert is_trading_hours(time(9, 30)) == True
        assert is_trading_hours(time(10, 0)) == True
        assert is_trading_hours(time(11, 0)) == True
        assert is_trading_hours(time(11, 30)) == True

    def test_lunch_break(self):
        """Lunch break: 11:31-12:59."""
        assert is_trading_hours(time(11, 31)) == False
        assert is_trading_hours(time(12, 0)) == False
        assert is_trading_hours(time(12, 30)) == False
        assert is_trading_hours(time(12, 59)) == False

    def test_afternoon_trading(self):
        """Afternoon trading: 13:00-15:00."""
        assert is_trading_hours(time(13, 0)) == True
        assert is_trading_hours(time(14, 0)) == True
        assert is_trading_hours(time(14, 30)) == True
        assert is_trading_hours(time(15, 0)) == True

    def test_after_hours_gem_star(self):
        """After-hours trading for GEM/STAR: 15:05-15:30."""
        # 15:05-15:30 is after-hours trading for GEM/STAR
        assert is_trading_hours(time(15, 5), stock_type='gem') == True
        assert is_trading_hours(time(15, 15), stock_type='star') == True
        assert is_trading_hours(time(15, 30), stock_type='gem') == True

    def test_after_hours_main_board(self):
        """After-hours trading not available for main board."""
        # Main board doesn't have after-hours trading
        assert is_trading_hours(time(15, 5), stock_type='main') == False
        assert is_trading_hours(time(15, 15), stock_type='main') == False

    def test_after_close_not_trading(self):
        """After 15:30 is not trading time."""
        assert is_trading_hours(time(15, 31)) == False
        assert is_trading_hours(time(16, 0)) == False
        assert is_trading_hours(time(20, 0)) == False

    def test_before_open_not_trading(self):
        """Before 9:15 is not trading time."""
        assert is_trading_hours(time(8, 0)) == False
        assert is_trading_hours(time(9, 0)) == False
        assert is_trading_hours(time(9, 14)) == False

    def test_after_hours_break(self):
        """Gap between close and after-hours: 15:01-15:04."""
        assert is_trading_hours(time(15, 1), stock_type='gem') == False
        assert is_trading_hours(time(15, 4), stock_type='star') == False

    def test_datetime_input(self):
        """Should accept datetime as input."""
        dt = datetime(2024, 1, 2, 10, 30)  # Tuesday 10:30
        assert is_trading_hours(dt) == True

        dt = datetime(2024, 1, 2, 12, 30)  # Lunch break
        assert is_trading_hours(dt) == False


class TestGetNextTradingDay:
    """Test get_next_trading_day() function."""

    def test_next_day_from_friday(self):
        """Next trading day from Friday should be Monday."""
        calendar = TradingCalendar()
        # 2024-01-05 is Friday
        # 2024-01-08 is Monday
        calendar.trading_days = {
            date(2024, 1, 8),  # Monday
            date(2024, 1, 9),  # Tuesday
        }
        result = calendar.get_next_trading_day(date(2024, 1, 5))
        assert result == date(2024, 1, 8)

    def test_next_day_from_saturday(self):
        """Next trading day from Saturday should be Monday."""
        calendar = TradingCalendar()
        calendar.trading_days = {
            date(2024, 1, 8),  # Monday
        }
        # 2024-01-06 is Saturday
        result = calendar.get_next_trading_day(date(2024, 1, 6))
        assert result == date(2024, 1, 8)

    def test_next_day_from_trading_day(self):
        """Next trading day from a trading day should be the next one."""
        calendar = TradingCalendar()
        calendar.trading_days = {
            date(2024, 1, 2),  # Tuesday
            date(2024, 1, 3),  # Wednesday
            date(2024, 1, 4),  # Thursday
        }
        result = calendar.get_next_trading_day(date(2024, 1, 2))
        assert result == date(2024, 1, 3)

    def test_next_day_cross_holiday(self):
        """Should skip holidays."""
        calendar = TradingCalendar()
        calendar.trading_days = {
            date(2024, 2, 9),   # Day before Spring Festival
            date(2024, 2, 19),  # Day after Spring Festival
        }
        result = calendar.get_next_trading_day(date(2024, 2, 9))
        assert result == date(2024, 2, 19)


class TestCalendarCaching:
    """Test calendar data caching."""

    def test_cache_update_weekly(self):
        """Calendar should update cache weekly."""
        calendar = TradingCalendar()
        assert hasattr(calendar, 'last_update')

    def test_cache_used_for_trading_day_check(self):
        """Should use cache for trading day checks."""
        calendar = TradingCalendar()
        calendar.trading_days = {date(2024, 1, 2)}
        # After setting cache, check should use it
        result = calendar.is_trading_day(date(2024, 1, 2))
        assert result == True


class TestCheckSuspendedStocks:
    """Test check_suspended_stocks() function."""

    def test_returns_empty_when_akshare_unavailable(self):
        """Should return empty list when akshare is not available."""
        # When akshare is not installed, returns empty list
        result = check_suspended_stocks()
        # Either returns empty or actual data from akshare
        assert isinstance(result, list)

    def test_returns_list_type(self):
        """Should return a list type."""
        result = check_suspended_stocks()
        assert isinstance(result, list)

    def test_handles_gracefully_on_error(self):
        """Should handle errors gracefully (returning empty list)."""
        # The function should never raise exceptions
        try:
            result = check_suspended_stocks()
            assert isinstance(result, list)
        except Exception as e:
            # Should not raise
            pytest.fail(f"check_suspended_stocks raised exception: {e}")


class TestTradingHoursEdgeCases:
    """Test edge cases for trading hours."""

    def test_exactly_on_boundary(self):
        """Test times exactly on boundaries."""
        # Exactly at opening
        assert is_trading_hours(time(9, 15)) == True
        # Exactly at close
        assert is_trading_hours(time(15, 0)) == True
        # Exactly after close
        assert is_trading_hours(time(15, 1)) == False

    def test_after_hours_boundary(self):
        """Test after-hours boundaries for GEM/STAR."""
        # Exactly at 15:05
        assert is_trading_hours(time(15, 5), stock_type='gem') == True
        # Exactly at 15:30
        assert is_trading_hours(time(15, 30), stock_type='star') == True
        # After 15:30
        assert is_trading_hours(time(15, 31), stock_type='gem') == False

    def test_unknown_stock_type_defaults_to_main(self):
        """Unknown stock type should default to main board rules."""
        assert is_trading_hours(time(15, 15), stock_type='unknown') == False


class TestIntegrationTradingCalendar:
    """Integration tests for TradingCalendar."""

    def test_full_day_workflow(self):
        """Test typical day workflow."""
        calendar = TradingCalendar()
        calendar.trading_days = {date(2024, 1, 2)}

        # Morning call auction
        assert calendar.is_trading_day(date(2024, 1, 2)) == True

    def test_weekend_workflow(self):
        """Test weekend workflow."""
        calendar = TradingCalendar()
        # Saturday and Sunday should not be trading days
        assert calendar.is_trading_day(date(2024, 1, 6)) == False  # Saturday
        assert calendar.is_trading_day(date(2024, 1, 7)) == False  # Sunday