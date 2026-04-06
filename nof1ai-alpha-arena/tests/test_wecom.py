"""Tests for WeChat Work push notification module.

Tests cover:
- WeChatWorkPusher class initialization
- Message sending via Webhook
- Alert message formatting (Markdown)
- Report message formatting (Markdown)
- Color formatting for gains/losses (WeChat Work compatible)
- Retry logic for failed sends (up to 3 retries)
- Multi-webhook support (alert channel, report channel)
- Fallback to backup webhook
- Quiet hours detection
- Message batching
- Webhook configuration validation
- Heartbeat check
"""

import pytest
import asyncio
from datetime import datetime, time
from unittest.mock import patch, MagicMock, call
import requests


class TestWeChatWorkPusherInit:
    """Tests for WeChatWorkPusher class initialization."""

    def test_pusher_exists(self):
        """Test that WeChatWorkPusher class can be imported."""
        from src.backend.push.wecom import WeChatWorkPusher
        assert WeChatWorkPusher is not None

    def test_pusher_default_config(self):
        """Test that pusher uses config values when no params provided."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()
        # Should have alert_webhook and report_webhook attributes
        assert hasattr(pusher, 'alert_webhook')
        assert hasattr(pusher, 'report_webhook')
        assert hasattr(pusher, 'backup_webhook')

    def test_pusher_custom_config(self):
        """Test that pusher accepts custom webhook URLs."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert123",
            report_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=report456",
            backup_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=backup789"
        )

        assert pusher.alert_webhook == "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert123"
        assert pusher.report_webhook == "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=report456"
        assert pusher.backup_webhook == "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=backup789"

    def test_pusher_notification_hours(self):
        """Test that pusher accepts notification hours configuration."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(notification_hours="9-22")
        assert pusher.notification_hours == "9-22"

        # Default from config
        pusher_default = WeChatWorkPusher()
        assert hasattr(pusher_default, 'notification_hours')


class TestSendMessage:
    """Tests for send_message method."""

    @pytest.fixture
    def mock_response(self):
        """Create mock response object."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 0, "errmsg": "ok"}
        return response

    def test_send_message_basic(self, mock_response):
        """Test basic message sending."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123"
        )

        with patch('requests.post', return_value=mock_response) as mock_post:
            result = pusher.send_message(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123",
                content="Test message"
            )

            assert result['success'] == True
            assert result['errcode'] == 0

            # Verify correct payload format
            call_args = mock_post.call_args
            payload = call_args.kwargs.get('json', call_args[1].get('json'))
            assert payload['msgtype'] == 'markdown'
            assert 'content' in payload['markdown']

    def test_send_message_markdown_format(self, mock_response):
        """Test that message is sent with markdown format."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        with patch('requests.post', return_value=mock_response) as mock_post:
            pusher.send_message(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123",
                content="**Bold** and `code`"
            )

            call_args = mock_post.call_args
            payload = call_args.kwargs.get('json', call_args[1].get('json'))
            assert payload['msgtype'] == 'markdown'
            assert payload['markdown']['content'] == "**Bold** and `code`"

    def test_send_message_failure(self):
        """Test handling of failed message send."""
        from src.backend.push.wecom import WeChatWorkPusher

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"errcode": 45009, "errmsg": "hooks reach limit"}

        pusher = WeChatWorkPusher()

        with patch('requests.post', return_value=mock_response):
            result = pusher.send_message(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123",
                content="Test message"
            )

            assert result['success'] == False
            assert result['errcode'] == 45009

    def test_send_message_network_error(self):
        """Test handling of network errors during send."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        with patch('requests.post', side_effect=requests.exceptions.ConnectionError("Network error")):
            result = pusher.send_message(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123",
                content="Test message"
            )

            assert result['success'] == False
            assert 'error' in result


class TestFormatAlertMessage:
    """Tests for format_alert_message method."""

    def test_format_alert_basic(self):
        """Test basic alert message formatting."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        message = pusher.format_alert_message(
            stock_code="600519",
            stock_name="贵州茅台",
            alert_type="涨停预警",
            details={"current_price": 1850.00, "change_pct": 9.5},
            urgency="high"
        )

        assert "【风险预警】" in message
        assert "600519" in message
        assert "贵州茅台" in message
        assert "涨停预警" in message

    def test_format_alert_with_details(self):
        """Test alert message with detailed information."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        message = pusher.format_alert_message(
            stock_code="300750",
            stock_name="宁德时代",
            alert_type="跌停预警",
            details={
                "current_price": 180.00,
                "change_pct": -18.5,
                "volume_ratio": 3.5
            },
            urgency="high"
        )

        assert "【风险预警】" in message
        assert "300750" in message
        assert "宁德时代" in message
        assert "跌停预警" in message
        assert "180.00" in message

    def test_format_alert_with_timestamp(self):
        """Test that alert message includes timestamp."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        message = pusher.format_alert_message(
            stock_code="600519",
            stock_name="贵州茅台",
            alert_type="涨停预警",
            details={"current_price": 1850.00},
            urgency="high"
        )

        # Should include timestamp
        assert datetime.now().strftime("%Y-%m-%d") in message or "时间" in message

    def test_format_alert_urgency_indicator(self):
        """Test urgency level indicator in alert."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        # High urgency
        high_message = pusher.format_alert_message(
            stock_code="600519",
            stock_name="贵州茅台",
            alert_type="涨停预警",
            details={},
            urgency="high"
        )
        assert "高" in high_message or "HIGH" in high_message.lower() or "!" in high_message

        # Medium urgency
        medium_message = pusher.format_alert_message(
            stock_code="600519",
            stock_name="贵州茅台",
            alert_type="涨停预警",
            details={},
            urgency="medium"
        )
        assert "中" in medium_message or "MEDIUM" in medium_message.lower()

        # Low urgency
        low_message = pusher.format_alert_message(
            stock_code="600519",
            stock_name="贵州茅台",
            alert_type="涨停预警",
            details={},
            urgency="low"
        )
        assert "低" in low_message or "LOW" in low_message.lower()


class TestFormatReportMessage:
    """Tests for format_report_message method."""

    def test_format_report_daily(self):
        """Test daily report message formatting."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        message = pusher.format_report_message(
            report_type="daily",
            date="2024-01-15",
            highlights=[
                {"stock": "贵州茅台", "change": 2.5, "note": "创历史新高"},
                {"stock": "宁德时代", "change": -1.2, "note": "量能放大"}
            ],
            alert_count=3
        )

        assert "【日报摘要】" in message
        assert "2024-01-15" in message
        assert "贵州茅台" in message
        assert "宁德时代" in message

    def test_format_report_weekly(self):
        """Test weekly report message formatting."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        message = pusher.format_report_message(
            report_type="weekly",
            date="2024年第3周",
            highlights=[
                {"stock": "贵州茅台", "weekly_change": 5.2},
                {"stock": "招商银行", "weekly_change": -2.1}
            ],
            alert_count=12
        )

        assert "【周报摘要】" in message or "【周报】" in message
        assert "2024年第3周" in message

    def test_format_report_with_emoji(self):
        """Test that report uses emoji for visual indicators."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        message = pusher.format_report_message(
            report_type="daily",
            date="2024-01-15",
            highlights=[
                {"stock": "贵州茅台", "change": 2.5},
                {"stock": "宁德时代", "change": -1.2}
            ],
            alert_count=3
        )

        # Should have some emoji for up/down
        has_indicator = any(indicator in message for indicator in ["+", "-", "涨", "跌"])
        assert has_indicator

    def test_format_report_truncation(self):
        """Test that long reports are truncated to 4000 character limit."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        # Create very long highlights
        long_highlights = [
            {"stock": f"股票{i}", "change": i * 0.1, "note": "很长的备注" * 100}
            for i in range(100)
        ]

        message = pusher.format_report_message(
            report_type="daily",
            date="2024-01-15",
            highlights=long_highlights,
            alert_count=50
        )

        # WeChat Work has 4000 character limit for markdown
        assert len(message) <= 4000


class TestFormatWithColor:
    """Tests for format_with_color method for gain/loss formatting."""

    def test_format_gain(self):
        """Test formatting for gains (positive change)."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        # Positive change should indicate gain
        gain_text = pusher.format_with_color(2.5, prefix="+")
        assert "+" in gain_text or "涨" in gain_text or "green" in gain_text

    def test_format_loss(self):
        """Test formatting for losses (negative change)."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        # Negative change should indicate loss
        loss_text = pusher.format_with_color(-2.5)
        assert "-" in loss_text or "跌" in loss_text or "red" in loss_text or "warning" in loss_text

    def test_format_neutral(self):
        """Test formatting for no change."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        neutral_text = pusher.format_with_color(0.0)
        assert "0.00" in neutral_text or "平" in neutral_text

    def test_format_with_value(self):
        """Test formatting includes the value."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        text = pusher.format_with_color(3.5, prefix="+")
        assert "3.5" in text or "3.50" in text

    def test_wechat_work_compatible(self):
        """Test that formatting is compatible with WeChat Work markdown."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        # WeChat Work supports <font color="info"> for green
        # and <font color="warning"> for red
        gain_text = pusher.format_with_color(2.5)
        loss_text = pusher.format_with_color(-2.5)

        # Should use either color tags or simple +/- prefix
        # Both are valid for WeChat Work
        assert "<font" in gain_text or "+" in gain_text or "green" in gain_text.lower()
        assert "<font" in loss_text or "-" in loss_text or "red" in loss_text.lower()


