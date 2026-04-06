## 1. Project Setup & Infrastructure

- [x] 1.1 Create new directory structure for A-stock modules (`src/backend/astock/`, `src/backend/news/`, `src/backend/push/`, `src/backend/reports/`, `src/core/`)
- [x] 1.2 Add new dependencies to requirements.txt (akshare, pandas-ta, feedparser, efinance)
- [x] 1.3 Create `.env.astock` configuration template with A-stock specific settings
- [x] 1.4 Extend `config_loader.py` to load A-stock configuration variables
- [x] 1.5 Create `src/core/base_monitor.py` with BaseMonitorEngine abstract class

## 2. A-Stock Data Source Module

- [x] 2.1 Create `src/backend/astock/data_source.py` with AStockDataSource base class
- [x] 2.2 Implement DataSourceHealthChecker for multi-source health monitoring
- [x] 2.3 Implement Akshare integration for realtime quotes (`get_realtime_quote()`)
- [x] 2.4 Implement batch quotes fetch (`get_batch_quotes()`) with rate limiting
- [x] 2.5 Implement historical K-line fetch (`get_kline_data()`) with configurable interval
- [x] 2.6 Implement index data fetch (`get_index_data()`) for major indices
- [x] 2.7 Implement sector/board data fetch (`get_sector_data()`, `get_sector_stocks()`)
- [x] 2.8 Implement stock attribute detection (`detect_stock_type()`, `is_st_stock()`)
- [x] 2.9 Implement financial data fetch (`get_financial_metrics()`) for PE/PB/ROE
- [x] 2.10 Add caching layer with 30-second TTL for realtime quotes
- [x] 2.11 Add Tushare fallback integration for backup data source
- [x] 2.12 Add efinance integration for minute-level data
- [x] 2.13 Implement retry logic with exponential backoff for API failures
- [x] 2.14 Implement rate limiting (1 second delay between requests)

## 3. Market Rules & Trading Calendar Module (NEW)

- [x] 3.1 Create `src/backend/astock/market_rules.py` module
- [x] 3.2 Define StockType enum (MAIN_BOARD, GEM, STAR, BSE, ST, NEW_STOCK)
- [x] 3.3 Implement `get_limit_threshold()` for dynamic threshold calculation
- [x] 3.4 Implement `detect_stock_type()` based on stock code patterns
- [x] 3.5 Create `src/backend/astock/calendar.py` module
- [x] 3.6 Implement TradingCalendar class with holiday loading
- [x] 3.7 Implement `is_trading_day()` for trading day detection
- [x] 3.8 Implement `is_trading_hours()` for trading time detection (including auction phase)
- [x] 3.9 Implement `get_next_trading_day()` for schedule planning
- [x] 3.10 Cache trading calendar data and update weekly
- [x] 3.11 Add suspend/resume status monitoring (`check_suspended_stocks()`)

## 4. A-Stock Technical Indicators Module

- [x] 4.1 Create `src/backend/astock/indicators.py` module structure
- [x] 4.2 Implement trend indicators: EMA, SMA, MA calculations using pandas-ta
- [x] 4.3 Implement momentum indicators: MACD, RSI, KDJ calculations
- [x] 4.4 Implement volatility indicators: BOLL, ATR calculations
- [x] 4.5 Implement volume indicators: OBV calculations
- [x] 4.6 Implement A-stock specific indicators: Volume Ratio (量比), Turnover Rate (换手率)
- [x] 4.7 Implement pattern detection: golden cross, death cross, RSI divergence
- [x] 4.8 Implement volume-price divergence detection
- [x] 4.9 Implement limit-up streak counter (连板天数)
- [x] 4.10 Create indicator summary generator for LLM consumption
- [x] 4.11 Handle edge cases for insufficient data (less than required period)

## 5. News & Announcement Analysis Module

- [x] 5.1 Create `src/backend/news/fetcher.py` for news data fetching
- [x] 5.2 Implement RSS feed parser for financial news sources
- [x] 5.3 Implement Akshare news API integration as fallback
- [x] 5.4 Implement Eastmoney announcement fetching
- [x] 5.5 Implement efinance news API as additional source
- [x] 5.6 Create announcement parser to extract key information
- [x] 5.7 Create `src/backend/news/analyzer.py` for LLM analysis
- [x] 5.8 Design LLM prompt for news sentiment analysis
- [x] 5.9 Implement LLM news analysis with sentiment, impact_level, key_points extraction
- [x] 5.10 Implement announcement summarization for lengthy content
- [x] 5.11 Add high-priority announcement detection (业绩预告, 重大事项, 减持公告)
- [x] 5.12 Implement rate limiting for news fetch (≤5 requests/minute)

## 6. WeChat Work Push Module

- [x] 6.1 Create `src/backend/push/wecom.py` module
- [x] 6.2 Implement WeChat Work Webhook message sending
- [x] 6.3 Implement markdown message formatting for alerts
- [x] 6.4 Implement markdown message formatting for reports
- [x] 6.5 Add color/font formatting for gains/losses (WeChat Work compatible)
- [x] 6.6 Implement retry logic for failed sends (up to 3 retries)
- [x] 6.7 Implement multi-webhook support (alert channel, report channel)
- [x] 6.8 Implement fallback to backup webhook
- [x] 6.9 Add quiet hours configuration (respect notification_hours)
- [x] 6.10 Implement message batching for medium-priority alerts
- [x] 6.11 Create webhook configuration validation and test function
- [x] 6.12 Implement hourly heartbeat check for webhook health

## 7. Risk Alert Module

