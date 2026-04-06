# A-Stock module - Market data source, indicators, monitor engine

from .market_rules import (
    StockType,
    get_limit_threshold,
    get_alert_threshold,
    detect_stock_type,
    is_limit_up,
    is_limit_down,
)

from .calendar import (
    TradingCalendar,
    is_trading_day,
    is_trading_hours,
    get_next_trading_day,
    check_suspended_stocks,
    get_calendar,
    get_trading_phase,
)

from .risk_alert import (
    RiskAlertManager,
    RiskAlert,
    RiskLevel,
    RiskFactor,
    check_abnormal_price,
    check_limit_down_warning,
    check_volume_surge,
    check_negative_news,
    check_indicator_reversal,
    check_sector_weakness,
    calculate_composite_risk_score,
    classify_risk_level,
    get_risk_manager,
    quick_risk_check,
)

__all__ = [
    # market_rules
    'StockType',
    'get_limit_threshold',
    'get_alert_threshold',
    'detect_stock_type',
    'is_limit_up',
    'is_limit_down',
    # calendar
    'TradingCalendar',
    'is_trading_day',
    'is_trading_hours',
    'get_next_trading_day',
    'check_suspended_stocks',
    'get_calendar',
    'get_trading_phase',
    # risk_alert
    'RiskAlertManager',
    'RiskAlert',
    'RiskLevel',
    'RiskFactor',
    'check_abnormal_price',
    'check_limit_down_warning',
    'check_volume_surge',
    'check_negative_news',
    'check_indicator_reversal',
    'check_sector_weakness',
    'calculate_composite_risk_score',
    'classify_risk_level',
    'get_risk_manager',
    'quick_risk_check',
]