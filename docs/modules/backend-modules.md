---
title: 后端模块详解
date: 2026-04-06
tags:
  - 后端
  - 模块设计
parent: "[[../README|设计文档首页]]"
---

# 后端模块详解

> [!abstract] 文档概述
> 本文档详细解析 `src/backend/` 目录下的所有核心模块，包括文件结构、类设计、核心方法、使用示例。

## 模块概览

```
src/backend/
├── __init__.py
├── bot_engine.py          # 交易引擎核心
├── config_loader.py       # 配置加载器
├── llm_engine.py          # LLM引擎(模拟)
├── agent/
│   ├── __init__.py
│   └── decision_maker.py  # LLM决策代理
├── indicators/
│   ├── __init__.py
│   ├── taapi_client.py    # TAAPI客户端
│   └── taapi_cache.py     # 指标缓存
├── trading/
│   ├── __init__.py
│   └── hyperliquid_api.py # Hyperliquid API
├── models/
│   ├── __init__.py
│   └── trade_proposal.py  # 交易提案模型
└── utils/
    ├── __init__.py
    ├── formatting.py      # 格式化工具
    └── prompt_utils.py    # 提示词工具
```

---

## 1. TradingBotEngine (bot_engine.py)

> [!info] 文件位置
> `src/backend/bot_engine.py`

### 类定义

```python
class TradingBotEngine:
    """
    核心交易引擎，独立于UI运行。
    通过回调系统与GUI通信。
    """
    
    def __init__(
        self,
        assets: List[str],
        interval: str,
        on_state_update: Optional[Callable[[BotState], None]] = None,
        on_trade_executed: Optional[Callable[[Dict], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ):
        ...
```

### 初始化参数

| 参数 | 类型 | 说明 |
|------|------|------|
| `assets` | `List[str]` | 交易资产列表，如 `["BTC", "ETH"]` |
| `interval` | `str` | 交易间隔，如 `"5m"`, `"1h"`, `"4h"` |
| `on_state_update` | `Callable` | 状态更新回调 |
| `on_trade_executed` | `Callable` | 交易执行回调 |
| `on_error` | `Callable` | 错误回调 |

### 核心属性

```python
@dataclass
class BotState:
    """Bot状态数据结构"""
    is_running: bool = False
    balance: float = 0.0
    total_value: float = 0.0
    total_return_pct: float = 0.0
    sharpe_ratio: float = 0.0
    positions: List[Dict] = field(default_factory=list)
    active_trades: List[Dict] = field(default_factory=list)
    open_orders: List[Dict] = field(default_factory=list)
    recent_fills: List[Dict] = field(default_factory=list)
    market_data: List[Dict] = field(default_factory=list)
    pending_proposals: List[Dict] = field(default_factory=list)
    last_reasoning: Dict = field(default_factory=dict)
    last_update: str = ""
    error: Optional[str] = None
    invocation_count: int = 0
```

### 核心方法

#### 生命周期管理

```python
async def start(self) -> None:
    """启动交易Bot"""
    # 1. 设置运行状态
    self.is_running = True
    self.start_time = datetime.now(UTC)
    
    # 2. 获取初始账户价值
    user_state = await self.hyperliquid.get_user_state()
    self.initial_account_value = user_state.get('total_value', 0.0)
    
    # 3. 启动主循环
    self._task = asyncio.create_task(self._main_loop())

async def stop(self) -> None:
    """停止交易Bot"""
    self.is_running = False
    if self._task:
        self._task.cancel()
```

#### 交易执行

```python
async def close_position(self, asset: str) -> bool:
    """手动平仓"""
    await self.hyperliquid.cancel_all_orders(asset)
    # 根据持仓方向执行反向交易...
```

#### Manual模式支持

```python
def get_pending_proposals(self) -> List[TradeProposal]:
    """获取待审批提案"""
    return [p for p in self.pending_proposals if p.is_pending]

def approve_proposal(self, proposal_id: str) -> bool:
    """批准提案"""
    proposal = next((p for p in self.pending_proposals if p.id == proposal_id), None)
    proposal.approve()
    asyncio.create_task(self._execute_proposal(proposal))

def reject_proposal(self, proposal_id: str, reason: Optional[str] = None) -> bool:
    """拒绝提案"""
    proposal.reject(reason)
    self._write_diary_entry({...})
```

### 使用示例

```python
# 创建引擎实例
engine = TradingBotEngine(
    assets=["BTC", "ETH", "SOL"],
    interval="5m",
    on_state_update=lambda state: print(f"更新: {state.total_value}"),
    on_trade_executed=lambda trade: print(f"交易: {trade}"),
    on_error=lambda err: print(f"错误: {err}")
)

# 启动
await engine.start()

# 停止
await engine.stop()
```

---

## 2. TradingAgent (decision_maker.py)

