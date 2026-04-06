---
title: 数据流设计
date: 2026-04-06
tags:
  - 数据流
  - 流程设计
parent: "[[system-architecture|系统架构设计]]"
---

# 数据流设计

> [!abstract] 文档概述
> 本文档详细描述 `TradingBotEngine` 主循环的12个阶段流程，以及系统中的数据流向和状态同步机制。

## 主循环概览

TradingBotEngine 的核心是 `_main_loop()` 方法，位于 `src/backend/bot_engine.py` 第155-586行。

```mermaid
flowchart TB
    START([开始]) --> INIT[初始化]
    INIT --> LOOP{循环运行?}
    
    subgraph 主循环
        LOOP --> P1[Phase 1: 获取账户状态]
        P1 --> P2[Phase 2: 丰富持仓信息]
        P2 --> P3[Phase 3: 加载交易日记]
        P3 --> P4[Phase 4: 获取挂单]
        P4 --> P5[Phase 5: 协调活跃交易]
        P5 --> P6[Phase 6: 获取成交记录]
        P6 --> P7[Phase 7: 构建Dashboard数据]
        P7 --> P8[Phase 8: 获取市场数据]
        P8 --> P9[Phase 9: 构建LLM上下文]
        P9 --> P10[Phase 10: 获取LLM决策]
        P10 --> P11[Phase 11: 执行交易/创建提案]
        P11 --> P12[Phase 12: 等待下一周期]
        P12 --> LOOP
    end
    
    LOOP -->|停止| CLEANUP[清理资源]
    CLEANUP --> END([结束])
```

---

## Phase 1: 获取账户状态

> [!info] 源码位置
> `bot_engine.py` 第166-183行

### 功能描述

从Hyperliquid交易所获取用户账户状态，包括余额、总权益、持仓信息。

### 数据流

```mermaid
sequenceDiagram
    participant ENG as TradingBotEngine
    participant HL as HyperliquidAPI
    participant HLEX as Hyperliquid交易所
    
    ENG->>HL: get_user_state()
    HL->>HLEX: POST /info
    HLEX-->>HL: {balance, accountValue, assetPositions}
    HL-->>ENG: {balance, total_value, positions}
    
    Note over ENG: 计算收益率
    ENG->>ENG: total_return_pct = (total_value - initial) / initial * 100
    ENG->>ENG: sharpe_ratio = _calculate_sharpe(trade_log)
```

### 关键代码

```python
# 获取账户状态
state = await self.hyperliquid.get_user_state()
balance = state['balance']
total_value = state['total_value']

# 计算收益率
total_return_pct = ((total_value - initial_balance) / initial_balance) * 100
sharpe_ratio = self._calculate_sharpe(self.trade_log)
```

### 输出数据

| 字段 | 类型 | 说明 |
|------|------|------|
| `balance` | float | 可提取余额 |
| `total_value` | float | 账户总权益 |
| `total_return_pct` | float | 总收益率(%) |
| `sharpe_ratio` | float | 夏普比率 |

---

## Phase 2: 丰富持仓信息

> [!info] 源码位置
> `bot_engine.py` 第185-203行

### 功能描述

为每个持仓获取当前价格，计算未实现盈亏。

### 数据流

```mermaid
graph LR
    POS[原始持仓] --> LOOP{遍历持仓}
    LOOP --> GET[获取当前价格]
    GET --> CALC[计算PnL]
    CALC --> BUILD[构建enriched_position]
    BUILD --> LIST[enriched_positions列表]
    LIST --> LOOP
```

### 关键代码

```python
for pos in state['positions']:
    symbol = pos.get('coin')
    current_price = await self.hyperliquid.get_current_price(symbol)
    enriched_positions.append({
        'symbol': symbol,
        'quantity': float(pos.get('szi', 0) or 0),
        'entry_price': float(pos.get('entryPx', 0) or 0),
        'current_price': current_price,
        'liquidation_price': float(pos.get('liquidationPx', 0) or 0),
        'unrealized_pnl': pos.get('pnl', 0.0),
        'leverage': pos.get('leverage', {}).get('value', 1)
    })
```

---

## Phase 3: 加载交易日记

> [!info] 源码位置
> `bot_engine.py` 第205-206行

### 功能描述

从 `diary.jsonl` 加载最近的交易决策记录，用于提供历史上下文。

### 数据流

