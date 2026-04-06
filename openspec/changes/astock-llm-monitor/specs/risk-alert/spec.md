## ADDED Requirements

### Requirement: System dynamically adjusts alert thresholds by stock type
The system SHALL dynamically adjust price movement alert thresholds based on stock type (main board, GEM, STAR, BSE, ST stocks) to avoid false positives and missed alerts.

#### Scenario: Adjust threshold for GEM stock
- **WHEN** stock "300750" (宁德时代, GEM stock) price approaches -18%
- **THEN** system triggers "跌停预警" alert (GEM limit is ±20%)

#### Scenario: Adjust threshold for ST stock
- **WHEN** stock "ST某某" price approaches -4.5%
- **THEN** system triggers "跌停预警" alert (ST limit is ±5%)

#### Scenario: Adjust threshold for new stock
- **WHEN** newly listed stock (within 5 trading days) has no limit
- **THEN** system uses abnormal movement threshold of ±15% instead of limit-based alert

### Requirement: System monitors abnormal price movements
The system SHALL detect and alert on abnormal price movements including sudden spikes or drops.

#### Scenario: Detect sudden price drop
- **WHEN** stock price drops more than 5% within 15 minutes during trading hours
- **THEN** system triggers "异常下跌" alert with stock_code, current_price, drop_pct, timestamp

#### Scenario: Detect approaching limit down
- **WHEN** stock price approaches -9% (close to -10% limit down)
- **THEN** system triggers "跌停预警" alert with urgency_level "high"

#### Scenario: Detect approaching limit up
- **WHEN** stock price approaches +9% (close to +10% limit up)
- **THEN** system triggers "涨停预警" alert (informational, not risk)

### Requirement: System monitors volume anomalies
The system SHALL detect unusual volume surges or drops that may indicate significant market activity.

#### Scenario: Detect volume surge
- **WHEN** current volume exceeds 3x the 20-day average volume
- **THEN** system triggers "量能异动" alert with volume_ratio, potential_reason

#### Scenario: Detect sudden volume drop
- **WHEN** volume drops to less than 0.3x of recent average during active trading
- **THEN** system triggers "量能萎缩" alert

### Requirement: System monitors negative news alerts
The system SHALL trigger alerts when significant negative news is detected by news-analysis module.

#### Scenario: Alert on negative news
- **WHEN** news-analysis module identifies high-impact negative news
- **THEN** system triggers "利空消息" alert with news_title, sentiment, impact_level

#### Scenario: Alert on important announcement
- **WHEN** company publishes major negative announcement (e.g., performance warning, regulatory action)
- **THEN** system triggers "重要公告" alert immediately

### Requirement: System monitors indicator reversal signals
The system SHALL alert when technical indicators show reversal or warning signals.

#### Scenario: Alert on MACD death cross
- **WHEN** MACD line crosses below Signal line from above
- **THEN** system triggers "MACD死叉" alert as potential trend reversal warning

#### Scenario: Alert on RSI overbought reversal
- **WHEN** RSI was above 70 and now drops below 70
- **THEN** system triggers "RSI超买回落" alert

#### Scenario: Alert on BOLL breakout
- **WHEN** price breaks below lower Bollinger Band
- **THEN** system triggers "布林带破位" alert

### Requirement: System monitors sector rotation risks
The system SHALL alert when the sector a stock belongs to shows significant weakness.

#### Scenario: Alert on sector decline
- **WHEN** sector of monitored stock drops more than 3% in a day
- **THEN** system triggers "板块走弱" alert with sector_name, sector_change_pct

### Requirement: System calculates overall risk score
The system SHALL calculate an overall risk score for each monitored stock based on multiple factors.

#### Scenario: Calculate composite risk score
- **WHEN** multiple risk signals are detected for a stock
- **THEN** system calculates risk_score (0-100) based on weighted factors: price_drop (40%), negative_news (30%), indicator_warning (20%), sector_weakness (10%)

#### Scenario: Risk level classification
- **WHEN** risk_score is calculated
- **THEN** system classifies risk_level: 0-30=Low, 31-60=Medium, 61-100=High

### Requirement: System triggers push notification on alerts
The system SHALL push alert notifications to configured channels when risk alerts are triggered.

#### Scenario: Push high-risk alert immediately
- **WHEN** risk_level is "High"
- **THEN** system immediately pushes alert to WeChat Work with urgency marking

#### Scenario: Push medium-risk alert batched
- **WHEN** multiple medium-risk alerts occur within short period
- **THEN** system batches them and pushes summary notification every 5 minutes

### Requirement: System logs alert history
The system SHALL maintain a history of all triggered alerts for review and analysis.

#### Scenario: Store alert record
- **WHEN** an alert is triggered
- **THEN** system stores alert record in database with timestamp, stock_code, alert_type, details, risk_level

#### Scenario: Query alert history
- **WHEN** user requests alert history for a stock
- **THEN** system returns recent alerts with filtering by date range and alert_type