> [!info] 文件位置
> `src/backend/agent/decision_maker.py`

### 类定义

```python
class TradingAgent:
    """
    高级交易代理，将推理委托给LLM服务。
    """
    
    def __init__(self):
        self.model = CONFIG["llm_model"]
        self.api_key = CONFIG["openrouter_api_key"]
        self.base_url = f"{CONFIG['openrouter_base_url']}/chat/completions"
        self.taapi = TAAPIClient()
        self.sanitize_model = CONFIG.get("sanitize_model") or "openai/gpt-5"
```

### 核心方法

#### decide_trade

```python
def decide_trade(self, assets, context) -> Dict:
    """
    为多个资产做出交易决策。
    
    Args:
        assets: 资产代码迭代器
        context: 结构化的市场/账户状态
        
    Returns:
        包含 reasoning 和 trade_decisions 的字典
    """
    return self._decide(context, assets=assets)
```

### 系统提示词结构

```python
system_prompt = (
    "You are a rigorous QUANTITATIVE TRADER and interdisciplinary "
    "MATHEMATICIAN-ENGINEER optimizing risk-adjusted returns for perpetual futures..."
    
    # 核心策略部分:
    "Core policy (low-churn, position-aware)\n"
    "1) Respect prior plans: ...\n"
    "2) Hysteresis: ...\n"
    "3) Cooldown: ...\n"
    
    # 杠杆策略:
    "Leverage policy (perpetual futures)\n"
    "- YOU CAN USE LEVERAGE, ATLEAST 3X LEVERAGE...\n"
    
    # 工具使用:
    "Tool usage\n"
    "- Aggressively leverage fetch_taapi_indicator...\n"
    
    # 输出格式:
    "Output contract\n"
    "- Output a STRICT JSON object with exactly two properties..."
)
```

### 工具定义

```python
tools = [{
    "type": "function",
    "function": {
        "name": "fetch_taapi_indicator",
        "description": "Fetch any TAAPI indicator...",
        "parameters": {
            "type": "object",
            "properties": {
                "indicator": {"type": "string"},
                "symbol": {"type": "string"},
                "interval": {"type": "string"},
                "period": {"type": "integer"},
                "backtrack": {"type": "integer"},
                "other_params": {"type": "object"}
            },
            "required": ["indicator", "symbol", "interval"]
        }
    }
}]
```

### 输出验证

```python
# JSON Schema验证
schema = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "trade_decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "asset": {"type": "string", "enum": assets},
                    "action": {"type": "string", "enum": ["buy", "sell", "hold"]},
                    "allocation_usd": {"type": "number", "minimum": 0},
                    "tp_price": {"type": ["number", "null"]},
                    "sl_price": {"type": ["number", "null"]},
                    "exit_plan": {"type": "string"},
                    "rationale": {"type": "string"}
                },
                "required": ["asset", "action", "allocation_usd", ...]
            }
        }
    }
}
```

---

## 3. HyperliquidAPI (hyperliquid_api.py)

> [!info] 文件位置
> `src/backend/trading/hyperliquid_api.py`

### 类定义

```python
class HyperliquidAPI:
    """
    Hyperliquid SDK客户端门面，提供异步便捷方法。
    保持重试语义和日志一致性。
    """
    
    def __init__(self):
        # 钱包凭证初始化
        private_key = CONFIG.get("hyperliquid_private_key")
        mnemonic = CONFIG.get("mnemonic")
        
        if private_key:
            self.wallet = Account.from_key(private_key)
        elif mnemonic:
            Account.enable_unaudited_hdwallet_features()
            self.wallet = Account.from_mnemonic(mnemonic)
        
        # SDK客户端
        self.info = Info(self.base_url)
        self.exchange = Exchange(self.wallet, self.base_url)
```

### 核心方法

#### 交易执行

```python
async def place_buy_order(self, asset, amount, slippage=0.01) -> Dict:
    """市价买入"""
    amount = self.round_size(asset, amount)
    return await self._retry(
        lambda: self.exchange.market_open(asset, True, amount, None, slippage)
    )

async def place_sell_order(self, asset, amount, slippage=0.01) -> Dict:
    """市价卖出"""
    amount = self.round_size(asset, amount)
    return await self._retry(
        lambda: self.exchange.market_open(asset, False, amount, None, slippage)
    )

async def place_take_profit(self, asset, is_buy, amount, tp_price) -> Dict:
    """设置止盈单"""
    order_type = {"trigger": {"triggerPx": tp_price, "isMarket": True, "tpsl": "tp"}}
    return await self._retry(
        lambda: self.exchange.order(asset, not is_buy, amount, tp_price, order_type, True)
    )

async def place_stop_loss(self, asset, is_buy, amount, sl_price) -> Dict:
    """设置止损单"""
    order_type = {"trigger": {"triggerPx": sl_price, "isMarket": True, "tpsl": "sl"}}
    return await self._retry(
        lambda: self.exchange.order(asset, not is_buy, amount, sl_price, order_type, True)
    )
```