```mermaid
graph LR
    FILE["data/diary.jsonl"] --> READ[读取文件]
    READ --> PARSE[解析JSON行]
    PARSE --> FILTER[取最近10条]
    FILTER --> LIST[recent_diary列表]
```

### 输出格式

```json
[
  {
    "timestamp": "2026-04-06T10:30:00Z",
    "asset": "BTC",
    "action": "buy",
    "rationale": "技术面突破确认...",
    "entry_price": 67500.0
  }
]
```

---

## Phase 4: 获取挂单

> [!info] 源码位置
> `bot_engine.py` 第208-232行

### 功能描述

获取当前所有未成交订单，包括限价单和触发单。

### 数据流

```mermaid
sequenceDiagram
    participant ENG as Engine
    participant HL as HyperliquidAPI
    
    ENG->>HL: get_open_orders()
    HL-->>ENG: 订单列表
    
    loop 遍历订单
        ENG->>ENG: 解析订单类型
        ENG->>ENG: 提取触发价格(如有)
        ENG->>ENG: 构建标准化订单对象
    end
```

### 输出数据结构

```python
{
    'coin': 'BTC',
    'oid': 123456,
    'is_buy': True,
    'size': 0.01,
    'price': 67000.0,
    'trigger_price': None,  # 限价单为None
    'order_type': 'limit'   # 或 'trigger'
}
```

---

## Phase 5: 协调活跃交易

> [!info] 源码位置
> `bot_engine.py` 第234-235行，调用 `_reconcile_active_trades()`

### 功能描述

将本地 `active_trades` 列表与交易所实际状态同步，清理已关闭的仓位对应的跟踪记录。

### 数据流

```mermaid
graph TB
    LOCAL["本地 active_trades"]
    EXCHANGE["交易所 positions + orders"]
    
    LOCAL --> DIFF{对比差异}
    EXCHANGE --> DIFF
    
    DIFF --> REMOVE["移除已平仓交易"]
    DIFF --> KEEP["保留活跃交易"]
    
    REMOVE --> WRITE["写入日记: reconcile"]
```

### 关键逻辑

```python
async def _reconcile_active_trades(self, positions, open_orders):
    exchange_assets = {pos.get('coin') for pos in positions}
    order_assets = {o.get('coin') for o in open_orders}
    tracked_assets = exchange_assets | order_assets
    
    removed = []
    for trade in self.active_trades[:]:
        if trade['asset'] not in tracked_assets:
            self.active_trades.remove(trade)
            removed.append(trade['asset'])
```

---

## Phase 6: 获取成交记录

> [!info] 源码位置
> `bot_engine.py` 第237-254行

### 功能描述

获取最近50笔成交记录，用于状态更新和交易确认。

### 数据流

```mermaid
sequenceDiagram
    participant ENG as Engine
    participant HL as HyperliquidAPI
    
    ENG->>HL: get_recent_fills(limit=50)
    HL-->>ENG: 成交列表
    
    loop 处理最近20笔
        ENG->>ENG: 转换时间戳
        ENG->>ENG: 标准化字段
    end
```

---

## Phase 7: 构建Dashboard数据

> [!info] 源码位置
> `bot_engine.py` 第256-267行

### 功能描述

汇总前6个阶段的数据，构建用于LLM上下文和UI展示的Dashboard对象。

### 数据结构

```python
dashboard = {
    'total_return_pct': total_return_pct,
    'balance': balance,
    'account_value': total_value,
    'sharpe_ratio': sharpe_ratio,
    'positions': enriched_positions,
    'active_trades': self.active_trades,
    'open_orders': open_orders,
    'recent_diary': recent_diary,
    'recent_fills': recent_fills
}
```

---

## Phase 8: 获取市场数据

> [!info] 源码位置
> `bot_engine.py` 第269-345行

### 功能描述

为每个配置的资产获取：
1. 当前价格
2. 未平仓合约(OI)
3. 资金费率
4. 技术指标（通过TAAPI批量请求）

### 数据流

```mermaid
sequenceDiagram
    participant ENG as Engine
    participant HL as HyperliquidAPI
    participant TA as TAAPIClient
    
    loop 遍历资产
        ENG->>HL: get_current_price(asset)
        ENG->>HL: get_open_interest(asset)
        ENG->>HL: get_funding_rate(asset)
        
        ENG->>TA: fetch_asset_indicators(asset)
        Note over TA: 批量获取5m+4h指标
        TA-->>ENG: {5m: {...}, 4h: {...}}
        
        Note over ENG: 等待15秒(速率限制)
    end
```

