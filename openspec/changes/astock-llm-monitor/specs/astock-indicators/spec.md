## ADDED Requirements

### Requirement: System calculates trend indicators
The system SHALL calculate trend indicators including EMA (Exponential Moving Average), SMA (Simple Moving Average), and MA (Moving Average) for various periods.

#### Scenario: Calculate EMA20 and EMA50
- **WHEN** system processes K-line data for a stock
- **THEN** system calculates and returns EMA20, EMA50 values for each data point

#### Scenario: Calculate trend direction
- **WHEN** EMA20 crosses above EMA50
- **THEN** system identifies and reports "golden cross" (金叉) trend signal

### Requirement: System calculates momentum indicators
The system SHALL calculate momentum indicators including MACD, RSI, and KDJ.

#### Scenario: Calculate MACD
- **WHEN** system processes K-line data
- **THEN** system calculates MACD line, Signal line, and Histogram (DIF, DEA, MACD柱)

#### Scenario: Calculate RSI with configurable period
- **WHEN** user configures RSI period as 14 (default)
- **THEN** system calculates RSI14 value and identifies overbought (>70) or oversold (<30) conditions

#### Scenario: Calculate KDJ indicator
- **WHEN** system processes K-line data
- **THEN** system calculates K, D, J values and detects K-D cross signals

### Requirement: System calculates volatility indicators
The system SHALL calculate volatility indicators including BOLL (Bollinger Bands) and ATR (Average True Range).

#### Scenario: Calculate Bollinger Bands
- **WHEN** system processes K-line data
- **THEN** system calculates Upper Band, Middle Band, Lower Band (布林带上轨、中轨、下轨)

#### Scenario: Calculate ATR for volatility measure
- **WHEN** system processes K-line data
- **THEN** system calculates ATR14 to measure stock volatility level

### Requirement: System calculates volume indicators
The system SHALL calculate volume-related indicators including OBV (On Balance Volume) and Volume Rate.

#### Scenario: Calculate OBV
- **WHEN** system processes K-line data with volume
- **THEN** system calculates OBV to track money flow direction

#### Scenario: Calculate volume rate vs average
- **WHEN** current volume is compared to 20-day average volume
- **THEN** system calculates volume_ratio (量比) to identify unusual trading activity

### Requirement: System generates indicator summary
The system SHALL generate a consolidated indicator summary for LLM analysis.

#### Scenario: Generate indicator report
- **WHEN** all indicators are calculated for a stock
- **THEN** system produces a structured summary with indicator_name, value, signal (bullish/bearish/neutral), and significance

### Requirement: System identifies key patterns
The system SHALL identify common chart patterns and key signal combinations.

#### Scenario: Detect MACD golden cross
- **WHEN** MACD line crosses above Signal line from below
- **THEN** system reports MACD golden cross as bullish signal

#### Scenario: Detect RSI divergence
- **WHEN** stock price makes new high but RSI does not
- **THEN** system reports RSI divergence as potential reversal warning

#### Scenario: Detect volume-price divergence
- **WHEN** price rises but volume decreases significantly
- **THEN** system reports volume-price divergence as weak trend signal

### Requirement: System handles incomplete data
The system SHALL handle cases where K-line data is insufficient for indicator calculation.

#### Scenario: Not enough data for long-period indicator
- **WHEN** available K-line data is less than 50 records while calculating EMA50
- **THEN** system returns partial indicator values with a warning about data limitation