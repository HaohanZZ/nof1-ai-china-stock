"""
A-Stock trading calendar module.

This module provides functionality for:
- Trading day detection (weekends and holidays)
- Trading hours detection (including call auction and after-hours)
- Next trading day calculation
- Suspended stocks checking
- Calendar data caching

Design reference: openspec/changes/astock-llm-monitor/design.md D8
"""

import logging
from datetime import date, datetime, time, timedelta
from typing import Optional, Set, List, Union

# Configure logging
logger = logging.getLogger(__name__)

# Try to import akshare, but make it optional
try:
    import akshare as ak
    AKSHARE_AVAILABLE = True
except ImportError:
    AKSHARE_AVAILABLE = False
    logger.warning("akshare not available, using fallback calendar")


# Default trading hours configuration
CALL_AUCTION_START = time(9, 15)
CALL_AUCTION_END = time(9, 25)
MORNING_START = time(9, 30)
MORNING_END = time(11, 30)
AFTERNOON_START = time(13, 0)
AFTERNOON_END = time(15, 0)
AFTER_HOURS_START = time(15, 5)
AFTER_HOURS_END = time(15, 30)


class TradingCalendar:
    """
    A-Share trading calendar for trading day and time detection.

    Features:
    - Holiday detection (loaded from akshare or fallback data)
    - Weekend detection
    - Trading hours detection
    - After-hours trading for GEM/STAR stocks
    - Calendar data caching with weekly updates
    """

    def __init__(self):
        """Initialize the trading calendar with holiday data."""
        self._trading_days: Set[date] = set()
        self._holidays: Set[date] = set()
        self._last_update: Optional[datetime] = None
        self._suspended_cache: List[str] = []
        self._suspended_cache_time: Optional[datetime] = None

        # Load initial data
        self._load_trading_days()

    def _load_trading_days(self) -> None:
        """
        Load trading days from akshare or use fallback data.

        The calendar tries to load from akshare API first.
        If that fails, it uses a minimal fallback dataset.
        """
        try:
            if AKSHARE_AVAILABLE:
                df = ak.tool_trade_date_hist_sina()
                # Convert to date objects
                self._trading_days = set()
                for trade_date_str in df['trade_date'].tolist():
                    if isinstance(trade_date_str, str):
                        trade_date = datetime.strptime(trade_date_str, '%Y-%m-%d').date()
                    else:
                        trade_date = trade_date_str
                    self._trading_days.add(trade_date)
                logger.info(f"Loaded {len(self._trading_days)} trading days from akshare")
            else:
                self._load_fallback_trading_days()
        except Exception as e:
            logger.warning(f"Failed to load trading days from akshare: {e}")
            self._load_fallback_trading_days()

        self._last_update = datetime.now()

    def _load_fallback_trading_days(self) -> None:
        """
        Load fallback trading days for recent years.

        This is used when akshare is not available.
        Generates all weekdays (Mon-Fri) as trading days for the current year.
        """
        self._trading_days = set()
        current_year = date.today().year

        # Generate weekdays for current year and next/previous years
        for year in range(current_year - 1, current_year + 2):
            start_date = date(year, 1, 1)
            end_date = date(year, 12, 31)

            current = start_date
            while current <= end_date:
                if current.weekday() < 5:  # Monday = 0, Friday = 4
                    self._trading_days.add(current)
                current += timedelta(days=1)

        logger.info(f"Loaded {len(self._trading_days)} fallback trading days")

    def _should_refresh(self) -> bool:
        """Check if the calendar should be refreshed (weekly)."""
        if self._last_update is None:
            return True

        days_since_update = (datetime.now() - self._last_update).days
        return days_since_update >= 7

    def refresh_if_needed(self) -> None:
        """Refresh trading days if cache is stale."""
        if self._should_refresh():
            logger.info("Refreshing trading calendar...")
            self._load_trading_days()

    @property
    def trading_days(self) -> Set[date]:
        """Get the set of trading days."""
        self.refresh_if_needed()
        return self._trading_days

    @trading_days.setter
    def trading_days(self, value: Set[date]) -> None:
        """Set the trading days (for testing)."""
        self._trading_days = value

    @property
    def holiday_cache(self) -> Set[date]:
        """
        Alias for trading_days for backward compatibility.

        Note: This actually returns trading days (not holidays).
        The name 'holiday_cache' is kept for API compatibility.
        """
        self.refresh_if_needed()
        return self._trading_days

    @holiday_cache.setter
    def holiday_cache(self, value: Set[date]) -> None:
        """Set the trading days via holiday_cache alias."""
        self._trading_days = value

    @property
    def last_update(self) -> Optional[datetime]:
        """Get the last update time."""
        return self._last_update

    def is_trading_day(self, d: Optional[date] = None) -> bool:
        """
        Check if a date is a trading day.

        Args:
            d: The date to check. If None, uses today.

        Returns:
            True if the date is a trading day, False otherwise.

        Examples:
            >>> calendar = TradingCalendar()
            >>> # Check if today is a trading day
            >>> calendar.is_trading_day()
            >>> # Check a specific date
            >>> calendar.is_trading_day(date(2024, 1, 2))  # Tuesday
        """
        if d is None:
            d = date.today()

        # Weekend check
        if d.weekday() >= 5:  # Saturday = 5, Sunday = 6
            return False

        # Holiday check - must be in trading days set
        self.refresh_if_needed()
        return d in self._trading_days

    def get_next_trading_day(self, d: Optional[date] = None) -> date:
        """
        Get the next trading day after a given date.

        Args:
            d: The starting date. If None, uses today.

        Returns:
            The next trading day.

        Examples:
            >>> calendar = TradingCalendar()
            >>> # Get next trading day from today
            >>> calendar.get_next_trading_day()
            >>> # Get next trading day from a Friday
            >>> calendar.get_next_trading_day(date(2024, 1, 5))  # Friday
        """
        if d is None:
            d = date.today()

        next_day = d + timedelta(days=1)

        # Look for next trading day (max 30 days to avoid infinite loop)
        for _ in range(30):
            if self.is_trading_day(next_day):
                return next_day
            next_day += timedelta(days=1)

        # Fallback - shouldn't happen in practice
        raise ValueError("Could not find next trading day within 30 days")

    def get_previous_trading_day(self, d: Optional[date] = None) -> date:
        """
        Get the previous trading day before a given date.

        Args:
            d: The starting date. If None, uses today.

        Returns:
            The previous trading day.
        """
        if d is None:
            d = date.today()

        prev_day = d - timedelta(days=1)

        for _ in range(30):
            if self.is_trading_day(prev_day):
                return prev_day
            prev_day -= timedelta(days=1)

        raise ValueError("Could not find previous trading day within 30 days")