### 技术指标获取详情

```mermaid
graph TB
    subgraph "5m时间框架"
        EMA20_5m["EMA20 (5个点)"]
        MACD_5m["MACD (5个点)"]
        RSI7_5m["RSI7 (5个点)"]
        RSI14_5m["RSI14 (5个点)"]
    end
    
    subgraph "4h时间框架"
        EMA20_4h["EMA20"]
        EMA50_4h["EMA50"]
        ATR3_4h["ATR(3)"]
        ATR14_4h["ATR(14)"]
        MACD_4h["MACD (5个点)"]
        RSI14_4h["RSI14 (5个点)"]
    end
    
    BULK1["Bulk请求 5m"] --> EMA20_5m
    BULK1 --> MACD_5m
    BULK1 --> RSI7_5m
    BULK1 --> RSI14_5m
    
    WAIT["等待15秒"] --> BULK2
    
    BULK2["Bulk请求 4h"] --> EMA20_4h
    BULK2 --> EMA50_4h
    BULK2 --> ATR3_4h
    BULK2 --> ATR14_4h
    BULK2 --> MACD_4h
    BULK2 --> RSI14_4h
```

### 输出数据结构

```python
market_section = {
    "asset": "BTC",
    "current_price": 67500.0,
    "intraday": {
        "ema20": [67400, 67450, ...],  # 5个点
        "macd": [12.5, 13.2, ...],
        "rsi7": [58.2, 59.1, ...],
        "rsi14": [55.3, 56.0, ...]
    },
    "long_term": {
        "ema20": 67200.0,
        "ema50": 66500.0,
        "atr3": 850.0,
        "atr14": 920.0,
        "macd_series": [...],
        "rsi_series": [...]
    },
    "open_interest": 15000000000,
    "funding_rate": 0.0001,
    "funding_annualized_pct": 8.76
}
```

---

## Phase 9: 构建LLM上下文

> [!info] 源码位置
> `bot_engine.py` 第346-366行

### 功能描述

将Dashboard数据和市场数据打包成JSON格式，作为LLM的输入上下文。

### 数据结构

```python
context_payload = {
    "invocation": {
        "count": 42,
        "current_time": "2026-04-06T10:30:00Z"
    },
    "account": {
        "total_return_pct": 12.5,
        "balance": 11250.0,
        "account_value": 12000.0,
        "sharpe_ratio": 1.2,
        "positions": [...],
        "active_trades": [...],
        ...
    },
    "market_data": [
        {...},  # BTC数据
        {...}   # ETH数据
    ],
    "instructions": {
        "assets": ["BTC", "ETH"],
        "note": "Follow the system prompt guidelines strictly"
    }
}
```

### 日志记录

上下文会写入 `data/prompts.log` 用于调试：

```python
with open("data/prompts.log", "a", encoding="utf-8") as f:
    f.write(f"\n{'='*80}\n")
    f.write(f"Invocation {self.invocation_count} - {datetime.now(UTC).isoformat()}\n")
    f.write(context + "\n")
```

---

## Phase 10: 获取LLM决策

> [!info] 源码位置
> `bot_engine.py` 第368-401行

### 功能描述

调用 `TradingAgent.decide_trade()` 获取LLM的交易决策。

### 数据流

```mermaid
sequenceDiagram
    participant ENG as Engine
    participant AGT as TradingAgent
    participant OR as OpenRouter
    
    ENG->>AGT: decide_trade(assets, context)
    AGT->>AGT: 构建系统提示词
    AGT->>OR: POST /chat/completions
    
    alt 需要工具调用
        OR-->>AGT: tool_calls
        AGT->>AGT: 执行工具
        AGT->>OR: 继续对话
    end
    
    OR-->>AGT: JSON响应
    AGT-->>ENG: {reasoning, trade_decisions}
    
    alt 输出无效
        ENG->>AGT: 重试(strict_context)
        AGT-->>ENG: 修正后的决策
    end
```

### 输出格式

