## ADDED Requirements

### Requirement: System can fetch realtime stock quotes
The system SHALL be able to fetch realtime quotes for A-share stocks including current price, open, high, low, volume, turnover, and change percentage.

#### Scenario: Fetch realtime quote for single stock
- **WHEN** user requests quote for stock "600519" (贵州茅台)
- **THEN** system returns quote data with current_price, open_price, high_price, low_price, volume, turnover, change_pct

#### Scenario: Fetch realtime quotes for multiple stocks
- **WHEN** user requests quotes for stocks ["600519", "000001", "600036"]
- **THEN** system returns quote data for all requested stocks in a single batch

### Requirement: System can fetch historical K-line data
The system SHALL be able to fetch historical K-line (OHLCV) data for specified stocks with configurable time range and interval.

#### Scenario: Fetch daily K-line for 60 days
- **WHEN** user requests K-line for stock "600519" with interval "daily" and period 60 days
- **THEN** system returns 60 records of daily OHLCV data with date, open, high, low, close, volume

#### Scenario: Fetch minute-level K-line
- **WHEN** user requests K-line for stock "600519" with interval "5m" and period 5 days
- **THEN** system returns 5-minute level OHLCV data for the last 5 trading days

### Requirement: System can fetch index data
The system SHALL be able to fetch major A-share index data including Shanghai Composite (上证指数), Shenzhen Component (深证成指), and CSI 300 (沪深300).

#### Scenario: Fetch Shanghai Composite index
- **WHEN** user requests index data for "sh000001"
- **THEN** system returns current index value, change percentage, and volume

#### Scenario: Fetch all major indices
- **WHEN** user requests all major indices
- **THEN** system returns data for Shanghai Composite, Shenzhen Component, CSI 300, and ChiNext Index

### Requirement: System can fetch sector/board data
The system SHALL be able to fetch sector/board (板块) data including sector ranking, sector stocks list, and sector change statistics.

#### Scenario: Fetch sector ranking by change
- **WHEN** user requests sector ranking sorted by daily change
- **THEN** system returns top gaining and losing sectors with sector_name, change_pct, leading_stock

#### Scenario: Fetch stocks in a sector
- **WHEN** user requests stocks in sector "白酒" (Baijiu/Liquor)
- **THEN** system returns list of stocks belonging to that sector with their quotes

### Requirement: System handles data source failures gracefully
The system SHALL gracefully handle data source API failures with retry logic and fallback to alternative data sources.

#### Scenario: Akshare API timeout
- **WHEN** Akshare API request times out after 30 seconds
- **THEN** system retries 3 times with exponential backoff, then logs error and returns cached data if available

#### Scenario: Switch to Tushare fallback
- **WHEN** Akshare fails to return valid data after retries
- **THEN** system attempts to fetch from Tushare API if configured, otherwise returns error

### Requirement: System respects API rate limits
The system SHALL respect data source API rate limits to avoid being blocked.

#### Scenario: Batch requests with rate limiting
- **WHEN** fetching quotes for 10 stocks
- **THEN** system batches requests with at least 1 second delay between each request to avoid rate limiting

### Requirement: System caches frequently accessed data
The system SHALL cache frequently accessed data to reduce API calls and improve performance.

#### Scenario: Cache realtime quotes for 30 seconds
- **WHEN** same stock quote is requested within 30 seconds of previous request
- **THEN** system returns cached data without making new API call

#### Scenario: Cache historical data for trading day
- **WHEN** historical K-line data is fetched
- **THEN** system caches the data until next trading day starts

### Requirement: System detects stock attributes
The system SHALL detect and cache stock attributes including exchange, board type, and special status.

#### Scenario: Detect GEM stock
- **WHEN** stock code starts with "300"
- **THEN** system identifies stock as GEM (创业板) with ±20% limit

#### Scenario: Detect STAR stock
- **WHEN** stock code starts with "688"
- **THEN** system identifies stock as STAR Market (科创板) with ±20% limit

#### Scenario: Detect ST stock
- **WHEN** stock name contains "ST" or "*ST"
- **THEN** system identifies stock as ST status with ±5% limit

#### Scenario: Detect BSE stock
- **WHEN** stock code starts with "8" or "4"
- **THEN** system identifies stock as Beijing Stock Exchange (北交所) with ±30% limit

### Requirement: System checks data source health
The system SHALL periodically check the health of configured data sources and switch to backup if primary fails.

#### Scenario: Health check passes
- **WHEN** health check request to Akshare returns valid response
- **THEN** system marks Akshare as "healthy" and continues using it

#### Scenario: Switch to backup on failure
- **WHEN** Akshare fails health check 3 consecutive times
- **THEN** system switches to Tushare or efinance as primary data source