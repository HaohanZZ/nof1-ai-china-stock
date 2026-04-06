"""WeChat Work (企业微信) push notification module.

This module provides functionality for sending push notifications
to WeChat Work via Webhook robots.

Features:
- Message sending via Webhook
- Alert message formatting (Markdown)
- Report message formatting (Markdown)
- Color formatting for gains/losses (WeChat Work compatible)
- Retry logic for failed sends (up to 3 retries)
- Multi-webhook support (alert channel, report channel)
- Fallback to backup webhook
- Quiet hours detection and message queuing
- Message batching
- Webhook configuration validation
- Heartbeat check (hourly)
"""

import logging
import re
import requests
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

# Import configuration
from src.backend.config_loader import CONFIG

logger = logging.getLogger(__name__)


# WeChat Work supported colors for markdown
WECOM_COLORS = {
    "green": "info",       # Green for gains
    "red": "warning",      # Red for losses
    "blue": "comment",     # Blue for neutral
}


@dataclass
class QueuedMessage:
    """Message queued during quiet hours."""
    content: str
    channel: str  # 'alert' or 'report'
    timestamp: datetime = field(default_factory=datetime.now)
    urgency: str = "medium"


@dataclass
class DeliveryStats:
    """Statistics for message delivery."""
    total_sent: int = 0
    success_count: int = 0
    failure_count: int = 0
    queued_count: int = 0
    last_successful_send: Optional[datetime] = None