```json
{
  "reasoning": "BTC突破EMA20阻力位，MACD金叉确认，RSI未超买，建议轻仓做多...",
  "trade_decisions": [
    {
      "asset": "BTC",
      "action": "buy",
      "allocation_usd": 500.0,
      "tp_price": 69000.0,
      "sl_price": 66500.0,
      "exit_plan": "若4h收盘跌破EMA50则平仓",
      "rationale": "技术面突破确认，风险回报比2.5:1"
    }
  ]
}
```

---

## Phase 11: 执行交易/创建提案

> [!info] 源码位置
> `bot_engine.py` 第403-571行

### 功能描述

根据交易模式和决策结果，执行交易（Auto模式）或创建提案（Manual模式）。

### Auto模式流程

```mermaid
sequenceDiagram
    participant ENG as Engine
    participant HL as HyperliquidAPI
    
    ENG->>ENG: 解析决策
    ENG->>HL: place_buy_order/place_sell_order()
    HL-->>ENG: 订单确认
    
    ENG->>HL: place_take_profit()
    ENG->>HL: place_stop_loss()
    
    ENG->>ENG: 更新active_trades
    ENG->>ENG: 写入diary.jsonl
    ENG->>ENG: 触发on_trade_executed回调
```

### Manual模式流程

```mermaid
sequenceDiagram
    participant ENG as Engine
    participant SVC as BotService
    participant GUI as 用户界面
    
    ENG->>ENG: 创建TradeProposal对象
    ENG->>ENG: 添加到pending_proposals
    ENG->>SVC: 更新state.pending_proposals
    SVC->>GUI: 显示待审批提案
    
    Note over GUI: 用户审批
    GUI->>SVC: approve_proposal(id)
    SVC->>ENG: 执行交易
```

### 关键代码

```python
if self.trading_mode == "manual":
    # 创建提案
    proposal = TradeProposal(
        asset=asset,
        action=action,
        confidence=confidence,
        risk_reward=risk_reward,
        entry_price=current_price,
        tp_price=tp_price,
        sl_price=sl_price,
        size=size,
        allocation=allocation,
        rationale=rationale
    )
    self.pending_proposals.append(proposal)
else:
    # 自动执行
    order_result = await self.hyperliquid.place_buy_order(asset, amount)
```

---

## Phase 12: 等待下一周期

> [!info] 源码位置
> `bot_engine.py` 第586行

### 功能描述

根据配置的间隔时间休眠，等待下一个交易周期。

### 间隔转换

```python
def _get_interval_seconds(self) -> int:
    if self.interval.endswith('m'):
        return int(self.interval[:-1]) * 60
    elif self.interval.endswith('h'):
        return int(self.interval[:-1]) * 3600
    elif self.interval.endswith('d'):
        return int(self.interval[:-1]) * 86400
    return 300  # 默认5分钟
```

---

## 状态同步机制

### 回调驱动更新

```mermaid
sequenceDiagram
    participant ENG as TradingBotEngine
    participant SVC as BotService
    participant STATE as StateManager
    participant GUI as 用户界面
    
    loop 主循环
        ENG->>ENG: 更新BotState
        ENG->>SVC: on_state_update(state)
        SVC->>STATE: update(state)
        STATE->>GUI: 触发UI更新
    end
```

### 状态更新频率

| 数据类型 | 更新时机 | 缓存策略 |
|----------|----------|----------|
| 账户余额 | 每周期 | 无缓存 |
| 持仓信息 | 每周期 | 无缓存 |
| 市场价格 | 每周期 | 无缓存 |
| 技术指标 | 每周期 | 60秒缓存 |
| LLM决策 | 每周期 | 无缓存 |

---

## 错误处理流程

```mermaid
flowchart TB
    TRY[尝试执行] --> CHECK{成功?}
    CHECK -->|是| CONTINUE[继续下一阶段]
    CHECK -->|否| LOG[记录错误日志]
    LOG --> UPDATE[更新state.error]
    UPDATE --> CALLBACK[触发on_error回调]
    CALLBACK --> SLEEP[等待下一周期]
    SLEEP --> TRY
```

### 错误处理代码

```python
try:
    # 阶段执行...
except Exception as e:
    self.logger.error(f"Error in main loop iteration: {e}", exc_info=True)
    self.state.error = str(e)
    if self.on_error:
        self.on_error(str(e))
```

---

## 相关文档

- [[system-architecture|系统架构设计]]
- [[../modules/backend-modules|后端模块详解]]
- [[../api/llm-integration|LLM集成设计]]