def is_trading_hours(
    t: Union[time, datetime],
    stock_type: str = "main"
) -> bool:
    """
    Check if a time is within trading hours.

    Trading hours for A-share market:
    - Call auction (集合竞价): 9:15-9:25
    - Break: 9:25-9:30
    - Morning continuous: 9:30-11:30
    - Lunch break: 11:30-13:00
    - Afternoon continuous: 13:00-15:00
    - After-hours (盘后固定价格, GEM/STAR only): 15:05-15:30

    Args:
        t: The time to check (time or datetime object)
        stock_type: Stock type for after-hours trading ('main', 'gem', 'star')

    Returns:
        True if the time is within trading hours.

    Examples:
        >>> is_trading_hours(time(10, 30))  # Morning trading
        True
        >>> is_trading_hours(time(12, 30))  # Lunch break
        False
        >>> is_trading_hours(time(15, 15), stock_type='gem')  # After-hours for GEM
        True
    """
    # Convert datetime to time if needed
    if isinstance(t, datetime):
        t = t.time()

    # Call auction: 9:15-9:25
    if CALL_AUCTION_START <= t <= CALL_AUCTION_END:
        return True

    # Morning continuous trading: 9:30-11:30
    if MORNING_START <= t <= MORNING_END:
        return True

    # Afternoon continuous trading: 13:00-15:00
    if AFTERNOON_START <= t <= AFTERNOON_END:
        return True

    # After-hours trading (盘后固定价格交易): 15:05-15:30
    # Only for GEM and STAR stocks
    if stock_type.lower() in ('gem', 'star'):
        if AFTER_HOURS_START <= t <= AFTER_HOURS_END:
            return True

    return False


