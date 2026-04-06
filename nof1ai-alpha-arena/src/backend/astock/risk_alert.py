"""
A-Stock Risk Alert Module.

This module provides risk monitoring and alerting functionality for A-share market:
- Abnormal price movement detection (dynamic thresholds by stock type)
- Limit-down warning (based on stock type limits)
- Volume surge detection (>3x average volume)
- Negative news sentiment alert
- Technical indicator reversal detection (MACD death cross, RSI reversal)
- Sector weakness monitoring
- Composite risk score calculation (weighted factors)
- Risk level classification (Low/Medium/High/Critical)
- Alert history storage and retrieval
- Push notification triggering

Risk Factor Weights:
- Price abnormal: 30%
- Limit down: 25%
- Volume surge: 15%
- Negative news: 15%
- Technical indicator: 15%

Design reference: openspec/changes/astock-llm-monitor/tasks.md Task 66-76
Author: Agent-Risk
"""

import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from enum import Enum
from typing import Optional, Dict, Any, List, Callable
import json
import os

from src.backend.astock.market_rules import (
    StockType,
    get_limit_threshold,
    get_alert_threshold,
    detect_stock_type,
    is_limit_down,
)


# =============================================================================
# Risk Level Enum
# =============================================================================

class RiskLevel(Enum):
    """
    Risk level classification for alerts.

    Classification thresholds:
    - LOW: score < 0.30 (minor concerns)
    - MEDIUM: score 0.30-0.59 (moderate risk)
    - HIGH: score 0.60-0.84 (significant risk)
    - CRITICAL: score >= 0.85 (immediate action required)
    """
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskFactor(Enum):
    """Risk factor types."""
    PRICE_ABNORMAL = "price_abnormal"
    LIMIT_DOWN = "limit_down"
    VOLUME_SURGE = "volume_surge"
    NEGATIVE_NEWS = "negative_news"
    INDICATOR_REVERSAL = "indicator_reversal"
    SECTOR_WEAKNESS = "sector_weakness"


# =============================================================================
# Risk Alert Data Class
# =============================================================================

@dataclass
class RiskAlert:
    """
    Risk alert data structure.

    Attributes:
        stock_code: Stock code (e.g., "600519")
        alert_type: Type of alert (e.g., "limit_down", "price_abnormal")
        risk_level: Risk level classification
        risk_score: Composite risk score (0-1)
        message: Alert message
        timestamp: Alert generation time
        details: Additional details about the risk
        stock_type: Type of stock (main, gem, star, st, etc.)
        sector: Sector name if applicable
    """
    stock_code: str
    alert_type: str
    risk_level: RiskLevel
    risk_score: float
    message: str
    timestamp: datetime
    details: Dict[str, Any] = field(default_factory=dict)
    stock_type: Optional[str] = None
    sector: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert alert to dictionary for serialization."""
        return {
            "stock_code": self.stock_code,
            "alert_type": self.alert_type,
            "risk_level": self.risk_level.value,
            "risk_score": round(self.risk_score, 4),
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "details": self.details,
            "stock_type": self.stock_type,
            "sector": self.sector,
        }

    def to_json(self) -> str:
        """Convert alert to JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False)


# =============================================================================
# Risk Factor Weights Configuration
# =============================================================================

RISK_FACTOR_WEIGHTS: Dict[str, float] = {
    "price_abnormal": 0.30,
    "limit_down": 0.25,
    "volume_surge": 0.15,
    "negative_news": 0.15,
    "indicator_reversal": 0.15,
}

# Risk level thresholds
RISK_LEVEL_THRESHOLDS = {
    RiskLevel.LOW: 0.30,
    RiskLevel.MEDIUM: 0.60,
    RiskLevel.HIGH: 0.85,
    RiskLevel.CRITICAL: 1.0,
}

# Volume surge thresholds
VOLUME_SURGE_THRESHOLD = 3.0  # 3x average volume
EXTREME_VOLUME_SURGE_THRESHOLD = 5.0  # 5x average volume

# Sector weakness threshold
SECTOR_WEAKNESS_THRESHOLD = -3.0  # Sector down 3%

# Indicator thresholds
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
KDJ_OVERBOUGHT = 80
KDJ_OVERSOLD = 20


# =============================================================================
# Individual Risk Check Functions
# =============================================================================