class WeChatWorkPusher:
    """Push notifications to WeChat Work via Webhook.

    Attributes:
        alert_webhook: Webhook URL for alert channel
        report_webhook: Webhook URL for report channel
        backup_webhook: Backup webhook URL for fallback
        notification_hours: Hours when notifications are allowed (e.g., "9-22")
        max_retries: Maximum retry attempts on failure
        retry_delay: Delay between retries in seconds
    """

    # WeChat Work Webhook URL pattern
    WEBHOOK_PATTERN = r"^https://qyapi\.weixin\.qq\.com/cgi-bin/webhook/send\?key=[a-zA-Z0-9]+$"

    def __init__(
        self,
        alert_webhook: Optional[str] = None,
        report_webhook: Optional[str] = None,
        backup_webhook: Optional[str] = None,
        notification_hours: Optional[str] = None,
        max_retries: int = 3,
        retry_delay: float = 1.0
    ):
        """Initialize WeChat Work pusher.

        Args:
            alert_webhook: Webhook URL for alert channel (uses CONFIG if None)
            report_webhook: Webhook URL for report channel (uses CONFIG if None)
            backup_webhook: Backup webhook URL (uses CONFIG if None)
            notification_hours: Allowed notification hours (uses CONFIG if None)
            max_retries: Maximum retry attempts
            retry_delay: Delay between retries in seconds
        """
        # Use config values as defaults
        self.alert_webhook = alert_webhook or CONFIG.get("wecom_alert_webhook")
        self.report_webhook = report_webhook or CONFIG.get("wecom_report_webhook")
        self.backup_webhook = backup_webhook or CONFIG.get("wecom_backup_webhook")
        self.notification_hours = notification_hours or CONFIG.get("notification_hours", "9-22")

        self.max_retries = max_retries
        self.retry_delay = retry_delay

        # Internal state
        self._queued_messages: List[QueuedMessage] = []
        self._delivery_stats = DeliveryStats()
        self.last_heartbeat_check: Optional[datetime] = None
        self._heartbeat_results: Dict[str, str] = {}

    def send_message(
        self,
        webhook_url: str,
        content: str,
        msgtype: str = "markdown"
    ) -> Dict[str, Any]:
        """Send a message to WeChat Work Webhook.

        Args:
            webhook_url: The webhook URL to send to
            content: The message content (markdown format)
            msgtype: Message type (default: markdown)

        Returns:
            Dict with success status, errcode, and optional error message
        """
        if not webhook_url:
            return {
                "success": False,
                "error": "No webhook URL provided"
            }

        payload = {
            "msgtype": msgtype,
            msgtype: {"content": content}
        }

        try:
            response = requests.post(
                webhook_url,
                json=payload,
                timeout=10
            )
            response_data = response.json()

            errcode = response_data.get("errcode", -1)
            errmsg = response_data.get("errmsg", "unknown")

            if errcode == 0:
                self._delivery_stats.success_count += 1
                self._delivery_stats.total_sent += 1
                self._delivery_stats.last_successful_send = datetime.now()
                logger.info(f"Message sent successfully to webhook")
                return {
                    "success": True,
                    "errcode": errcode,
                    "errmsg": errmsg
                }
            else:
                self._delivery_stats.failure_count += 1
                self._delivery_stats.total_sent += 1
                logger.warning(f"Message send failed: errcode={errcode}, errmsg={errmsg}")
                return {
                    "success": False,
                    "errcode": errcode,
                    "errmsg": errmsg
                }

        except requests.exceptions.ConnectionError as e:
            self._delivery_stats.failure_count += 1
            self._delivery_stats.total_sent += 1
            logger.error(f"Network error sending message: {e}")
            return {
                "success": False,
                "error": f"Connection error: {str(e)}"
            }
        except requests.exceptions.Timeout as e:
            self._delivery_stats.failure_count += 1
            self._delivery_stats.total_sent += 1
            logger.error(f"Timeout sending message: {e}")
            return {
                "success": False,
                "error": f"Timeout: {str(e)}"
            }
        except Exception as e:
            self._delivery_stats.failure_count += 1
            self._delivery_stats.total_sent += 1
            logger.error(f"Unexpected error sending message: {e}")
            return {
                "success": False,
                "error": f"Unexpected error: {str(e)}"
            }

    def retry_send(
        self,
        webhook_url: str,
        content: str,
        max_retries: Optional[int] = None,
        retry_delay: Optional[float] = None
    ) -> Dict[str, Any]:
        """Send message with retry logic on failure.

        Args:
            webhook_url: The webhook URL to send to
            content: The message content
            max_retries: Maximum retries (uses self.max_retries if None)
            retry_delay: Delay between retries (uses self.retry_delay if None)

        Returns:
            Dict with success status and retry information
        """
        retries = max_retries or self.max_retries
        delay = retry_delay or self.retry_delay

        for attempt in range(retries + 1):
            result = self.send_message(webhook_url, content)

            if result["success"]:
                if attempt > 0:
                    result["retries"] = attempt
                return result

            # Don't retry on last attempt
            if attempt < retries:
                logger.info(f"Retrying after failure (attempt {attempt + 1}/{retries})")
                import time
                time.sleep(delay)

        return {
            "success": False,
            "error": result.get("error", "Max retries exceeded"),
            "retries": retries
        }

    def send_to_alert_channel(
        self,
        content: str,
        urgency: str = "medium",
        max_retries: Optional[int] = None
    ) -> Dict[str, Any]:
        """Send message to alert channel webhook.

        Args:
            content: The message content
            urgency: Message urgency level (low/medium/high)

        Returns:
            Dict with success status
        """
        # Check quiet hours first (unless high urgency)
        if urgency != "high" and self.check_quiet_hours():
            self._queue_message(content, "alert", urgency)
            return {
                "success": False,
                "queued": True,
                "status": "queued",
                "reason": "Quiet hours"
            }

        if not self.alert_webhook:
            return {
                "success": False,
                "error": "No alert webhook configured"
            }

        # Try primary webhook with retries
        result = self.retry_send(self.alert_webhook, content, max_retries=max_retries)

        # Fallback to backup if primary fails after all retries
        if not result["success"] and self.backup_webhook:
            logger.info("Falling back to backup webhook")
            backup_result = self.retry_send(self.backup_webhook, content, max_retries=max_retries)
            if backup_result["success"]:
                backup_result["used_backup"] = True
                backup_result["backup"] = True
                return backup_result
            # Return combined result showing both attempts
            result["attempted_backup"] = True

        return result

    def send_to_report_channel(
        self,
        content: str
    ) -> Dict[str, Any]:
        """Send message to report channel webhook.

        Args:
            content: The message content

        Returns:
            Dict with success status
        """
        # Check quiet hours
        if self.check_quiet_hours():
            self._queue_message(content, "report", "low")
            return {
                "success": False,
                "queued": True,
                "status": "queued",
                "reason": "Quiet hours"
            }

        if not self.report_webhook:
            return {
                "success": False,
                "error": "No report webhook configured"
            }

        # Try primary webhook
        result = self.retry_send(self.report_webhook, content)

        # Fallback to backup if primary fails
        if not result["success"] and self.backup_webhook:
            logger.info("Falling back to backup webhook for report")
            backup_result = self.retry_send(self.backup_webhook, content)
            if backup_result["success"]:
                backup_result["used_backup"] = True
                return backup_result

        return result

    def _queue_message(
        self,
        content: str,
        channel: str,
        urgency: str = "medium"
    ) -> None:
        """Queue a message for later delivery.

        Args:
            content: Message content
            channel: Target channel ('alert' or 'report')
            urgency: Message urgency
        """
        queued_msg = QueuedMessage(
            content=content,
            channel=channel,
            timestamp=datetime.now(),
            urgency=urgency
        )
        self._queued_messages.append(queued_msg)
        self._delivery_stats.queued_count += 1
        logger.info(f"Message queued for {channel} channel during quiet hours")

    def get_queued_messages(self) -> List[Dict[str, Any]]:
        """Get all queued messages.

        Returns:
            List of queued messages with metadata
        """
        return [
            {
                "content": msg.content,
                "channel": msg.channel,
                "timestamp": msg.timestamp.isoformat(),
                "urgency": msg.urgency
            }
            for msg in self._queued_messages
        ]

    def clear_queued_messages(self) -> int:
        """Clear all queued messages.

        Returns:
            Number of messages cleared
        """
        count = len(self._queued_messages)
        self._queued_messages.clear()
        return count

    def check_quiet_hours(self) -> bool:
        """Check if current time is within quiet hours.

        Returns:
            True if current time is outside notification hours (quiet),
            False if within notification hours
        """
        now = datetime.now()
        current_hour = now.hour
        current_minute = now.minute

        # Parse notification hours (format: "9-22" or "start-end")
        try:
            parts = self.notification_hours.split("-")
            start_hour = int(parts[0])
            end_hour = int(parts[1])

            # Handle overnight range (e.g., "22-6")
            if start_hour > end_hour:
                # Quiet hours are between end and start
                # e.g., 22-6 means quiet from 22:00-6:00
                if current_hour >= end_hour and current_hour < start_hour:
                    # At end hour boundary, check minutes
                    if current_hour == end_hour:
                        return True  # At or past end hour boundary (quiet starts)
                    return True
                return False
            else:
                # Quiet hours are outside start-end range
                # e.g., 9-22 means notifications from 9:00-22:00
                if current_hour < start_hour or current_hour > end_hour:
                    return True  # Before start or after end hour
                # At the exact end hour boundary
                if current_hour == end_hour and current_minute > 0:
                    return True  # After 22:00 (e.g., 22:01) is quiet
                return False  # Within notification hours

        except (ValueError, IndexError):
            # Default: assume 9-22 if parsing fails
            logger.warning(f"Invalid notification_hours format: {self.notification_hours}")
            return current_hour < 9 or current_hour > 22

    def format_alert_message(
        self,
        stock_code: str,
        stock_name: str,
        alert_type: str,
        details: Dict[str, Any],
        urgency: str = "medium"
    ) -> str:
        """Format an alert message for WeChat Work.

        Args:
            stock_code: Stock code (e.g., "600519")
            stock_name: Stock name (e.g., "贵州茅台")
            alert_type: Type of alert (e.g., "涨停预警", "跌停预警")
            details: Alert details (price, change_pct, etc.)
            urgency: Urgency level (low/medium/high)

        Returns:
            Formatted markdown message
        """
        # Header with urgency indicator
        urgency_text = {
            "high": "【高风险】",
            "medium": "【中风险】",
            "low": "【低风险】"
        }.get(urgency, "")

        lines = [
            f"**【风险预警】** {urgency_text}",
            f"",
            f"> **{stock_name}** ({stock_code})",
            f"> 预警类型: **{alert_type}**",
            f""
        ]

        # Add details
        if details:
            lines.append("**详细信息:**")

            # Price and change
            if "current_price" in details:
                price = details["current_price"]
                lines.append(f"- 当前价格: {price:.2f} 元")

            if "change_pct" in details:
                change = details["change_pct"]
                change_text = self.format_with_color(change)
                lines.append(f"- 涨跌幅: {change_text}")

            if "volume_ratio" in details:
                vr = details["volume_ratio"]
                lines.append(f"- 量比: {vr:.2f}")

            # Add any other details
            for key, value in details.items():
                if key not in ["current_price", "change_pct", "volume_ratio"]:
                    lines.append(f"- {key}: {value}")

        # Timestamp
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        lines.append(f"")
        lines.append(f"时间: {timestamp}")

        return "\n".join(lines)

    def format_report_message(
        self,
        report_type: str,
        date: str,
        highlights: List[Dict[str, Any]],
        alert_count: int = 0,
        max_length: int = 4000
    ) -> str:
        """Format a report message for WeChat Work.

        Args:
            report_type: Type of report ("daily" or "weekly")
            date: Date string for report
            highlights: List of highlight items with stock info
            alert_count: Number of alerts generated
            max_length: Maximum message length (WeChat Work limit is 4000)

        Returns:
            Formatted markdown message (truncated if exceeds max_length)
        """
        # Header based on report type
        header = {
            "daily": "**【日报摘要】**",
            "weekly": "**【周报摘要】**"
        }.get(report_type, "**【报告】**")

        lines = [
            header,
            f"",
            f"> 日期: {date}",
            f"> 预警数: {alert_count}",
            f"",
            f"**重点关注:**",
            f""
        ]

        # Add highlights
        for highlight in highlights[:20]:  # Limit to 20 items
            stock = highlight.get("stock", "未知")
            change = highlight.get("change", highlight.get("weekly_change", 0))
            note = highlight.get("note", "")

            change_text = self.format_with_color(change)

            if note:
                lines.append(f"- {stock}: {change_text} ({note})")
            else:
                lines.append(f"- {stock}: {change_text}")

        # Build message and truncate if needed
        message = "\n".join(lines)

        if len(message) > max_length:
            # Truncate with indicator
            message = message[:max_length - 50]
            message += "\n\n... (内容过长已截断)"

        return message

    def format_with_color(
        self,
        value: float,
        prefix: str = ""
    ) -> str:
        """Format a value with color indicator for WeChat Work.

        WeChat Work supports <font color="info"> for green (gains)
        and <font color="warning"> for red (losses).

        Args:
            value: The numeric value (e.g., change percentage)
            prefix: Optional prefix for positive values

        Returns:
            Formatted string with color or +/- indicator
        """
        if value > 0:
            # Gain - green/info color
            sign = prefix or "+"
            return f'<font color="info">{sign}{abs(value):.2f}%</font>'
        elif value < 0:
            # Loss - red/warning color
            return f'<font color="warning">-{abs(value):.2f}%</font>'
        else:
            # Neutral - no color
            return f'{value:.2f}%'

    def batch_messages(
        self,
        messages: List[Dict[str, Any]],
        channel: str = "alert"
    ) -> Dict[str, Any]:
        """Batch multiple messages into a single notification.

        Args:
            messages: List of message dicts with stock, change, type info
            channel: Target channel ('alert' or 'report')

        Returns:
            Dict with success status
        """
        if not messages:
            return {
                "success": False,
                "skipped": True,
                "reason": "No messages to batch"
            }

        # Build batched message content
        lines = [
            "**【批量预警汇总】**",
            f"",
            f"> 共 {len(messages)} 条预警",
            f""
        ]

        for msg in messages:
            stock = msg.get("stock", "未知")
            change = msg.get("change", 0)
            alert_type = msg.get("type", "异动")

            change_text = self.format_with_color(change)
            lines.append(f"- **{stock}**: {change_text} ({alert_type})")

        content = "\n".join(lines)

        # Send to appropriate channel
        if channel == "alert" and self.alert_webhook:
            return self.send_message(self.alert_webhook, content)
        elif channel == "report" and self.report_webhook:
            return self.send_message(self.report_webhook, content)
        else:
            # Use alert webhook as default
            webhook = self.alert_webhook or self.report_webhook
            if webhook:
                return self.send_message(webhook, content)
            return {
                "success": False,
                "error": "No webhook configured"
            }

    def validate_webhook(self, webhook_url: str) -> Dict[str, Any]:
        """Validate webhook URL format.

        Args:
            webhook_url: The webhook URL to validate

        Returns:
            Dict with valid status and optional error
        """
        if not webhook_url:
            return {
                "valid": False,
                "error": "Empty webhook URL"
            }

        # Check URL format using regex
        if re.match(self.WEBHOOK_PATTERN, webhook_url):
            return {
                "valid": True
            }
        else:
            # Provide specific error messages
            if not webhook_url.startswith("https://"):
                return {
                    "valid": False,
                    "error": "Webhook URL must use HTTPS"
                }

            if "qyapi.weixin.qq.com" not in webhook_url:
                return {
                    "valid": False,
                    "error": "Webhook URL must be from qyapi.weixin.qq.com"
                }

            if "key=" not in webhook_url:
                return {
                    "valid": False,
                    "error": "Webhook URL must include key parameter"
                }

            return {
                "valid": False,
                "error": "Invalid webhook URL format"
            }

    def test_webhook(self, webhook_url: str) -> Dict[str, Any]:
        """Test webhook connectivity by sending a test message.

        Args:
            webhook_url: The webhook URL to test

        Returns:
            Dict with success status
        """
        # First validate format
        validation = self.validate_webhook(webhook_url)
        if not validation["valid"]:
            return {
                "success": False,
                "error": validation.get("error", "Invalid webhook URL")
            }

        # Send test message
        test_content = "【测试消息】企业微信推送测试成功"

        result = self.send_message(webhook_url, test_content)

        if result["success"]:
            return {
                "success": True,
                "message": "Test message sent successfully"
            }
        else:
            return {
                "success": False,
                "error": result.get("errmsg", result.get("error", "Test failed"))
            }

    def heartbeat_check(self) -> Dict[str, str]:
        """Perform heartbeat check on all configured webhooks.

        This should be run hourly to verify webhook health.

        Returns:
            Dict mapping webhook types to health status ('healthy' or 'unhealthy')
        """
        results = {}

        # Test alert webhook
        if self.alert_webhook:
            test_result = self._test_webhook_health(self.alert_webhook)
            results["alert_webhook"] = test_result
        else:
            results["alert_webhook"] = "not_configured"

        # Test report webhook
        if self.report_webhook:
            test_result = self._test_webhook_health(self.report_webhook)
            results["report_webhook"] = test_result
        else:
            results["report_webhook"] = "not_configured"

        # Test backup webhook
        if self.backup_webhook:
            test_result = self._test_webhook_health(self.backup_webhook)
            results["backup_webhook"] = test_result
        else:
            results["backup_webhook"] = "not_configured"

        # Record check time
        self.last_heartbeat_check = datetime.now()
        self._heartbeat_results = results

        logger.info(f"Heartbeat check completed: {results}")

        return results

    def _test_webhook_health(self, webhook_url: str) -> str:
        """Test a single webhook's health.

        Args:
            webhook_url: The webhook URL to test

        Returns:
            'healthy' or 'unhealthy'
        """
        # Send minimal test message
        test_payload = {
            "msgtype": "text",
            "text": {"content": "[heartbeat]"}
        }

        try:
            response = requests.post(
                webhook_url,
                json=test_payload,
                timeout=5
            )
            data = response.json()

            if data.get("errcode") == 0:
                return "healthy"
            else:
                logger.warning(f"Webhook health check failed: {data}")
                return "unhealthy"

        except Exception as e:
            logger.error(f"Webhook health check error: {e}")
            return "unhealthy"

    def needs_heartbeat(self) -> bool:
        """Check if heartbeat is needed (should run hourly).

        Returns:
            True if heartbeat should be performed
        """
        if self.last_heartbeat_check is None:
            return True

        elapsed = datetime.now() - self.last_heartbeat_check
        return elapsed >= timedelta(hours=1)

    def get_delivery_stats(self) -> Dict[str, Any]:
        """Get message delivery statistics.

        Returns:
            Dict with delivery stats
        """
        success_rate = 0.0
        if self._delivery_stats.total_sent > 0:
            success_rate = (
                self._delivery_stats.success_count /
                self._delivery_stats.total_sent * 100
            )

        return {
            "total_sent": self._delivery_stats.total_sent,
            "success_count": self._delivery_stats.success_count,
            "failure_count": self._delivery_stats.failure_count,
            "queued_count": self._delivery_stats.queued_count,
            "success_rate": round(success_rate, 2),
            "last_successful_send": (
                self._delivery_stats.last_successful_send.isoformat()
                if self._delivery_stats.last_successful_send else None
            )
        }

    def send_queued_messages(self) -> Dict[str, Any]:
        """Send all queued messages (called when exiting quiet hours).

        Returns:
            Dict with results for each channel
        """
        results = {
            "alert": {"sent": 0, "failed": 0},
            "report": {"sent": 0, "failed": 0}
        }

        messages_to_send = self._queued_messages.copy()
        self._queued_messages.clear()

        for msg in messages_to_send:
            if msg.channel == "alert":
                result = self.send_to_alert_channel(msg.content, msg.urgency)
                if result.get("success"):
                    results["alert"]["sent"] += 1
                else:
                    results["alert"]["failed"] += 1
            else:
                result = self.send_to_report_channel(msg.content)
                if result.get("success"):
                    results["report"]["sent"] += 1
                else:
                    results["report"]["failed"] += 1

        return results


# Module-level convenience functions
def send_wecom_message(webhook_url: str, content: str) -> Dict[str, Any]:
    """Convenience function to send a single WeChat Work message.

    Args:
        webhook_url: The webhook URL
        content: The message content

    Returns:
        Dict with success status
    """
    pusher = WeChatWorkPusher()
    return pusher.send_message(webhook_url, content)


def format_alert(
    stock_code: str,
    stock_name: str,
    alert_type: str,
    details: Dict[str, Any],
    urgency: str = "medium"
) -> str:
    """Convenience function to format an alert message.

    Args:
        stock_code: Stock code
        stock_name: Stock name
        alert_type: Type of alert
        details: Alert details
        urgency: Urgency level

    Returns:
        Formatted markdown message
    """
    pusher = WeChatWorkPusher()
    return pusher.format_alert_message(
        stock_code, stock_name, alert_type, details, urgency
    )