#### 状态查询

```python
async def get_user_state(self) -> Dict:
    """获取用户账户状态"""
    state = await self._retry(lambda: self.info.user_state(self.wallet.address))
    positions = state.get("assetPositions", [])
    balance = float(state.get("withdrawable", 0.0))
    total_value = float(state.get("accountValue", 0.0))
    return {"balance": balance, "total_value": total_value, "positions": positions}

async def get_current_price(self, asset) -> float:
    """获取当前价格"""
    mids = await self._retry(self.info.all_mids)
    return float(mids.get(asset, 0.0))

async def get_open_interest(self, asset) -> Optional[float]:
    """获取未平仓合约"""
    data = await self.get_meta_and_ctxs()
    # 从元数据中提取OI...

async def get_funding_rate(self, asset) -> Optional[float]:
    """获取资金费率"""
    data = await self.get_meta_and_ctxs()
    # 从元数据中提取funding...
```

### 重试机制

```python
async def _retry(self, fn, *args, max_attempts=3, backoff_base=0.5, ...):
    """
    带指数退避的重试机制。
    
    处理的错误类型:
    - WebSocketConnectionClosedException
    - aiohttp.ClientError
    - ConnectionError
    - TimeoutError
    """
    for attempt in range(max_attempts):
        try:
            return await asyncio.to_thread(fn, *args, **kwargs)
        except (WebSocketConnectionClosedException, ...) as e:
            if reset_on_fail:
                self._reset_clients()
            await asyncio.sleep(backoff_base * (2 ** attempt))
```

---

## 4. TAAPIClient (taapi_client.py)

> [!info] 文件位置
> `src/backend/indicators/taapi_client.py`

### 类定义

```python
class TAAPIClient:
    """
    TAAPI技术指标API客户端，支持批量请求和缓存。
    """
    
    def __init__(self, enable_cache: bool = True, cache_ttl: int = 60):
        self.api_key = CONFIG["taapi_api_key"]
        self.base_url = "https://api.taapi.io/"
        self.bulk_url = "https://api.taapi.io/bulk"
        self.cache = get_cache(ttl=cache_ttl) if enable_cache else None
```

### 批量请求设计

> [!important] 速率限制
> TAAPI免费版限制：**1次请求/15秒**
> 使用批量请求减少API调用次数。

```python
def fetch_bulk_indicators(self, symbol, interval, indicators_config) -> Dict:
    """
    批量获取多个指标。
    
    Example indicators_config:
    [
        {"id": "ema20", "indicator": "ema", "period": 20, "results": 5},
        {"id": "macd", "indicator": "macd", "results": 5},
        {"id": "rsi14", "indicator": "rsi", "period": 14, "results": 5}
    ]
    """
    payload = {
        "secret": self.api_key,
        "construct": {
            "exchange": "binance",
            "symbol": symbol,
            "interval": interval,
            "indicators": indicators
        }
    }
    return self._post_with_retry(self.bulk_url, payload)
```

### 资产指标获取

```python
def fetch_asset_indicators(self, asset) -> Dict:
    """
    获取单个资产的所有指标。
    使用2次批量请求(5m + 4h)替代10次单独请求。
    """
    # 检查缓存
    if self.enable_cache and self.cache:
        cached_5m = self.cache.get(asset, "5m")
        cached_4h = self.cache.get(asset, "4h")
        if cached_5m and cached_4h:
            return {"5m": cached_5m, "4h": cached_4h}
    
    # 批量请求5m指标
    bulk_5m = self.fetch_bulk_indicators(symbol, "5m", [
        {"id": "ema20", "indicator": "ema", "period": 20, "results": 5},
        {"id": "macd", "indicator": "macd", "results": 5},
        {"id": "rsi7", "indicator": "rsi", "period": 7, "results": 5},
        {"id": "rsi14", "indicator": "rsi", "period": 14, "results": 5}
    ])
    
    # 等待15秒(速率限制)
    time.sleep(15)
    
    # 批量请求4h指标
    bulk_4h = self.fetch_bulk_indicators(symbol, "4h", [
        {"id": "ema20", "indicator": "ema", "period": 20},
        {"id": "ema50", "indicator": "ema", "period": 50},
        {"id": "atr3", "indicator": "atr", "period": 3},
        {"id": "atr14", "indicator": "atr", "period": 14},
        {"id": "macd", "indicator": "macd", "results": 5},
        {"id": "rsi14", "indicator": "rsi", "period": 14, "results": 5}
    ])
    
    # 缓存结果
    if self.cache:
        self.cache.set(asset, "5m", result["5m"])
        self.cache.set(asset, "4h", result["4h"])
    
    return {"5m": {...}, "4h": {...}}
```