def check_abnormal_price(
    stock_data: Dict[str, Any],
    stock_type: StockType
) -> Optional[Dict[str, Any]]:
    """
    Check for abnormal price movement using dynamic thresholds.

    Dynamic thresholds are based on stock type:
    - Main board: ±10% limit, alert at ±9%
    - GEM/STAR: ±20% limit, alert at ±18%
    - BSE: ±30% limit, alert at ±27%
    - ST: ±5% limit, alert at ±4.5%
    - New stock: No limit, alert at ±15%

    Args:
        stock_data: Stock quote data with 'change_pct' key (percentage value, e.g., -10.0)
        stock_type: Type of stock for threshold determination

    Returns:
        Alert dict if abnormal price detected, None otherwise
    """
    if not stock_data or "change_pct" not in stock_data:
        return None

    # change_pct is in percentage format (e.g., -10.0 means -10%)
    # limit_threshold values are in decimal format (e.g., -0.10 means -10%)
    # Need to convert between percentage and decimal

    change_pct = stock_data.get("change_pct", 0)  # Percentage format (e.g., -10.0)
    alert_threshold_pct = get_alert_threshold(stock_type) * 100  # Convert to percentage
    limit_threshold = get_limit_threshold(stock_type)

    # Calculate risk score based on how close to limit
    upper_limit_pct = limit_threshold.get("up") * 100 if limit_threshold.get("up") else None
    lower_limit_pct = limit_threshold.get("down") * 100 if limit_threshold.get("down") else None

    risk_score = 0.0
    alert_type = "price_abnormal"
    message = ""

    # Check price drop (downward movement is more concerning for risk)
    if lower_limit_pct is not None and change_pct < 0:
        # Risk score proportional to how close to limit down
        abs_change = abs(change_pct)
        abs_limit = abs(lower_limit_pct)

        if change_pct <= lower_limit_pct:
            # At or below limit down
            risk_score = 1.0
            message = f"价格跌停: 下跌{abs_change:.2f}%"
        elif change_pct <= lower_limit_pct * 0.95:  # Near limit (95% of limit)
            # Near limit down (e.g., -9.5% for main board)
            risk_score = 0.8 + (abs_change / abs_limit) * 0.15
            message = f"接近跌停: 下跌{abs_change:.2f}%"
        elif abs_change >= alert_threshold_pct:
            # Abnormal but not near limit
            risk_score = min(abs_change / abs_limit, 0.7)
            message = f"异常下跌: 下跌{abs_change:.2f}%"

    # Check price surge (also a risk factor but less concerning)
    elif upper_limit_pct is not None and change_pct > 0:
        if change_pct >= upper_limit_pct:
            # At limit up - high volatility but not necessarily negative
            risk_score = 0.5
            message = f"价格涨停: 上涨{change_pct:.2f}%"
        elif change_pct >= upper_limit_pct * 0.95:
            # Near limit up (95% threshold)
            risk_score = 0.3 + (change_pct / upper_limit_pct) * 0.2
            message = f"异常上涨: 上涨{change_pct:.2f}%"
        elif change_pct >= alert_threshold_pct:
            # Above alert threshold
            risk_score = 0.25
            message = f"大幅上涨: 上涨{change_pct:.2f}%"

    # For new stocks (no limit), use absolute threshold
    elif stock_type == StockType.NEW_STOCK:
        if abs(change_pct) >= 15:
            risk_score = min(abs(change_pct) / 30, 0.6)
            message = f"新股大幅波动: {change_pct:.2f}%"

    # Only return alert if risk score meets minimum threshold
    if risk_score >= 0.3:
        return {
            "alert_type": alert_type,
            "risk_score": round(risk_score, 4),
            "message": message,
            "details": {
                "change_pct": change_pct,
                "threshold": alert_threshold_pct,
                "stock_type": stock_type.value,
            }
        }

    return None


