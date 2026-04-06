# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

nof1.ai Alpha Arena is an autonomous AI trading bot that executes trades on Hyperliquid (crypto perpetual futures exchange) using LLM-based decision making. The bot runs locally as a NiceGUI desktop application.

## Quick Start

### Prerequisites
- Python 3.10+
- API keys: Hyperliquid, TAAPI, OpenRouter (configured via `.env`)

### Installation & Run
```bash
pip install -r requirements.txt
python main.py
```

### Testing
```bash
pytest  # Run all tests
pytest -k test_name  # Run specific test
```

### Database Migration (if using JSONL legacy)
```bash
python scripts/migrate_to_database.py
```

## Architecture

### Core Components

```
src/
├── backend/
│   ├── bot_engine.py      # Main trading loop, state management
│   ├── config_loader.py   # Environment config (CONFIG dict)
│   ├── llm_engine.py      # LLM interface (OpenRouter)
│   ├── agent/
│   │   └── decision_maker.py  # TradingAgent - LLM prompts & tool use
│   ├── indicators/
│   │   ├── taapi_client.py    # TAAPI indicator fetching (bulk + caching)
│   │   └── taapi_cache.py     # LRU cache for indicator results
│   ├── trading/
│   │   └── hyperliquid_api.py # Hyperliquid SDK wrapper (orders, positions)
│   ├── models/
│   │   └── trade_proposal.py  # Manual mode trade proposals
│   └── utils/
│       └── prompt_utils.py    # JSON serialization helpers
├── gui/
│   ├── app.py             # NiceGUI app entry point
│   ├── components/        # Header, sidebar
│   ├── pages/             # Dashboard, positions, history, market, settings
│   └── services/
│       ├── bot_service.py     # Bot lifecycle + data access
│       └── state_manager.py   # Reactive state for UI
└── database/
    ├── models.py          # SQLAlchemy models (Trade, Position, DiaryEntry, BotState, TradeProposal)
    └── db_manager.py      # Database CRUD operations
```

### Data Flow

1. **bot_engine.py** runs the main async loop at configured interval (e.g., 5m, 1h)
2. Each iteration:
   - Fetches account state from Hyperliquid
   - Fetches indicators from TAAPI (bulk requests with caching)
   - Builds context and calls **TradingAgent.decide_trade()**
   - Executes trades or creates proposals (manual mode)
   - Writes diary entries to `data/diary.jsonl`

### Trading Modes

- **Auto mode**: AI decisions execute immediately
- **Manual mode**: AI creates `TradeProposal` → user approves/rejects via GUI

### Key Patterns

- **Callbacks**: `BotService` → `TradingBotEngine` uses callbacks for state updates
- **Singleton**: `DatabaseManager` via `get_db_manager()`
- **Caching**: TAAPI results cached 60s to respect rate limits (1 req/15s free tier)
- **Retry logic**: Exponential backoff on API failures (Hyperliquid, TAAPI)

## Configuration

All config loaded via `src/backend/config_loader.py` from environment variables:

| Variable | Required | Description |
|----------|----------|-------------|
| `TAAPI_API_KEY` | Yes | Technical analysis API |
| `HYPERLIQUID_PRIVATE_KEY` or `MNEMONIC` | Yes | Exchange credentials |
| `OPENROUTER_API_KEY` | Yes | LLM access |
| `LLM_MODEL` | No | Default: `x-ai/grok-4` |
| `ASSETS` | No | Space-separated: `BTC ETH SOL` |
| `INTERVAL` | No | Decision interval: `5m`, `1h`, `4h` |
| `TRADING_MODE` | No | `auto` or `manual` |
| `REASONING_ENABLED` | No | Enable LLM reasoning tokens |

## Database Schema

Located in `src/database/models.py`:

- **trades**: Complete trade history with entry/exit, P&L, AI reasoning
- **positions**: Current open positions (synced with exchange)
- **diary_entries**: All AI decisions including HOLD
- **bot_states**: Periodic snapshots for analytics
- **trade_proposals**: Pending recommendations (manual mode)
- **market_data**: OHLCV snapshots (future backtesting)

## LLM Integration

The **TradingAgent** (`decision_maker.py`) uses structured JSON output with:
- `reasoning`: Verbose analysis
- `trade_decisions`: Array of `{asset, action, allocation_usd, tp_price, sl_price, exit_plan, rationale}`

Tools available to LLM:
- `fetch_taapi_indicator`: Dynamic indicator fetching (model-dependent)

Fallback: Sanitizer model enforces output schema on parse failures.

## Important Files

- `main.py`: Desktop app entry point (NiceGUI + pywebview)
- `src/backend/bot_engine.py`: Core trading logic (lines 155-586 main loop)
- `src/backend/agent/decision_maker.py`: LLM prompts and output parsing
- `src/backend/trading/hyperliquid_api.py`: Exchange API with retry semantics
- `src/backend/indicators/taapi_client.py`: Bulk indicator fetching with caching
- `src/database/models.py`: SQLAlchemy schema
- `data/diary.jsonl`: Trade decision log (legacy, migrating to database)

## Common Tasks

### Add new indicator
1. Update `taapi_client.py` `fetch_asset_indicators()` bulk config
2. Update `bot_engine.py` market data extraction
3. Update LLM system prompt in `decision_maker.py` if needed

### Modify trading logic
Edit `bot_engine.py` main loop (lines 155-586), phases 1-12.

### Change LLM behavior
Modify system prompt in `decision_maker.py` `_decide()` method (lines 43-89).

### Debug API issues
Check logs: `bot.log`, `llm_requests.log`, `data/prompts.log`