### 支持的指标

| 指标 | 参数 | 说明 |
|------|------|------|
| EMA | period | 指数移动平均线 |
| SMA | period | 简单移动平均线 |
| RSI | period | 相对强弱指标 |
| MACD | - | 指数平滑异同移动平均线 |
| ATR | period | 平均真实波幅 |
| BBANDS | period | 布林带 |
| ADX | period | 平均趋向指标 |
| STOCH | - | 随机指标 |
| VWAP | - | 成交量加权平均价 |

---

## 5. ConfigLoader (config_loader.py)

> [!info] 文件位置
> `src/backend/config_loader.py`

### 配置字典

```python
CONFIG = {
    # API密钥
    "taapi_api_key": _get_env("TAAPI_API_KEY"),
    "hyperliquid_private_key": _get_env("HYPERLIQUID_PRIVATE_KEY"),
    "mnemonic": _get_env("MNEMONIC"),
    "openrouter_api_key": _get_env("OPENROUTER_API_KEY"),
    
    # Hyperliquid配置
    "hyperliquid_base_url": _get_env("HYPERLIQUID_BASE_URL"),
    "hyperliquid_network": _get_env("HYPERLIQUID_NETWORK", "mainnet"),
    
    # LLM配置
    "openrouter_base_url": _get_env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
    "llm_model": _get_env("LLM_MODEL", "x-ai/grok-4"),
    "reasoning_enabled": _get_bool("REASONING_ENABLED", False),
    
    # 运行时配置
    "assets": _get_env("ASSETS"),           # "BTC ETH SOL"
    "interval": _get_env("INTERVAL"),       # "5m", "1h", "4h"
    "trading_mode": _get_env("TRADING_MODE", "auto")
}
```

### 环境变量清单

| 变量名 | 必需 | 默认值 | 说明 |
|--------|------|--------|------|
| `TAAPI_API_KEY` | 是 | - | TAAPI技术指标API密钥 |
| `HYPERLIQUID_PRIVATE_KEY` | 是* | - | Hyperliquid私钥 |
| `MNEMONIC` | 是* | - | 或使用助记词 |
| `OPENROUTER_API_KEY` | 是 | - | OpenRouter API密钥 |
| `LLM_MODEL` | 否 | `x-ai/grok-4` | LLM模型ID |
| `ASSETS` | 否 | - | 交易资产列表 |
| `INTERVAL` | 否 | - | 交易间隔 |
| `TRADING_MODE` | 否 | `auto` | 交易模式 |

> [!note] *二选一

---

## 6. TradeProposal (trade_proposal.py)

> [!info] 文件位置
> `src/backend/models/trade_proposal.py`

### 数据类定义

```python
@dataclass
class TradeProposal:
    """AI生成的交易提案，等待用户审批"""
    
    # 标识
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    
    # 交易参数
    asset: str = ""
    action: str = ""  # "buy" / "sell" / "close"
    entry_price: float = 0.0
    tp_price: Optional[float] = None
    sl_price: Optional[float] = None
    size: float = 0.0
    allocation: float = 0.0
    
    # AI分析
    confidence: float = 0.0
    risk_reward: Optional[float] = None
    rationale: str = ""
    
    # 状态
    status: str = "pending"  # pending/approved/rejected/executed/failed
```

### 状态管理方法

```python
def approve(self) -> bool:
    """批准提案"""
    if self.status != "pending":
        return False
    self.status = "approved"
    self.approved_at = datetime.now(UTC)
    return True

def reject(self, reason: Optional[str] = None) -> bool:
    """拒绝提案"""
    if self.status != "pending":
        return False
    self.status = "rejected"
    self.execution_error = reason
    return True

def mark_executed(self, execution_price: float):
    """标记已执行"""
    self.status = "executed"
    self.execution_price = execution_price
```

### 计算属性

```python
@property
def potential_gain(self) -> Optional[float]:
    """计算潜在收益百分比"""
    if not self.tp_price or not self.entry_price:
        return None
    if self.action == "buy":
        return ((self.tp_price - self.entry_price) / self.entry_price) * 100
    elif self.action == "sell":
        return ((self.entry_price - self.tp_price) / self.entry_price) * 100

@property
def potential_loss(self) -> Optional[float]:
    """计算潜在亏损百分比"""
    # 类似逻辑...
```

---

## 相关文档

- [[../architecture/system-architecture|系统架构设计]]
- [[../architecture/data-flow|数据流设计]]
- [[../api/hyperliquid-api|Hyperliquid API设计]]
- [[../api/taapi-api|TAAPI API设计]]
- [[../api/llm-integration|LLM集成设计]]