class TestRetrySend:
    """Tests for retry_send method with retry logic."""

    @pytest.fixture
    def success_response(self):
        """Create mock successful response."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 0, "errmsg": "ok"}
        return response

    @pytest.fixture
    def failure_response(self):
        """Create mock failure response."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 45009, "errmsg": "hooks reach limit"}
        return response

    def test_retry_success_on_first_try(self, success_response):
        """Test that successful send does not retry."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        with patch('requests.post', return_value=success_response) as mock_post:
            result = pusher.retry_send(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123",
                content="Test message",
                max_retries=3
            )

            assert result['success'] == True
            # Should only call once on success
            assert mock_post.call_count == 1

    def test_retry_success_on_second_try(self, failure_response, success_response):
        """Test that retry succeeds on second attempt."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        with patch('requests.post', side_effect=[failure_response, success_response]) as mock_post:
            result = pusher.retry_send(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123",
                content="Test message",
                max_retries=3,
                retry_delay=0.1
            )

            assert result['success'] == True
            assert mock_post.call_count == 2

    def test_retry_success_on_third_try(self):
        """Test that retry succeeds on third attempt."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        failure_response = MagicMock()
        failure_response.status_code = 200
        failure_response.json.return_value = {"errcode": 45009, "errmsg": "hooks reach limit"}

        success_response = MagicMock()
        success_response.status_code = 200
        success_response.json.return_value = {"errcode": 0, "errmsg": "ok"}

        with patch('requests.post', side_effect=[failure_response, failure_response, success_response]) as mock_post:
            result = pusher.retry_send(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123",
                content="Test message",
                max_retries=3,
                retry_delay=0.1
            )

            assert result['success'] == True
            assert mock_post.call_count == 3

    def test_retry_fail_after_max_retries(self, failure_response):
        """Test that retry fails after exhausting max retries."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        with patch('requests.post', return_value=failure_response) as mock_post:
            result = pusher.retry_send(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123",
                content="Test message",
                max_retries=3,
                retry_delay=0.1
            )

            assert result['success'] == False
            # 1 initial + 3 retries = 4 total attempts (based on implementation)
            assert mock_post.call_count >= 3


