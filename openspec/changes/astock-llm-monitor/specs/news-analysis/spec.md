## ADDED Requirements

### Requirement: System fetches stock-related news
The system SHALL fetch news articles related to monitored stocks from financial news sources.

#### Scenario: Fetch news for single stock
- **WHEN** system fetches news for stock "600519"
- **THEN** system retrieves recent news articles mentioning the stock or company name within last 24 hours

#### Scenario: Fetch news for all monitored stocks
- **WHEN** system runs scheduled news fetch cycle
- **THEN** system retrieves news for all stocks in the watchlist

### Requirement: System fetches company announcements
The system SHALL fetch official company announcements (公告) from stock exchange sources.

#### Scenario: Fetch company announcements
- **WHEN** system fetches announcements for stock "600519"
- **THEN** system retrieves recent announcements including announcement_type, title, publish_date, summary

#### Scenario: Identify important announcement types
- **WHEN** announcement type is "业绩预告" or "重大事项" or "减持公告"
- **THEN** system marks the announcement as high-priority for immediate analysis

### Requirement: System analyzes news sentiment with LLM
The system SHALL use LLM to analyze news/announcement content and determine market impact sentiment.

#### Scenario: LLM analyzes news sentiment
- **WHEN** LLM receives news article about a monitored stock
- **THEN** LLM returns sentiment analysis with sentiment (positive/negative/neutral), impact_level (high/medium/low), key_points summary

#### Scenario: LLM detects significant news
- **WHEN** news mentions "业绩下滑" or "监管处罚" or "减持"
- **THEN** LLM identifies it as significant negative news and recommends risk alert

### Requirement: System extracts key information
The system SHALL extract key information from lengthy announcements for concise reporting.

#### Scenario: Summarize long announcement
- **WHEN** announcement content exceeds 500 characters
- **THEN** LLM extracts key points in bullet format (≤5 points) with impact assessment

#### Scenario: Identify financial figures
- **WHEN** announcement contains financial data like "净利润增长50%"
- **THEN** system highlights the figure and compares with previous period if available

### Requirement: System correlates news with market reaction
The system SHALL correlate news events with subsequent market price movement.

#### Scenario: Track news impact on price
- **WHEN** significant news is published
- **THEN** system monitors price change in next trading session and records correlation

### Requirement: System handles news source failures
The system SHALL gracefully handle failures when fetching news from external sources.

#### Scenario: News API returns error
- **WHEN** news fetch fails due to API error or blocking
- **THEN** system logs the error, uses cached news if available, and retries on next cycle

### Requirement: System respects crawling ethics
The system SHALL respect website crawling limits and avoid aggressive scraping.

#### Scenario: Respect rate limits
- **WHEN** fetching from financial news websites
- **THEN** system limits requests to ≤10 per minute and respects robots.txt

#### Scenario: Use official APIs preferentially
- **WHEN** official API is available (e.g., Eastmoney API)
- **THEN** system uses official API instead of direct web scraping