def get_trading_phase(t: Union[time, datetime]) -> str:
    """
    Get the current trading phase.

    Args:
        t: The time to check (time or datetime object)

    Returns:
        String describing the trading phase:
        - 'pre_market': Before 9:15
        - 'call_auction': 9:15-9:25
        - 'call_auction_break': 9:25-9:30
        - 'morning': 9:30-11:30
        - 'lunch_break': 11:30-13:00
        - 'afternoon': 13:00-15:00
        - 'after_hours_break': 15:00-15:05
        - 'after_hours': 15:05-15:30 (GEM/STAR only)
        - 'closed': After 15:30
    """
    if isinstance(t, datetime):
        t = t.time()

    if t < CALL_AUCTION_START:
        return 'pre_market'
    elif t <= CALL_AUCTION_END:
        return 'call_auction'
    elif t < MORNING_START:
        return 'call_auction_break'
    elif t <= MORNING_END:
        return 'morning'
    elif t < AFTERNOON_START:
        return 'lunch_break'
    elif t <= AFTERNOON_END:
        return 'afternoon'
    elif t < AFTER_HOURS_START:
        return 'after_hours_break'
    elif t <= AFTER_HOURS_END:
        return 'after_hours'
    else:
        return 'closed'


def check_suspended_stocks() -> List[str]:
    """
    Get list of currently suspended stocks.

    Uses akshare to fetch suspended stocks data.

    Returns:
        List of suspended stock codes.

    Examples:
        >>> suspended = check_suspended_stocks()
        >>> '000001' in suspended  # Check if a stock is suspended
    """
    if not AKSHARE_AVAILABLE:
        logger.warning("akshare not available, cannot check suspended stocks")
        return []

    try:
        df = ak.stock_tfp_em()
        if df.empty:
            return []

        # Get the stock codes column (代码)
        code_column = '代码' if '代码' in df.columns else df.columns[0]
        return df[code_column].tolist()

    except Exception as e:
        logger.error(f"Failed to fetch suspended stocks: {e}")
        return []


def is_stock_suspended(code: str) -> bool:
    """
    Check if a specific stock is suspended.

    Args:
        code: Stock code to check

    Returns:
        True if the stock is currently suspended.
    """
    suspended = check_suspended_stocks()
    return code in suspended


# Create a default calendar instance
_default_calendar: Optional[TradingCalendar] = None


def get_calendar() -> TradingCalendar:
    """
    Get the default trading calendar instance.

    Returns:
        The default TradingCalendar instance (singleton pattern).
    """
    global _default_calendar
    if _default_calendar is None:
        _default_calendar = TradingCalendar()
    return _default_calendar


# Standalone helper functions (delegate to default calendar)

def is_trading_day(d: Optional[date] = None) -> bool:
    """
    Check if a date is a trading day using the default calendar.

    Args:
        d: The date to check. If None, uses today.

    Returns:
        True if the date is a trading day, False otherwise.
    """
    return get_calendar().is_trading_day(d)


def get_next_trading_day(d: Optional[date] = None) -> date:
    """
    Get the next trading day after a given date using the default calendar.

    Args:
        d: The starting date. If None, uses today.

    Returns:
        The next trading day.
    """
    return get_calendar().get_next_trading_day(d)