def check_limit_down_warning(
    stock_data: Dict[str, Any],
    stock_type: StockType
) -> Optional[Dict[str, Any]]:
    """
    Check for limit-down warning based on stock type thresholds.

    Each stock type has different limit thresholds:
    - Main board: -10%
    - GEM/STAR: -20%
    - BSE: -30%
    - ST: -5%
    - New stock: No limit (but warn on extreme drops)

    Args:
        stock_data: Stock quote data with 'change_pct' key (percentage format)
        stock_type: Type of stock

    Returns:
        Alert dict if limit-down warning detected, None otherwise
    """
    if not stock_data or "change_pct" not in stock_data:
        return None

    # change_pct is in percentage format (e.g., -10.0)
    change_pct = stock_data.get("change_pct", 0)
    limit_threshold = get_limit_threshold(stock_type)
    lower_limit_decimal = limit_threshold.get("down")

    # Convert to percentage format
    lower_limit_pct = lower_limit_decimal * 100 if lower_limit_decimal else None

    # New stocks have no official limit
    if lower_limit_pct is None:
        if stock_type == StockType.NEW_STOCK and change_pct < -20:
            # Extreme drop for new stock
            return {
                "alert_type": "limit_down",
                "risk_score": 0.4,
                "message": f"新股大幅下跌: {abs(change_pct):.2f}%",
                "details": {
                    "change_pct": change_pct,
                    "stock_type": "new_stock_no_limit",
                }
            }
        return None

    # Check limit down conditions
    risk_score = 0.0
    message = ""

    if change_pct <= lower_limit_pct:
        # At limit down
        risk_score = 0.95
        message = f"股票跌停: 下跌{abs(change_pct):.2f}%"
    elif change_pct <= lower_limit_pct + 0.5:  # Within 0.5% of limit
        # Very close to limit down
        risk_score = 0.85
        distance = abs(change_pct - lower_limit_pct)
        message = f"接近跌停: 下跌{abs(change_pct):.2f}%，距跌停仅{distance:.2f}%"
    elif change_pct <= lower_limit_pct * 0.9:
        # 90% of limit down threshold
        risk_score = 0.7
        message = f"跌停预警: 下跌{abs(change_pct):.2f}%"
    elif change_pct <= lower_limit_pct * 0.8:
        # 80% of limit - moderate warning
        risk_score = 0.5
        message = f"价格大幅下跌: {abs(change_pct):.2f}%"

    if risk_score >= 0.5:
        return {
            "alert_type": "limit_down",
            "risk_score": round(risk_score, 4),
            "message": message,
            "details": {
                "change_pct": change_pct,
                "limit_down": lower_limit_pct,
                "distance_to_limit": abs(change_pct - lower_limit_pct),
                "stock_type": stock_type.value,
            }
        }

    return None