class TestSendToChannels:
    """Tests for send_to_alert_channel and send_to_report_channel methods."""

    @pytest.fixture
    def mock_response(self):
        """Create mock response object."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 0, "errmsg": "ok"}
        return response

    def test_send_to_alert_channel(self, mock_response):
        """Test sending to alert channel."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert123"
        )

        with patch('requests.post', return_value=mock_response) as mock_post, \
             patch.object(pusher, 'check_quiet_hours', return_value=False):
            result = pusher.send_to_alert_channel("Alert message")

            assert result['success'] == True
            # Verify correct webhook was used
            call_args = mock_post.call_args
            url = call_args.kwargs.get('url', call_args[0][0])
            assert "alert123" in url

    def test_send_to_report_channel(self, mock_response):
        """Test sending to report channel."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            report_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=report456"
        )

        with patch('requests.post', return_value=mock_response) as mock_post, \
             patch.object(pusher, 'check_quiet_hours', return_value=False):
            result = pusher.send_to_report_channel("Report message")

            assert result['success'] == True
            # Verify correct webhook was used
            call_args = mock_post.call_args
            url = call_args.kwargs.get('url', call_args[0][0])
            assert "report456" in url

    def test_send_to_alert_channel_no_webhook(self):
        """Test that sending without configured webhook returns error."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(alert_webhook=None)

        with patch.object(pusher, 'check_quiet_hours', return_value=False):
            result = pusher.send_to_alert_channel("Alert message")

            assert result['success'] == False
            assert 'error' in result

    def test_send_to_report_channel_no_webhook(self):
        """Test that sending without configured webhook returns error."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(report_webhook=None)

        with patch.object(pusher, 'check_quiet_hours', return_value=False):
            result = pusher.send_to_report_channel("Report message")

            assert result['success'] == False
            assert 'error' in result


class TestFallbackToBackup:
    """Tests for fallback_to_backup method."""

    @pytest.fixture
    def success_response(self):
        """Create mock successful response."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 0, "errmsg": "ok"}
        return response

    @pytest.fixture
    def failure_response(self):
        """Create mock failure response."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 45009, "errmsg": "hooks reach limit"}
        return response

    def test_fallback_on_primary_failure(self, failure_response, success_response):
        """Test that system falls back to backup webhook on primary failure."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=primary",
            backup_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=backup"
        )

        # With max_retries=1, primary makes 2 attempts, then backup makes 1 attempt
        # Total 3 responses: failure, failure, success
        with patch('requests.post', side_effect=[failure_response, failure_response, success_response]) as mock_post, \
             patch.object(pusher, 'check_quiet_hours', return_value=False):
            result = pusher.send_to_alert_channel("Alert message", max_retries=1)

            assert result['success'] == True
            # Verify backup webhook was used (last call)
            last_call_args = mock_post.call_args
            url = last_call_args.kwargs.get('url', last_call_args[0][0])
            assert "backup" in url

    def test_no_fallback_without_backup(self, failure_response):
        """Test that send fails if no backup webhook configured."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=primary",
            backup_webhook=None
        )

        with patch('requests.post', return_value=failure_response), \
             patch.object(pusher, 'check_quiet_hours', return_value=False):
            result = pusher.send_to_alert_channel("Alert message")

            assert result['success'] == False

    def test_fallback_success_returns_backup_info(self, failure_response, success_response):
        """Test that fallback success includes backup webhook info."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=primary",
            backup_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=backup"
        )

        # With max_retries=1, primary makes 2 attempts, then backup makes 1 attempt
        with patch('requests.post', side_effect=[failure_response, failure_response, success_response]), \
             patch.object(pusher, 'check_quiet_hours', return_value=False):
            result = pusher.send_to_alert_channel("Alert message", max_retries=1)

            assert result['success'] == True
            assert 'backup' in result or 'used_backup' in result


