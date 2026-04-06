## ADDED Requirements

### Requirement: System generates daily monitoring report
The system SHALL generate a daily monitoring report after market close (15:00+) summarizing all monitored stocks.

#### Scenario: Generate daily report after close
- **WHEN** market closes at 15:00
- **THEN** system generates daily report including: date, monitored_stocks summary, key_events, alerts_triggered, top_performers, worst_performers

#### Scenario: Include LLM analysis summary
- **WHEN** generating daily report
- **THEN** report includes LLM-generated market commentary and individual stock analysis summaries

### Requirement: System generates weekly comprehensive report
The system SHALL generate a weekly report on Friday after market close with comprehensive analysis.

#### Scenario: Generate weekly report on Friday
- **WHEN** Friday market closes at 15:00
- **THEN** system generates weekly report including: week_performance_summary, sector_rotation_analysis, news_events_summary, indicator_trend_analysis, next_week_outlook

#### Scenario: Compare with previous week
- **WHEN** generating weekly report
- **THEN** report includes comparison with previous week's performance and trend changes

### Requirement: System generates stock-specific deep report
The system SHALL generate detailed analysis report for individual stocks when requested.

#### Scenario: Generate single stock deep report
- **WHEN** user requests deep report for stock "600519"
- **THEN** system generates comprehensive report with: price_trend_chart, all_indicators_summary, news_impact_analysis, financial_metrics, peer_comparison, LLM_recommendation

### Requirement: System formats report for WeChat Work
The system SHALL format reports in Markdown suitable for WeChat Work message display.

#### Scenario: Format daily report as Markdown
- **WHEN** daily report is generated
- **THEN** report is formatted with WeChat Work compatible Markdown: headers, bullet lists, bold for emphasis, color indicators for gains/losses

#### Scenario: Truncate long report for push
- **WHEN** report exceeds 4000 characters (WeChat Work limit)
- **THEN** system creates summary version with key highlights and link to full report in app

### Requirement: System archives reports for history
The system SHALL store generated reports in database for historical access.

#### Scenario: Store report in database
- **WHEN** report is generated
- **THEN** system stores report with report_id, report_type (daily/weekly/deep), date, content, stocks_covered

#### Scenario: Retrieve historical reports
- **WHEN** user requests report history
- **THEN** system returns list of archived reports with filtering options

### Requirement: System sends report on schedule
The system SHALL automatically send generated reports to configured push channels.

#### Scenario: Send daily report at configured time
- **WHEN** daily report is generated after market close
- **THEN** system sends report via WeChat Work at configured send_time (e.g., 16:00)

#### Scenario: User requests immediate report
- **WHEN** user clicks "Generate Report" button in GUI
- **THEN** system generates report immediately and displays in GUI, optionally pushes to WeChat Work

### Requirement: System includes actionable recommendations
The system SHALL include actionable recommendations in reports based on LLM analysis.

#### Scenario: Include watch list recommendations
- **WHEN** LLM identifies stocks showing bullish signals
- **THEN** report includes "重点关注" section with stock codes and reasons

#### Scenario: Include risk warning recommendations
- **WHEN** LLM identifies stocks with high risk
- **THEN** report includes "风险提示" section with stock codes and risk factors