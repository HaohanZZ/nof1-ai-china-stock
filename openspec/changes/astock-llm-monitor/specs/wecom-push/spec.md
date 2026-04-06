## ADDED Requirements

### Requirement: System sends messages via WeChat Work Webhook
The system SHALL send push notifications to WeChat Work (企业微信) using configured Webhook URL.

#### Scenario: Send markdown message
- **WHEN** system has alert or report content to push
- **THEN** system sends POST request to WeChat Work Webhook with markdown msgtype

#### Scenario: Handle successful send
- **WHEN** WeChat Work API returns success (errcode=0)
- **THEN** system logs successful push and updates message status

#### Scenario: Handle send failure
- **WHEN** WeChat Work API returns error (errcode!=0)
- **THEN** system logs error, retries up to 3 times, and falls back to alternative webhook if configured

### Requirement: System supports multiple Webhook channels
The system SHALL support configuration of multiple WeChat Work Webhooks for different message types.

#### Scenario: Configure separate webhooks
- **WHEN** user configures webhook_alert and webhook_report separately
- **THEN** system sends alerts to webhook_alert URL and reports to webhook_report URL

#### Scenario: Fallback to backup webhook
- **WHEN** primary webhook fails after retries
- **THEN** system attempts backup webhook URL if configured

### Requirement: System formats messages for readability
The system SHALL format push messages with proper structure and visual cues.

#### Scenario: Format alert message
- **WHEN** sending risk alert
- **THEN** message includes: **【风险预警】** header, stock name/code, alert type, details, timestamp, urgency indicator

#### Scenario: Format report summary
- **WHEN** sending daily report summary
- **THEN** message includes: **【日报摘要】** header, date, key highlights with emojis (📈📉), top stocks, alert count

#### Scenario: Use color indicators
- **WHEN** stock price change is positive
- **THEN** message uses <font color="info">green</font> or + prefix for gains

#### Scenario: Use color indicators for losses
- **WHEN** stock price change is negative
- **THEN** message uses <font color="warning">red</font> or - prefix for losses

### Requirement: System respects message rate limits
The system SHALL avoid excessive push frequency to prevent user annoyance.

#### Scenario: Batch medium-priority alerts
- **WHEN** multiple medium-priority alerts occur within 5 minutes
- **THEN** system batches them into single notification message

#### Scenario: Respect quiet hours
- **WHEN** current time is outside configured notification_hours (e.g., 9:00-21:00)
- **THEN** system queues messages and sends at next allowed time

### Requirement: System tracks message delivery status
The system SHALL track whether messages were successfully delivered.

#### Scenario: Log message status
- **WHEN** message is sent
- **THEN** system logs message_id, content_preview, webhook_used, send_time, status (success/failed/queued)

#### Scenario: Report delivery statistics
- **WHEN** user requests push statistics
- **THEN** system returns success_rate, failure_count, last_successful_send

### Requirement: System validates Webhook configuration
The system SHALL validate Webhook URL format before attempting to send.

#### Scenario: Validate webhook URL
- **WHEN** user configures new webhook URL
- **THEN** system validates URL format (https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=KEY) and tests connectivity

#### Scenario: Test webhook on configuration
- **WHEN** user clicks "Test Webhook" button
- **THEN** system sends test message "【测试消息】企业微信推送测试成功" and reports result

### Requirement: System supports message preview
The system SHALL allow preview of formatted messages before sending.

#### Scenario: Preview message in GUI
- **WHEN** user clicks "Preview" button before sending report
- **THEN** system displays formatted message preview in GUI without actually sending