- [x] 7.1 Create `src/backend/astock/risk_alert.py` module
- [x] 7.2 Implement dynamic threshold-based abnormal price movement detection
- [x] 7.3 Implement limit-down warning based on stock type (主板/创业板/科创板/北交所/ST)
- [x] 7.4 Implement volume surge detection (>3x average)
- [x] 7.5 Implement negative news alert trigger from news-analysis
- [x] 7.6 Implement indicator reversal signal detection (MACD death cross, RSI reversal)
- [x] 7.7 Implement sector weakness monitoring (sector drops >3%)
- [x] 7.8 Implement composite risk score calculation with weighted factors
- [x] 7.9 Implement risk level classification (Low/Medium/High)
- [x] 7.10 Implement alert history storage in database
- [x] 7.11 Integrate with WeChat Work push for immediate high-risk alerts

## 8. Report Generation Module

- [x] 8.1 Create `src/backend/reports/generator.py` module
- [x] 8.2 Implement daily monitoring report structure (after 15:00)
- [x] 8.3 Implement weekly comprehensive report structure (Friday)
- [x] 8.4 Implement single-stock deep report generation
- [x] 8.5 Create LLM prompt for market commentary generation
- [x] 8.6 Implement LLM-based report analysis summary generation
- [x] 8.7 Add previous week comparison for weekly reports
- [x] 8.8 Implement Markdown formatting for WeChat Work display
- [x] 8.9 Implement message truncation for 4000-character limit
- [x] 8.10 Implement report archival in database
- [x] 8.11 Add actionable recommendations extraction (重点关注, 风险提示)
- [x] 8.12 Implement scheduled report sending at configured time

## 9. A-Stock Monitor Engine

- [x] 9.1 Create `src/backend/astock/monitor_engine.py` extending BaseMonitorEngine
- [x] 9.2 Implement trading calendar integration (`_should_run()`)
- [x] 9.3 Implement trading hours detection including auction phase (9:15-15:30)
- [x] 9.4 Implement scheduled monitoring loop with configurable interval
- [x] 9.5 Implement parallel data fetching for multiple stocks (async)
- [x] 9.6 Implement monitoring cycle step 1: fetch quotes
- [x] 9.7 Implement monitoring cycle step 2: fetch K-lines
- [x] 9.8 Implement monitoring cycle step 3: calculate indicators
- [x] 9.9 Implement monitoring cycle step 4: fetch news
- [x] 9.10 Implement monitoring cycle step 5: run LLM analysis
- [x] 9.11 Implement monitoring cycle step 6: check risk alerts
- [x] 9.12 Implement monitoring cycle step 7: update state
- [x] 9.13 Implement graceful failure handling for component failures
- [x] 9.14 Create state management for GUI updates
- [x] 9.15 Implement manual refresh trigger support
- [x] 9.16 Coordinate with risk-alert module for alert triggering
- [x] 9.17 Coordinate with report-generation module for data provision
- [x] 9.18 Implement start/stop controls
- [x] 9.19 Implement activity logging for all cycles

## 10. LLM Analysis Integration

- [x] 10.1 Create `src/backend/astock/analysis_agent.py` for A-stock specific analysis
- [x] 10.2 Design A-stock specific system prompt (replacing trading decision prompt)
- [x] 10.3 Implement A-stock analysis output schema: reasoning, analysis_result
- [x] 10.4 Create JSON schema for structured A-stock analysis output
- [x] 10.5 Implement sanitize fallback for parsing failures
- [x] 10.6 Add market context building for A-stock (quotes, indicators, news)
- [x] 10.7 Implement multi-stock analysis batching for efficiency

## 11. Database Models Extension

- [x] 11.1 Create `AStockStock` model for stock information cache (code, name, type, sector)
- [x] 11.2 Create `AStockAlert` model for alert history storage
- [x] 11.3 Create `AStockReport` model for report archival
- [x] 11.4 Create `NewsEntry` model for news/announcement storage
- [x] 11.5 Create `TradingCalendarModel` model for cached trading days
- [x] 11.6 Create `StockAttribute` model for stock metadata (type, sector, is_st)
- [x] 11.7 Add indexes for efficient querying (stock_code, timestamp)
- [x] 11.8 Create database migration script for new tables

## 12. GUI Modifications

- [x] 12.1 Create new `main_astock.py` entry point for A-stock application
- [x] 12.2 Modify dashboard page for A-stock data display (涨跌停状态, 板块信息)
- [x] 12.3 Create watchlist management page (`src/gui/pages/watchlist.py`)
- [x] 12.4 Create alerts history page (`src/gui/pages/alerts.py`)
- [x] 12.5 Add A-stock specific chart styling (涨跌颜色, A-share conventions)
- [x] 12.6 Implement report preview and generation buttons in GUI
- [x] 12.7 Add webhook configuration settings in settings page
- [x] 12.8 Add monitoring interval configuration in settings page
- [x] 12.9 Implement WeChat Work webhook test button in settings
- [x] 12.10 Update sidebar navigation for A-stock specific pages
- [x] 12.11 Add stock type indicator in dashboard (主板/创业板/科创板/北交所/ST)

## 13. Testing & Documentation

- [x] 13.1 Write unit tests for data_source module (mock Akshare responses)
- [x] 13.2 Write unit tests for indicators calculation
- [x] 13.3 Write unit tests for market_rules and dynamic thresholds
- [x] 13.4 Write unit tests for trading calendar
- [x] 13.5 Write unit tests for news analyzer (mock LLM responses)
- [x] 13.6 Write unit tests for risk alert detection
- [x] 13.7 Write unit tests for WeChat Work push formatting
- [x] 13.8 Write integration tests for full monitoring cycle
- [x] 13.9 Create user documentation for A-stock monitoring setup
- [x] 13.10 Create configuration guide for WeChat Work webhook setup
- [x] 13.11 Add inline code documentation and type hints
- [x] 13.12 Create architecture diagram and module relationships