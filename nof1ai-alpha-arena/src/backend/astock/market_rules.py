"""
A-Stock market rules module.

This module provides functionality for:
- Stock type classification (主板/创业板/科创板/北交所/ST/新股)
- Dynamic limit threshold calculation based on stock type
- Limit up/down detection
- Alert threshold calculation

Design reference: openspec/changes/astock-llm-monitor/design.md D7
"""

from enum import Enum
from typing import Optional, Dict, Any


class StockType(Enum):
    """
    Stock type enumeration for Chinese A-share market.

    Different stock types have different trading rules:
    - MAIN_BOARD: 主板, limit ±10%
    - GEM: 创业板 (300xxx), limit ±20%
    - STAR: 科创板 (688xxx), limit ±20%
    - BSE: 北交所 (8xxxxx, 4xxxxx), limit ±30%
    - ST: ST/*ST stocks, limit ±5%
    - NEW_STOCK: 新股 (first 5 trading days), no limit
    """
    MAIN_BOARD = "main"
    GEM = "gem"
    STAR = "star"
    BSE = "bse"
    ST = "st"
    NEW_STOCK = "new"


# Default thresholds for each stock type
# Format: {"up": limit_up, "down": limit_down, "alert": alert_threshold}
LIMIT_THRESHOLDS: Dict[StockType, Dict[str, Optional[float]]] = {
    StockType.MAIN_BOARD: {"up": 0.10, "down": -0.10, "alert": 0.09},
    StockType.GEM: {"up": 0.20, "down": -0.20, "alert": 0.18},
    StockType.STAR: {"up": 0.20, "down": -0.20, "alert": 0.18},
    StockType.BSE: {"up": 0.30, "down": -0.30, "alert": 0.27},
    StockType.ST: {"up": 0.05, "down": -0.05, "alert": 0.045},
    StockType.NEW_STOCK: {"up": None, "down": None, "alert": 0.15},
}


def get_limit_threshold(stock_type: StockType) -> Dict[str, Optional[float]]:
    """
    Get the limit threshold for a given stock type.

    Args:
        stock_type: The type of stock (MAIN_BOARD, GEM, STAR, BSE, ST, NEW_STOCK)

    Returns:
        Dictionary with keys:
            - "up": Upper limit (涨停), None for no limit
            - "down": Lower limit (跌停), None for no limit
            - "alert": Alert threshold for abnormal movement detection

    Examples:
        >>> get_limit_threshold(StockType.MAIN_BOARD)
        {'up': 0.10, 'down': -0.10, 'alert': 0.09}
        >>> get_limit_threshold(StockType.NEW_STOCK)
        {'up': None, 'down': None, 'alert': 0.15}
    """
    return LIMIT_THRESHOLDS.get(stock_type, LIMIT_THRESHOLDS[StockType.MAIN_BOARD])


def get_alert_threshold(stock_type: StockType) -> float:
    """
    Get the alert threshold for abnormal price movement detection.

    Args:
        stock_type: The type of stock

    Returns:
        The alert threshold as a decimal (e.g., 0.09 for 9%)

    Examples:
        >>> get_alert_threshold(StockType.MAIN_BOARD)
        0.09
        >>> get_alert_threshold(StockType.ST)
        0.045
    """
    threshold = get_limit_threshold(stock_type)
    return threshold["alert"]


def is_limit_up(pct_change: float, stock_type: StockType) -> bool:
    """
    Check if the price change reaches the limit up.

    Args:
        pct_change: Price change percentage as decimal (e.g., 0.10 for 10%)
        stock_type: The type of stock

    Returns:
        True if the price change reaches or exceeds the limit up

    Examples:
        >>> is_limit_up(0.099, StockType.MAIN_BOARD)
        False
        >>> is_limit_up(0.10, StockType.MAIN_BOARD)
        True
    """
    threshold = get_limit_threshold(stock_type)
    upper_limit = threshold["up"]
    if upper_limit is None:
        return False  # No limit for new stocks
    return pct_change >= upper_limit


def is_limit_down(pct_change: float, stock_type: StockType) -> bool:
    """
    Check if the price change reaches the limit down.

    Args:
        pct_change: Price change percentage as decimal (e.g., -0.10 for -10%)
        stock_type: The type of stock

    Returns:
        True if the price change reaches or exceeds the limit down

    Examples:
        >>> is_limit_down(-0.099, StockType.MAIN_BOARD)
        False
        >>> is_limit_down(-0.10, StockType.MAIN_BOARD)
        True
    """
    threshold = get_limit_threshold(stock_type)
    lower_limit = threshold["down"]
    if lower_limit is None:
        return False  # No limit for new stocks
    return pct_change <= lower_limit


def detect_stock_type(code: str, name: Optional[str] = None) -> StockType:
    """
    Detect stock type based on stock code and optionally name.

    Detection rules:
    1. If name contains "ST" or "*ST", return ST type
    2. Code starts with "688" -> STAR (科创板)
    3. Code starts with "300" -> GEM (创业板)
    4. Code starts with "8" or "4" -> BSE (北交所)
    5. Otherwise -> MAIN_BOARD (主板)

    Args:
        code: Stock code (e.g., "600000", "300001", "688001")
        name: Stock name (optional, for ST detection)

    Returns:
        The detected StockType

    Examples:
        >>> detect_stock_type("688001")
        <StockType.STAR: 'star'>
        >>> detect_stock_type("300750")
        <StockType.GEM: 'gem'>
        >>> detect_stock_type("830001")
        <StockType.BSE: 'bse'>
        >>> detect_stock_type("000001", name="ST某某")
        <StockType.ST: 'st'>
    """
    # Check for ST stocks first (highest priority)
    if name:
        name_upper = name.upper()
        if "ST" in name_upper:
            return StockType.ST

    # Check by code prefix
    code = code.strip()

    # 科创板 (STAR): 688xxx
    if code.startswith("688"):
        return StockType.STAR

    # 创业板 (GEM): 300xxx
    if code.startswith("300"):
        return StockType.GEM

    # 北交所 (BSE): 8xxxxx, 4xxxxx
    if code.startswith("8") or code.startswith("4"):
        return StockType.BSE

    # Default to main board
    return StockType.MAIN_BOARD


def get_stock_name(code: str) -> str:
    """
    Get stock name by code (placeholder for external lookup).

    This is a placeholder function. In production, this should
    query the database or API to get the actual stock name.

    Args:
        code: Stock code

    Returns:
        Stock name or empty string if not found
    """
    # TODO: Implement actual stock name lookup from database/API
    # This is a placeholder that returns empty string
    # In production, use akshare or database lookup
    return ""


def get_new_stock_days(code: str, listing_date=None) -> int:
    """
    Get the number of days since IPO for new stock detection.

    New stocks (within first 5 trading days) have no limit up/down.

    Args:
        code: Stock code
        listing_date: The listing date of the stock (optional)

    Returns:
        Number of trading days since listing, or -1 if unknown
    """
    # TODO: Implement actual calculation with trading calendar
    # This requires integration with TradingCalendar
    return -1


def is_new_stock(code: str, listing_date=None) -> bool:
    """
    Check if a stock is in its first 5 trading days.

    Args:
        code: Stock code
        listing_date: The listing date of the stock (optional)

    Returns:
        True if the stock is within first 5 trading days
    """
    days = get_new_stock_days(code, listing_date)
    return 0 <= days < 5