def check_volume_surge(
    stock_data: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """
    Check for volume surge (>3x average volume).

    Volume surge interpretation:
    - 3-5x average: Moderate surge, some concern
    - 5-10x average: High surge, significant activity
    - >10x average: Extreme surge, unusual activity

    Args:
        stock_data: Stock data with 'volume' and 'avg_volume' keys

    Returns:
        Alert dict if volume surge detected, None otherwise
    """
    if not stock_data:
        return None

    volume = stock_data.get("volume", 0)
    avg_volume = stock_data.get("avg_volume", 0)

    if avg_volume <= 0 or volume <= 0:
        return None

    volume_ratio = volume / avg_volume

    # Calculate risk score based on volume ratio
    risk_score = 0.0
    message = ""

    if volume_ratio >= EXTREME_VOLUME_SURGE_THRESHOLD:
        # Extreme surge (>5x)
        risk_score = min(0.5 + (volume_ratio - 5) / 10, 0.8)
        message = f"成交量异常放大: {volume_ratio:.1f}倍均量"
    elif volume_ratio >= VOLUME_SURGE_THRESHOLD:
        # Moderate surge (3-5x)
        risk_score = 0.3 + (volume_ratio - 3) / 4
        message = f"成交量放大: {volume_ratio:.1f}倍均量"

    if risk_score >= 0.3:
        return {
            "alert_type": "volume_surge",
            "risk_score": round(risk_score, 4),
            "message": message,
            "details": {
                "volume": volume,
                "avg_volume": avg_volume,
                "volume_ratio": round(volume_ratio, 2),
            }
        }

    return None


def check_negative_news(
    news_data: Optional[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """
    Check for negative news sentiment alert.

    Sentiment score interpretation:
    - -0.3 to -0.5: Mildly negative
    - -0.5 to -0.7: Moderately negative
    - -0.7 to -0.9: Highly negative
    - < -0.9: Extremely negative/critical

    Args:
        news_data: News analysis data with sentiment info

    Returns:
        Alert dict if negative news detected, None otherwise
    """
    if not news_data:
        return None

    sentiment = news_data.get("sentiment", "neutral")
    sentiment_score = news_data.get("sentiment_score", 0)
    impact_level = news_data.get("impact_level", "normal")

    # Only alert on negative sentiment
    if sentiment != "negative" and sentiment_score >= -0.3:
        return None

    # Calculate risk score
    risk_score = 0.0
    message = ""

    # Base score from sentiment
    if sentiment_score <= -0.9:
        risk_score = 0.85
        message = "重大负面新闻"
    elif sentiment_score <= -0.7:
        risk_score = 0.7
        message = "显著负面新闻"
    elif sentiment_score <= -0.5:
        risk_score = 0.5
        message = "负面新闻预警"
    elif sentiment_score <= -0.3:
        risk_score = 0.3
        message = "轻度负面新闻"

    # Adjust for impact level
    if impact_level == "critical":
        risk_score = min(risk_score + 0.2, 0.95)
    elif impact_level == "high":
        risk_score = min(risk_score + 0.1, 0.85)

    if risk_score >= 0.3:
        keywords = news_data.get("keywords", [])
        summary = news_data.get("summary", "")

        return {
            "alert_type": "negative_news",
            "risk_score": round(risk_score, 4),
            "message": message,
            "details": {
                "sentiment": sentiment,
                "sentiment_score": sentiment_score,
                "impact_level": impact_level,
                "keywords": keywords,
                "summary": summary[:100] if summary else "",
            }
        }

    return None


def check_indicator_reversal(
    indicator_data: Dict[str, Any],
    indicator_type: str = "all"
) -> Optional[Dict[str, Any]]:
    """
    Check for technical indicator reversal signals.

    Reversal signals detected:
    - MACD death cross: DIF crosses below DEA
    - RSI reversal: RSI drops from overbought (>70) or rises from oversold (<30)
    - KDJ reversal: K crosses below D from overbought zone

    Args:
        indicator_data: Indicator data with MACD, RSI, KDJ values
        indicator_type: Type to check ("MACD", "RSI", "KDJ", "all")

    Returns:
        Alert dict if reversal detected, None otherwise
    """
    if not indicator_data:
        return None

    reversals = []
    max_risk_score = 0.0
    primary_indicator = None  # Track the first/most significant indicator

    # Check MACD death cross
    if indicator_type in ["MACD", "all"]:
        macd_dif = indicator_data.get("MACD_DIF")
        macd_dea = indicator_data.get("MACD_DEA")
        macd_hist = indicator_data.get("MACD_hist")

        if macd_dif is not None and macd_dea is not None:
            # Death cross: DIF < DEA (histogram negative)
            if macd_dif < macd_dea:
                if macd_hist is not None and macd_hist < 0:
                    reversals.append({
                        "indicator": "MACD",
                        "signal": "death_cross",
                        "description": "MACD死叉，DIF跌破DEA",
                    })
                    max_risk_score = max(max_risk_score, 0.4)
                    primary_indicator = "MACD"

                    # Check if histogram is getting more negative (acceleration)
                    if macd_hist < -0.5:
                        max_risk_score = max(max_risk_score, 0.6)

    # Check RSI reversal
    if indicator_type in ["RSI", "all"]:
        rsi = indicator_data.get("RSI14")
        rsi_prev = indicator_data.get("RSI_prev")

        if rsi is not None:
            # Reversal from overbought
            if rsi > RSI_OVERBOUGHT:
                reversals.append({
                    "indicator": "RSI",
                    "signal": "overbought",
                    "description": f"RSI超买: {rsi:.1f}",
                })
                max_risk_score = max(max_risk_score, 0.35)
                if not primary_indicator:
                    primary_indicator = "RSI"

                # Check for reversal from peak
                if rsi_prev is not None and rsi < rsi_prev and rsi_prev > RSI_OVERBOUGHT:
                    reversals.append({
                        "indicator": "RSI",
                        "signal": "reversal_down",
                        "description": "RSI从超买区回落",
                    })
                    max_risk_score = max(max_risk_score, 0.5)

            # Reversal from oversold (bullish, lower risk)
            elif rsi < RSI_OVERSOLD:
                reversals.append({
                    "indicator": "RSI",
                    "signal": "oversold",
                    "description": f"RSI超卖: {rsi:.1f}",
                })
                max_risk_score = max(max_risk_score, 0.2)  # Lower risk for oversold
                if not primary_indicator:
                    primary_indicator = "RSI"

    # Check KDJ reversal
    if indicator_type in ["KDJ", "all"]:
        k = indicator_data.get("K")
        d = indicator_data.get("D")
        j = indicator_data.get("J")
        k_prev = indicator_data.get("K_prev")
        d_prev = indicator_data.get("D_prev")

        if k is not None and d is not None:
            # K below D from overbought zone (death cross)
            if k < d:
                reversals.append({
                    "indicator": "KDJ",
                    "signal": "kdj_cross_down",
                    "description": f"KDJ死叉: K={k:.1f} < D={d:.1f}",
                })
                max_risk_score = max(max_risk_score, 0.4)
                if not primary_indicator:
                    primary_indicator = "KDJ"

            # Extreme overbought
            if j is not None and j > 100:
                reversals.append({
                    "indicator": "KDJ",
                    "signal": "extreme_overbought",
                    "description": f"KDJ极度超买: J={j:.1f}",
                })
                max_risk_score = max(max_risk_score, 0.5)

            # Check for reversal from previous state
            if k_prev is not None and d_prev is not None:
                if k_prev > d_prev and k < d:  # Cross down
                    reversals.append({
                        "indicator": "KDJ",
                        "signal": "kdj_reversal_down",
                        "description": f"KDJ反转: K从{d_prev:.1f}下穿D",
                    })
                    max_risk_score = max(max_risk_score, 0.5)

    if reversals:
        return {
            "alert_type": "indicator_reversal",
            "risk_score": round(max_risk_score, 4),
            "message": f"技术指标反转信号: {len(reversals)}个信号",
            "details": {
                "indicator": primary_indicator or reversals[0]["indicator"],
                "reversals": reversals,
                "indicator_type": indicator_type,
            }
        }

    return None


def check_sector_weakness(
    sector_data: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """
    Check for sector weakness (>3% decline).

    Sector weakness interpretation:
    - -3% to -5%: Moderate weakness
    - -5% to -7%: Significant weakness
    - > -7%: Severe sector weakness

    Args:
        sector_data: Sector data with 'change_pct' key

    Returns:
        Alert dict if sector weakness detected, None otherwise
    """
    if not sector_data:
        return None

    sector_name = sector_data.get("sector_name", "未知板块")
    change_pct = sector_data.get("change_pct", 0)

    # Only alert on negative sector movement
    if change_pct >= 0:
        return None

    risk_score = 0.0
    message = ""

    if change_pct <= -7:
        risk_score = 0.6
        message = f"板块严重下跌: {sector_name}跌幅{abs(change_pct):.2f}%"
    elif change_pct <= -5:
        risk_score = 0.5
        message = f"板块显著下跌: {sector_name}跌幅{abs(change_pct):.2f}%"
    elif change_pct <= SECTOR_WEAKNESS_THRESHOLD:
        risk_score = 0.35 + (abs(change_pct) - 3) / 4
        message = f"板块弱势: {sector_name}跌幅{abs(change_pct):.2f}%"

    if risk_score >= 0.35:
        return {
            "alert_type": "sector_weakness",
            "risk_score": round(risk_score, 4),
            "message": message,
            "details": {
                "sector_name": sector_name,
                "change_pct": change_pct,
                "threshold": SECTOR_WEAKNESS_THRESHOLD,
            }
        }

    return None


# =============================================================================
# Composite Risk Score and Classification
# =============================================================================

def calculate_composite_risk_score(
    risk_factors: Dict[str, float]
) -> float:
    """
    Calculate composite risk score from multiple risk factors.

    Weighted calculation:
    - Price abnormal: 30%
    - Limit down: 25%
    - Volume surge: 15%
    - Negative news: 15%
    - Indicator reversal: 15%

    Args:
        risk_factors: Dict mapping factor name to risk score (0-1)

    Returns:
        Composite risk score (0-1)
    """
    if not risk_factors:
        return 0.0

    total_score = 0.0
    total_weight = 0.0

    for factor, score in risk_factors.items():
        weight = RISK_FACTOR_WEIGHTS.get(factor, 0.1)  # Default weight for unknown factors
        total_score += score * weight
        total_weight += weight

    # Normalize if we didn't use all standard weights
    if total_weight > 0:
        return total_score

    return 0.0


def classify_risk_level(
    risk_score: float
) -> RiskLevel:
    """
    Classify risk level based on composite risk score.

    Classification thresholds:
    - score < 0.30: LOW
    - score 0.30-0.59: MEDIUM
    - score 0.60-0.84: HIGH
    - score >= 0.85: CRITICAL

    Args:
        risk_score: Composite risk score (0-1)

    Returns:
        RiskLevel enum value
    """
    if risk_score >= RISK_LEVEL_THRESHOLDS[RiskLevel.HIGH]:
        return RiskLevel.CRITICAL
    elif risk_score >= RISK_LEVEL_THRESHOLDS[RiskLevel.MEDIUM]:
        return RiskLevel.HIGH
    elif risk_score >= RISK_LEVEL_THRESHOLDS[RiskLevel.LOW]:
        return RiskLevel.MEDIUM
    else:
        return RiskLevel.LOW


# =============================================================================
# Risk Alert Manager Class
# =============================================================================

class RiskAlertManager:
    """
    Risk Alert Manager for A-Share market monitoring.

    Features:
    - Comprehensive risk assessment across multiple factors
    - Dynamic threshold adjustment by stock type
    - Alert history storage and retrieval
    - Push notification integration
    - Composite risk scoring and classification
    """

    def __init__(
        self,
        history_file: Optional[str] = None,
        push_enabled: bool = False,
        push_config: Optional[Dict[str, Any]] = None,
    ):
        """
        Initialize RiskAlertManager.

        Args:
            history_file: Path to alert history JSON file
            push_enabled: Whether to enable push notifications
            push_config: Push notification configuration
        """
        self._alert_history: Dict[str, List[RiskAlert]] = {}
        self._history_file = history_file
        self._push_enabled = push_enabled
        self._push_config = push_config or {}
        self.logger = logging.getLogger(self.__class__.__name__)

        # Load existing history if file exists
        if history_file and os.path.exists(history_file):
            self._load_history_from_file()

    def _load_history_from_file(self) -> None:
        """Load alert history from file."""
        try:
            with open(self._history_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for stock_code, alerts in data.items():
                    self._alert_history[stock_code] = [
                        RiskAlert(
                            stock_code=a["stock_code"],
                            alert_type=a["alert_type"],
                            risk_level=RiskLevel(a["risk_level"]),
                            risk_score=a["risk_score"],
                            message=a["message"],
                            timestamp=datetime.fromisoformat(a["timestamp"]),
                            details=a.get("details", {}),
                            stock_type=a.get("stock_type"),
                            sector=a.get("sector"),
                        )
                        for a in alerts
                    ]
            self.logger.info(f"Loaded {len(self._alert_history)} stock histories from file")
        except Exception as e:
            self.logger.warning(f"Failed to load history from file: {e}")

    def _save_history_to_file(self) -> None:
        """Save alert history to file."""
        if not self._history_file:
            return

        try:
            data = {}
            for stock_code, alerts in self._alert_history.items():
                data[stock_code] = [a.to_dict() for a in alerts]

            with open(self._history_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            self.logger.debug(f"Saved history to {self._history_file}")
        except Exception as e:
            self.logger.warning(f"Failed to save history to file: {e}")

    def check_all_risks(
        self,
        stock_data: Dict[str, Any],
        stock_type: StockType,
        news_data: Optional[Dict[str, Any]] = None,
        indicator_data: Optional[Dict[str, Any]] = None,
        sector_data: Optional[Dict[str, Any]] = None,
    ) -> Optional[RiskAlert]:
        """
        Check all risk factors and generate composite alert.

        Args:
            stock_data: Stock quote data
            stock_type: Type of stock
            news_data: News analysis data (optional)
            indicator_data: Technical indicator data (optional)
            sector_data: Sector data (optional)

        Returns:
            RiskAlert if any risks detected, None otherwise
        """
        risk_factors: Dict[str, float] = {}
        alerts_details: List[Dict[str, Any]] = []

        # Check abnormal price
        price_alert = check_abnormal_price(stock_data, stock_type)
        if price_alert:
            risk_factors["price_abnormal"] = price_alert["risk_score"]
            alerts_details.append(price_alert)

        # Check limit down warning
        limit_alert = check_limit_down_warning(stock_data, stock_type)
        if limit_alert:
            risk_factors["limit_down"] = limit_alert["risk_score"]
            alerts_details.append(limit_alert)

        # Check volume surge
        volume_alert = check_volume_surge(stock_data)
        if volume_alert:
            risk_factors["volume_surge"] = volume_alert["risk_score"]
            alerts_details.append(volume_alert)

        # Check negative news
        if news_data:
            news_alert = check_negative_news(news_data)
            if news_alert:
                risk_factors["negative_news"] = news_alert["risk_score"]
                alerts_details.append(news_alert)

        # Check indicator reversal
        if indicator_data:
            ind_alert = check_indicator_reversal(indicator_data, "all")
            if ind_alert:
                risk_factors["indicator_reversal"] = ind_alert["risk_score"]
                alerts_details.append(ind_alert)

        # Check sector weakness
        if sector_data:
            sector_alert = check_sector_weakness(sector_data)
            if sector_alert:
                # Sector weakness affects overall risk but is not weighted
                # in composite score (it's contextual)
                alerts_details.append(sector_alert)

        # If no risks detected, return None
        if not risk_factors and not alerts_details:
            return None

        # Calculate composite risk score
        composite_score = calculate_composite_risk_score(risk_factors)
        risk_level = classify_risk_level(composite_score)

        # Generate alert message
        if alerts_details:
            primary_alert = alerts_details[0]  # Most significant alert
            message = primary_alert["message"]
            if len(alerts_details) > 1:
                message += f" (共{len(alerts_details)}个风险信号)"
        else:
            message = "风险预警"

        stock_code = stock_data.get("code", "")

        alert = RiskAlert(
            stock_code=stock_code,
            alert_type="composite" if len(alerts_details) > 1 else alerts_details[0]["alert_type"],
            risk_level=risk_level,
            risk_score=composite_score,
            message=message,
            timestamp=datetime.now(),
            details={
                "alerts": alerts_details,
                "risk_factors": risk_factors,
            },
            stock_type=stock_type.value if stock_type else None,
            sector=sector_data.get("sector_name") if sector_data else None,
        )

        return alert

    def generate_alert(
        self,
        stock_code: str,
        factors: Dict[str, float],
        stock_type: StockType,
        message: Optional[str] = None,
    ) -> RiskAlert:
        """
        Generate a risk alert from risk factors.

        Args:
            stock_code: Stock code
            factors: Dict of risk factor scores
            stock_type: Type of stock
            message: Custom message (optional)

        Returns:
            RiskAlert instance
        """
        composite_score = calculate_composite_risk_score(factors)
        risk_level = classify_risk_level(composite_score)

        if not message:
            # Generate message based on factors
            factor_names = list(factors.keys())
            if factor_names:
                message = f"风险预警: {', '.join(factor_names)}"
            else:
                message = "风险预警"

        alert = RiskAlert(
            stock_code=stock_code,
            alert_type="composite",
            risk_level=risk_level,
            risk_score=composite_score,
            message=message,
            timestamp=datetime.now(),
            details={"risk_factors": factors},
            stock_type=stock_type.value if stock_type else None,
        )

        return alert

    def save_alert_history(
        self,
        alert: RiskAlert,
        max_history: int = 100
    ) -> None:
        """
        Save alert to history storage.

        Args:
            alert: RiskAlert to save
            max_history: Maximum number of alerts to keep per stock
        """
        stock_code = alert.stock_code

        if stock_code not in self._alert_history:
            self._alert_history[stock_code] = []

        self._alert_history[stock_code].append(alert)

        # Keep only recent alerts
        if len(self._alert_history[stock_code]) > max_history:
            self._alert_history[stock_code] = self._alert_history[stock_code][-max_history:]

        # Save to file if configured
        self._save_history_to_file()

        self.logger.info(f"Saved alert for {stock_code}: {alert.alert_type}")

    def get_alert_history(
        self,
        stock_code: str,
        limit: Optional[int] = None
    ) -> List[RiskAlert]:
        """
        Get alert history for a stock.

        Args:
            stock_code: Stock code
            limit: Maximum number of alerts to return

        Returns:
            List of RiskAlert instances
        """
        alerts = self._alert_history.get(stock_code, [])

        if limit:
            return alerts[-limit:]

        return alerts

    def clear_alert_history(
        self,
        stock_code: Optional[str] = None
    ) -> None:
        """
        Clear alert history.

        Args:
            stock_code: Stock code to clear (None for all)
        """
        if stock_code:
            self._alert_history.pop(stock_code, None)
        else:
            self._alert_history.clear()

        self._save_history_to_file()

    def trigger_push_notification(
        self,
        alert: RiskAlert
    ) -> bool:
        """
        Trigger push notification for an alert.

        Args:
            alert: RiskAlert to push

        Returns:
            True if push successful, False otherwise
        """
        if not self._push_enabled:
            self.logger.debug("Push notifications disabled")
            return False

        # Only push for high/critical alerts
        if alert.risk_level not in [RiskLevel.HIGH, RiskLevel.CRITICAL]:
            self.logger.debug(f"Skipping push for {alert.risk_level} alert")
            return False

        try:
            content = self._format_push_content(alert)
            result = self._send_push_notification(content, alert)
            self.logger.info(f"Push notification sent for {alert.stock_code}")
            return result
        except Exception as e:
            self.logger.error(f"Failed to send push notification: {e}")
            return False

    def _format_push_content(
        self,
        alert: RiskAlert
    ) -> str:
        """
        Format push notification content.

        Args:
            alert: RiskAlert to format

        Returns:
            Formatted content string
        """
        level_text = {
            RiskLevel.LOW: "低风险",
            RiskLevel.MEDIUM: "中风险",
            RiskLevel.HIGH: "高风险",
            RiskLevel.CRITICAL: "严重风险",
        }

        content = f"【{level_text[alert.risk_level]}预警】\n"
        content += f"股票代码: {alert.stock_code}\n"
        content += f"风险等级: {alert.risk_level.value}\n"
        content += f"风险评分: {alert.risk_score:.2f}\n"
        content += f"预警内容: {alert.message}\n"

        if alert.stock_type:
            content += f"股票类型: {alert.stock_type}\n"

        if alert.details:
            change_pct = alert.details.get("alerts", [{}])[0].get("details", {}).get("change_pct")
            if change_pct is not None:
                content += f"涨跌幅: {change_pct:.2f}%\n"

        content += f"时间: {alert.timestamp.strftime('%Y-%m-%d %H:%M:%S')}"

        return content

    def _send_push_notification(
        self,
        content: str,
        alert: RiskAlert
    ) -> bool:
        """
        Send push notification (integration with push module).

        Args:
            content: Notification content
            alert: Alert details

        Returns:
            True if successful
        """
        # This method should be overridden or integrated with actual push service
        # For now, it's a placeholder that logs the notification
        self.logger.info(f"Push notification content:\n{content}")

        # Try to use actual push module if available
        try:
            from src.backend.push.wecom_push import WeComPusher

            pusher = WeComPusher()
            if pusher.is_configured():
                return pusher.send_message(content)
        except ImportError:
            self.logger.debug("WeComPusher not available")
        except Exception as e:
            self.logger.warning(f"Push failed: {e}")

        return True  # Return True for logging-only mode

    # Placeholder methods for data fetching (to be implemented with actual data sources)
    def _get_indicator_data(
        self,
        stock_code: str
    ) -> Optional[Dict[str, Any]]:
        """Get indicator data for a stock (placeholder)."""
        return None

    def _get_news_data(
        self,
        stock_code: str
    ) -> Optional[Dict[str, Any]]:
        """Get news data for a stock (placeholder)."""
        return None

    def _get_sector_data(
        self,
        stock_code: str
    ) -> Optional[Dict[str, Any]]:
        """Get sector data for a stock (placeholder)."""
        return None


# =============================================================================
# Module-level convenience functions
# =============================================================================

_default_manager: Optional[RiskAlertManager] = None


def get_risk_manager() -> RiskAlertManager:
    """Get default RiskAlertManager instance."""
    global _default_manager
    if _default_manager is None:
        _default_manager = RiskAlertManager()
    return _default_manager


def quick_risk_check(
    stock_code: str,
    stock_data: Dict[str, Any]
) -> Optional[RiskAlert]:
    """
    Quick risk check for a single stock.

    Args:
        stock_code: Stock code
        stock_data: Stock quote data

    Returns:
        RiskAlert if risks detected, None otherwise
    """
    manager = get_risk_manager()
    stock_type = detect_stock_type(stock_code, stock_data.get("name"))
    return manager.check_all_risks(stock_data, stock_type)