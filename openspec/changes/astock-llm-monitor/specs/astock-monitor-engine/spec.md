## ADDED Requirements

### Requirement: System respects trading calendar
The system SHALL use trading calendar to determine whether to run monitoring on a given day.

#### Scenario: Skip weekend
- **WHEN** current day is Saturday or Sunday
- **THEN** system does not run monitoring loop

#### Scenario: Skip holiday
- **WHEN** current day is a public holiday (Chinese stock market)
- **THEN** system does not run monitoring loop and logs "非交易日"

#### Scenario: Resume after holiday
- **WHEN** holiday ends and next trading day begins
- **THEN** system automatically resumes monitoring at market open

### Requirement: System handles pre-market auction phase
The system SHALL monitor stock prices during the pre-market auction phase (9:15-9:25).

#### Scenario: Monitor auction prices
- **WHEN** time is between 9:15 and 9:25
- **THEN** system monitors auction (撮合) prices and detects unusual opening patterns

#### Scenario: Detect unusual opening
- **WHEN** auction price shows significant gap from previous close (>3%)
- **THEN** system logs "集合竞价异动" for awareness

### Requirement: System runs scheduled monitoring loop
The system SHALL run a scheduled monitoring loop during trading hours to continuously monitor stocks.

#### Scenario: Start monitoring at market open
- **WHEN** market opens at 9:30 (weekdays)
- **THEN** system automatically starts monitoring loop if configured for auto-start

#### Scenario: Stop monitoring at market close
- **WHEN** market closes at 15:00
- **THEN** system stops monitoring loop and triggers daily report generation

#### Scenario: Skip non-trading days
- **WHEN** current day is weekend or holiday
- **THEN** system does not run monitoring loop

### Requirement: System monitors at configurable interval
The system SHALL monitor stocks at user-configurable intervals (default 5 minutes).

#### Scenario: Monitor every 5 minutes
- **WHEN** monitoring interval is set to "5m"
- **THEN** system fetches data, calculates indicators, runs LLM analysis every 5 minutes during trading hours

#### Scenario: User changes interval
- **WHEN** user changes interval setting to "1m"
- **THEN** system updates monitoring frequency to 1 minute cycles

### Requirement: System monitors multiple stocks concurrently
The system SHALL monitor all stocks in watchlist concurrently with efficient resource usage.

#### Scenario: Monitor 10 stocks in parallel
- **WHEN** watchlist contains 10 stocks
- **THEN** system fetches data for all stocks with parallel requests (async) within 30 seconds total

#### Scenario: Handle watchlist changes
- **WHEN** user adds or removes stock from watchlist
- **THEN** system updates monitoring target list immediately on next cycle

### Requirement: System integrates all monitoring components
The system SHALL orchestrate all monitoring components: data fetch, indicator calc, news analysis, risk alert, and LLM analysis.

#### Scenario: Complete monitoring cycle
- **WHEN** monitoring cycle starts
- **THEN** system executes in order: 1) fetch quotes, 2) fetch K-lines, 3) calculate indicators, 4) fetch news, 5) run LLM analysis, 6) check risk alerts, 7) update state

#### Scenario: Handle component failure gracefully
- **WHEN** one component fails (e.g., news fetch error)
- **THEN** system continues other components and logs partial failure

### Requirement: System maintains monitoring state
The system SHALL maintain current monitoring state accessible to GUI.

#### Scenario: Provide state snapshot
- **WHEN** GUI requests current state
- **THEN** system returns state object with: is_running, last_update_time, monitored_stocks, recent_alerts, last_analysis_result

#### Scenario: Update state incrementally
- **WHEN** monitoring cycle completes
- **THEN** system updates state with new data without full reload

### Requirement: System supports manual refresh
The system SHALL support manual refresh triggered by user action in GUI.

#### Scenario: Manual refresh button
- **WHEN** user clicks "Refresh Now" button in GUI
- **THEN** system immediately runs one monitoring cycle regardless of schedule

### Requirement: System uses LLM for comprehensive analysis
The system SHALL use LLM to analyze all collected data and generate actionable insights.

#### Scenario: LLM analyzes stock context
- **WHEN** monitoring cycle gathers quotes, indicators, news
- **THEN** system calls LLM with structured context and receives analysis_result with trend, strength, risk_level, suggestion

#### Scenario: LLM explains reasoning
- **WHEN** LLM returns analysis
- **THEN** system captures reasoning text explaining why conclusions were reached

### Requirement: System coordinates with alert module
The system SHALL feed analysis results to risk-alert module for alert triggering.

#### Scenario: Trigger alert on high-risk analysis
- **WHEN** LLM analysis returns risk_level "High"
- **THEN** system calls risk-alert module to trigger and push alert

### Requirement: System coordinates with report module
The system SHALL feed monitoring data to report-generation module for report creation.

#### Scenario: Provide data for daily report
- **WHEN** report module requests daily monitoring data
- **THEN** system provides all collected data for the trading day: quotes history, alerts, analysis results

### Requirement: System supports start/stop controls
The system SHALL support manual start/stop controls via GUI.

#### Scenario: Manual start
- **WHEN** user clicks "Start Monitor" button
- **THEN** system starts monitoring loop immediately

#### Scenario: Manual stop
- **WHEN** user clicks "Stop Monitor" button
- **THEN** system stops monitoring loop immediately and preserves current state

### Requirement: System logs monitoring activities
The system SHALL log all monitoring activities for debugging and audit.

#### Scenario: Log cycle completion
- **WHEN** monitoring cycle completes successfully
- **THEN** system logs cycle_id, duration, stocks_processed, alerts_triggered

#### Scenario: Log errors
- **WHEN** monitoring encounters error
- **THEN** system logs error details with context for troubleshooting