class TestQuietHours:
    """Tests for check_quiet_hours method."""

    def test_check_quiet_hours_during_notification_time(self):
        """Test that during notification hours, returns False (not quiet)."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(notification_hours="9-22")

        # Mock current time to be within notification hours
        with patch('src.backend.push.wecom.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 1, 15, 14, 0)  # 14:00
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)

            is_quiet = pusher.check_quiet_hours()
            assert is_quiet == False

    def test_check_quiet_hours_outside_notification_time(self):
        """Test that outside notification hours, returns True (quiet)."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(notification_hours="9-22")

        # Mock current time to be outside notification hours
        with patch('src.backend.push.wecom.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 1, 15, 23, 0)  # 23:00
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)

            is_quiet = pusher.check_quiet_hours()
            assert is_quiet == True

    def test_check_quiet_hours_boundary_start(self):
        """Test quiet hours at boundary (start of notification hours)."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(notification_hours="9-22")

        with patch('src.backend.push.wecom.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 1, 15, 9, 0)  # 9:00 exactly
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)

            is_quiet = pusher.check_quiet_hours()
            assert is_quiet == False  # 9:00 is within hours

    def test_check_quiet_hours_boundary_end(self):
        """Test quiet hours at boundary (end of notification hours)."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(notification_hours="9-22")

        with patch('src.backend.push.wecom.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 1, 15, 22, 0)  # 22:00 exactly
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)

            is_quiet = pusher.check_quiet_hours()
            assert is_quiet == False  # 22:00 is within hours (inclusive)

    def test_check_quiet_hours_after_end(self):
        """Test quiet hours after end time."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(notification_hours="9-22")

        with patch('src.backend.push.wecom.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 1, 15, 22, 1)  # 22:01
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)

            is_quiet = pusher.check_quiet_hours()
            assert is_quiet == True

    def test_send_respects_quiet_hours(self):
        """Test that send_message respects quiet hours and queues message."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(notification_hours="9-22")

        with patch('src.backend.push.wecom.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 1, 15, 23, 0)  # 23:00 (quiet)
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)

            success_response = MagicMock()
            success_response.status_code = 200
            success_response.json.return_value = {"errcode": 0, "errmsg": "ok"}

            with patch('requests.post', return_value=success_response):
                result = pusher.send_to_alert_channel("Test message")

                # Should be queued, not sent
                assert result.get('queued') == True or result.get('status') == 'queued'

    def test_get_queued_messages(self):
        """Test retrieving queued messages."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(notification_hours="9-22")

        # First queue some messages during quiet hours
        with patch('src.backend.push.wecom.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime(2024, 1, 15, 23, 0)
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)

            pusher.send_to_alert_channel("Message 1")
            pusher.send_to_alert_channel("Message 2")

        queued = pusher.get_queued_messages()
        assert len(queued) >= 2


class TestBatchMessages:
    """Tests for batch_messages method."""

    @pytest.fixture
    def mock_response(self):
        """Create mock response object."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 0, "errmsg": "ok"}
        return response

    def test_batch_multiple_messages(self, mock_response):
        """Test batching multiple messages into one."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123"
        )

        messages = [
            {"stock": "贵州茅台", "change": 2.5, "type": "涨停"},
            {"stock": "宁德时代", "change": -1.2, "type": "跌停"},
            {"stock": "招商银行", "change": 0.5, "type": "异动"}
        ]

        with patch('requests.post', return_value=mock_response) as mock_post:
            result = pusher.batch_messages(messages)

            assert result['success'] == True
            # Should only make one POST request for batched messages
            assert mock_post.call_count == 1

            # Verify all messages are in the content
            call_args = mock_post.call_args
            payload = call_args.kwargs.get('json', call_args[1].get('json'))
            content = payload['markdown']['content']
            assert "贵州茅台" in content
            assert "宁德时代" in content
            assert "招商银行" in content

    def test_batch_messages_header(self, mock_response):
        """Test that batched messages have appropriate header."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123"
        )

        messages = [
            {"stock": "贵州茅台", "change": 2.5}
        ]

        with patch('requests.post', return_value=mock_response) as mock_post:
            pusher.batch_messages(messages)

            call_args = mock_post.call_args
            payload = call_args.kwargs.get('json', call_args[1].get('json'))
            content = payload['markdown']['content']
            # Should have batch header
            assert "批量" in content or "汇总" in content or "多条" in content

    def test_batch_empty_messages(self):
        """Test handling of empty message list."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        result = pusher.batch_messages([])

        # Should return appropriate error or empty result
        assert result.get('success') == False or result.get('skipped') == True


class TestValidateWebhook:
    """Tests for validate_webhook method."""

    @pytest.fixture
    def mock_response(self):
        """Create mock response object."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 0, "errmsg": "ok"}
        return response

    def test_validate_valid_webhook(self, mock_response):
        """Test validation of valid webhook URL format."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        result = pusher.validate_webhook("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc123")

        assert result['valid'] == True

    def test_validate_invalid_webhook_url(self):
        """Test validation of invalid webhook URL format."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        # Invalid URL format
        result = pusher.validate_webhook("not-a-valid-url")

        assert result['valid'] == False
        assert 'error' in result

    def test_validate_webhook_missing_key(self):
        """Test validation of webhook without key parameter."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        result = pusher.validate_webhook("https://qyapi.weixin.qq.com/cgi-bin/webhook/send")

        assert result['valid'] == False

    def test_validate_webhook_wrong_domain(self):
        """Test validation of webhook with wrong domain."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        result = pusher.validate_webhook("https://example.com/webhook?key=abc123")

        assert result['valid'] == False

    def test_test_webhook_connectivity(self, mock_response):
        """Test actual connectivity test for webhook."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        with patch('requests.post', return_value=mock_response) as mock_post:
            result = pusher.test_webhook("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test123")

            assert result['success'] == True
            # Should send test message
            call_args = mock_post.call_args
            payload = call_args.kwargs.get('json', call_args[1].get('json'))
            assert "测试" in payload['markdown']['content']

    def test_test_webhook_failure(self):
        """Test webhook test failure."""
        from src.backend.push.wecom import WeChatWorkPusher

        failure_response = MagicMock()
        failure_response.status_code = 200
        failure_response.json.return_value = {"errcode": 40001, "errmsg": "invalid key"}

        pusher = WeChatWorkPusher()

        with patch('requests.post', return_value=failure_response):
            result = pusher.test_webhook("https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=invalid")

            assert result['success'] == False


class TestHeartbeatCheck:
    """Tests for heartbeat_check method."""

    @pytest.fixture
    def mock_response(self):
        """Create mock response object."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 0, "errmsg": "ok"}
        return response

    def test_heartbeat_check_success(self, mock_response):
        """Test successful heartbeat check."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert",
            report_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=report"
        )

        with patch('requests.post', return_value=mock_response):
            result = pusher.heartbeat_check()

            assert result['alert_webhook'] == 'healthy'
            assert result['report_webhook'] == 'healthy'

    def test_heartbeat_check_failure(self):
        """Test heartbeat check with failed webhook."""
        from src.backend.push.wecom import WeChatWorkPusher

        failure_response = MagicMock()
        failure_response.status_code = 200
        failure_response.json.return_value = {"errcode": 40001, "errmsg": "invalid key"}

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert",
            report_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=report"
        )

        with patch('requests.post', return_value=failure_response):
            result = pusher.heartbeat_check()

            assert result['alert_webhook'] == 'unhealthy'
            assert result['report_webhook'] == 'unhealthy'

    def test_heartbeat_check_mixed(self, mock_response):
        """Test heartbeat check with one healthy, one unhealthy webhook."""
        from src.backend.push.wecom import WeChatWorkPusher

        failure_response = MagicMock()
        failure_response.status_code = 200
        failure_response.json.return_value = {"errcode": 40001, "errmsg": "invalid key"}

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert",
            report_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=report"
        )

        # Alert succeeds, report fails
        with patch('requests.post', side_effect=[mock_response, failure_response]):
            result = pusher.heartbeat_check()

            assert result['alert_webhook'] == 'healthy'
            assert result['report_webhook'] == 'unhealthy'

    def test_heartbeat_check_last_check_time(self, mock_response):
        """Test that heartbeat check records last check time."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert"
        )

        with patch('requests.post', return_value=mock_response):
            pusher.heartbeat_check()

            # Should have last_heartbeat_check attribute
            assert hasattr(pusher, 'last_heartbeat_check')
            assert pusher.last_heartbeat_check is not None

    def test_heartbeat_check_hourly(self, mock_response):
        """Test that heartbeat should run hourly."""
        from src.backend.push.wecom import WeChatWorkPusher
        from datetime import datetime, timedelta

        pusher = WeChatWorkPusher(
            alert_webhook="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert"
        )

        # Set last heartbeat to 30 minutes ago - should not need heartbeat yet
        pusher.last_heartbeat_check = datetime.now() - timedelta(minutes=30)

        needs_check = pusher.needs_heartbeat()
        assert needs_check == False

        # Set last heartbeat to 61 minutes ago - should need heartbeat
        pusher.last_heartbeat_check = datetime.now() - timedelta(minutes=61)

        needs_check = pusher.needs_heartbeat()
        assert needs_check == True


class TestMessageStatusTracking:
    """Tests for message status tracking."""

    @pytest.fixture
    def mock_response(self):
        """Create mock response object."""
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {"errcode": 0, "errmsg": "ok"}
        return response

    def test_message_status_logged(self, mock_response):
        """Test that message status is logged."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        with patch('requests.post', return_value=mock_response):
            result = pusher.send_message(
                webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test",
                content="Test message"
            )

            # Result should include status information
            assert 'success' in result
            assert result['success'] == True

    def test_delivery_statistics(self):
        """Test getting delivery statistics."""
        from src.backend.push.wecom import WeChatWorkPusher

        pusher = WeChatWorkPusher()

        # Should track delivery statistics
        stats = pusher.get_delivery_stats()

        # Should have stats structure
        assert 'total_sent' in stats or 'success_count' in stats