---
title: 系统架构设计
date: 2026-04-06
tags:
  - 架构设计
  - 系统设计
parent: "[[../README|设计文档首页]]"
---

# 系统架构设计

> [!abstract] 文档概述
> 本文档描述 nof1.ai Alpha Arena 项目的系统架构设计，包括分层架构、模块依赖、组件交互等核心设计要素。

## 整体架构

系统采用**六层架构**设计，从上到下依次为：GUI层、服务层、引擎层、代理层、API层、数据层。

```mermaid
graph TB
    subgraph GUI层["🖥️ GUI层 (NiceGUI)"]
        MAIN["main.py<br/>应用入口"]
        APP["app.py<br/>应用创建"]
        PAGES["Pages<br/>Dashboard/Positions/History/Market/Settings"]
        COMP["Components<br/>Header/Sidebar"]
    end

    subgraph 服务层["⚙️ 服务层"]
        BOTSVC["BotService<br/>生命周期管理"]
        STATE["StateManager<br/>UI状态管理"]
    end

    subgraph 引擎层["🔧 引擎层"]
        ENGINE["TradingBotEngine<br/>交易主循环"]
    end

    subgraph 代理层["🧠 代理层"]
        AGENT["TradingAgent<br/>LLM决策代理"]
    end

    subgraph API层["🔌 API层"]
        HL["HyperliquidAPI<br/>交易所接口"]
        TAAPI["TAAPIClient<br/>技术指标接口"]
    end

    subgraph 数据层["🗄️ 数据层"]
        DBM["DatabaseManager"]
        DB[("SQLite<br/>bot.db")]
        JSONL["diary.jsonl"]
    end

    MAIN --> APP
    APP --> PAGES
    APP --> COMP
    PAGES --> BOTSVC
    BOTSVC --> STATE
    BOTSVC --> ENGINE
    ENGINE --> AGENT
    ENGINE --> HL
    ENGINE --> TAAPI
    ENGINE --> DBM
    DBM --> DB
    ENGINE -.->|日志| JSONL
```

---

## 分层架构详解

### 1. GUI层 (Presentation Layer)

> [!info] 职责
> 负责用户界面渲染、用户交互处理、页面导航管理。

#### 核心组件

| 组件 | 文件路径 | 职责 |
|------|----------|------|
| 应用入口 | `main.py` | NiceGUI应用启动、信号处理、清理逻辑 |
| 应用创建 | `src/gui/app.py` | 页面注册、导航逻辑、全局样式 |
| 页面组件 | `src/gui/pages/*.py` | 各功能页面实现 |
| UI组件 | `src/gui/components/*.py` | Header、Sidebar等可复用组件 |

#### 技术选型

- **NiceGUI**: 基于FastAPI + Vue的Python GUI框架
- **pywebview**: 原生桌面窗口渲染
- **Plotly**: 数据可视化图表

#### 页面结构

```mermaid
graph LR
    subgraph 页面导航
        DASH["📊 Dashboard"] 
        REC["🤖 Recommendations"]
        POS["💼 Positions"]
        HIST["📜 History"]
        MKT["📈 Market"]
        REAS["🧠 Reasoning"]
        SET["⚙️ Settings"]
    end
    
    APP["app.py"] --> DASH
    APP --> REC
    APP --> POS
    APP --> HIST
    APP --> MKT
    APP --> REAS
    APP --> SET
```

---

### 2. 服务层 (Service Layer)

> [!info] 职责
> 作为GUI层与引擎层的中间层，管理Bot生命周期，处理数据转换，协调状态同步。

#### 核心组件

| 组件 | 文件路径 | 职责 |
|------|----------|------|
| BotService | `src/gui/services/bot_service.py` | Bot启停控制、配置管理、事件处理 |
| StateManager | `src/gui/services/state_manager.py` | 响应式状态管理、UI数据绑定 |

#### BotService 核心接口

```python
class BotService:
    # 生命周期管理
    async def start(assets, interval) -> None
    async def stop() -> None
    def is_running() -> bool
    
    # 数据访问
    def get_state() -> BotState
    def get_equity_history(limit) -> List[Dict]
    def get_trade_history(asset, action, limit) -> List[Dict]
    
    # 手动交易
    async def close_position(asset) -> bool
    def approve_proposal(proposal_id) -> bool
    def reject_proposal(proposal_id, reason) -> bool
    
    # 配置管理
    async def update_config(config) -> bool
    async def get_current_config() -> Dict
```

#### 回调机制

```mermaid
sequenceDiagram
    participant GUI as GUI层
    participant SVC as BotService
    participant ENG as TradingBotEngine
    
    GUI->>SVC: start()
    SVC->>ENG: 创建引擎(callbacks)
    ENG-->>SVC: on_state_update(state)
    SVC-->>GUI: StateManager.update()
    ENG-->>SVC: on_trade_executed(trade)
    SVC-->>GUI: 添加事件到feed
    ENG-->>SVC: on_error(error)
    SVC-->>GUI: 显示错误信息
```

---

### 3. 引擎层 (Engine Layer)

> [!info] 职责
> 核心交易逻辑执行，管理交易主循环，协调各API调用，处理交易执行。

#### 核心组件

| 组件 | 文件路径 | 职责 |
|------|----------|------|
| TradingBotEngine | `src/backend/bot_engine.py` | 主交易循环、状态管理、交易执行 |

#### 主循环阶段

引擎主循环分为**12个阶段**：

```mermaid
graph TD
    S[开始循环] --> P1[Phase 1: 获取账户状态]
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
    P12 --> S
```

详细流程见 [[data-flow|数据流设计]]。

#### 状态管理

```python
@dataclass
class BotState:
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

---

### 4. 代理层 (Agent Layer)

> [!info] 职责
> 封装LLM交互逻辑，构建提示词，解析结构化输出，处理工具调用。

#### 核心组件

| 组件 | 文件路径 | 职责 |
|------|----------|------|
| TradingAgent | `src/backend/agent/decision_maker.py` | LLM提示词构建、JSON输出解析、工具调用 |

#### 决策流程

```mermaid
sequenceDiagram
    participant ENG as TradingBotEngine
    participant AGT as TradingAgent
    participant OR as OpenRouter API
    participant TAAPI as TAAPI (工具调用)
    
    ENG->>AGT: decide_trade(assets, context)
    AGT->>AGT: 构建系统提示词
    AGT->>AGT: 构建用户消息
    AGT->>OR: POST /chat/completions
    
    alt 需要工具调用
        OR-->>AGT: tool_calls请求
        AGT->>TAAPI: fetch_taapi_indicator
        TAAPI-->>AGT: 指标数据
        AGT->>OR: 继续对话(工具结果)
    end
    
    OR-->>AGT: 结构化JSON响应
    AGT->>AGT: 解析/验证输出
    AGT-->>ENG: {reasoning, trade_decisions}
```

详细设计见 [[../api/llm-integration|LLM集成设计]]。

---

### 5. API层 (API Layer)

> [!info] 职责
> 封装外部API交互，提供统一接口，处理重试逻辑、缓存、速率限制。

#### 核心组件

| 组件 | 文件路径 | 职责 |
|------|----------|------|
| HyperliquidAPI | `src/backend/trading/hyperliquid_api.py` | 交易所SDK封装、订单管理 |
| TAAPIClient | `src/backend/indicators/taapi_client.py` | 技术指标获取、批量请求、缓存 |

#### API封装设计

```mermaid
graph LR
    subgraph HyperliquidAPI
        HL_AUTH[认证管理]
        HL_TRADE[交易执行]
        HL_QUERY[状态查询]
        HL_RETRY[重试机制]
    end
    
    subgraph TAAPIClient
        TA_BULK[批量请求]
        TA_CACHE[缓存层]
        TA_RATE[速率限制]
    end
    
    ENGINE[TradingBotEngine] --> HL_TRADE
    ENGINE --> HL_QUERY
    ENGINE --> TA_BULK
    
    HL_TRADE --> HL_RETRY
    HL_QUERY --> HL_RETRY
    TA_BULK --> TA_RATE
    TA_BULK --> TA_CACHE
```

详细设计见：
- [[../api/hyperliquid-api|Hyperliquid API设计]]
- [[../api/taapi-api|TAAPI API设计]]

---

### 6. 数据层 (Data Layer)

> [!info] 职责
> 数据持久化、数据查询、数据迁移。

#### 核心组件

| 组件 | 文件路径 | 职责 |
|------|----------|------|
| DatabaseManager | `src/database/db_manager.py` | 数据库CRUD操作、会话管理 |
| Models | `src/database/models.py` | SQLAlchemy模型定义 |

#### 数据存储架构

```mermaid
graph TB
    subgraph SQLAlchemy ORM
        MODELS["Models<br/>Trade/Position/DiaryEntry<br/>BotState/TradeProposal/MarketData"]
        DBM["DatabaseManager"]
    end
    
    subgraph 存储
        SQLITE[("SQLite<br/>data/bot.db")]
        JSONL["JSONL<br/>data/diary.jsonl"]
    end
    
    ENGINE[TradingBotEngine] --> DBM
    DBM --> MODELS
    MODELS --> SQLITE
    ENGINE -.->|日志| JSONL
```

详细设计见 [[../database/database-design|数据库设计]]。

---

## 模块依赖关系

```mermaid
graph BT
    subgraph 数据层
        MODELS[models.py]
        DBM[db_manager.py]
    end
    
    subgraph API层
        HL[hyperliquid_api.py]
        TAAPI[taapi_client.py]
        CACHE[taapi_cache.py]
    end
    
    subgraph 代理层
        AGENT[decision_maker.py]
    end
    
    subgraph 引擎层
        ENGINE[bot_engine.py]
        CONFIG[config_loader.py]
    end
    
    subgraph 服务层
        BOTSVC[bot_service.py]
        STATE[state_manager.py]
    end
    
    subgraph GUI层
        APP[app.py]
        PAGES[pages/*.py]
    end
    
    DBM --> MODELS
    ENGINE --> AGENT
    ENGINE --> HL
    ENGINE --> TAAPI
    ENGINE --> DBM
    ENGINE --> CONFIG
    TAAPI --> CACHE
    TAAPI --> CONFIG
    AGENT --> TAAPI
    AGENT --> CONFIG
    BOTSVC --> ENGINE
    BOTSVC --> STATE
    APP --> BOTSVC
    PAGES --> BOTSVC
```

---

## 交易模式设计

系统支持两种交易模式：

### Auto模式（自动执行）

```mermaid
sequenceDiagram
    participant AI as LLM
    participant ENG as Engine
    participant HL as Hyperliquid
    
    AI->>ENG: 决策: BUY BTC
    ENG->>HL: place_buy_order()
    HL-->>ENG: 订单确认
    ENG->>HL: place_take_profit()
    ENG->>HL: place_stop_loss()
    ENG->>ENG: 更新active_trades
    ENG->>ENG: 写入diary.jsonl
```

### Manual模式（人工审批）

```mermaid
sequenceDiagram
    participant AI as LLM
    participant ENG as Engine
    participant SVC as BotService
    participant GUI as 用户界面
    participant HL as Hyperliquid
    
    AI->>ENG: 决策: BUY BTC
    ENG->>ENG: 创建TradeProposal
    ENG->>SVC: 更新pending_proposals
    SVC->>GUI: 显示待审批提案
    GUI->>SVC: 用户批准
    SVC->>ENG: approve_proposal()
    ENG->>HL: 执行交易
    HL-->>ENG: 订单确认
```

---

## 设计原则

> [!tip] 架构设计原则
> 1. **分层解耦** - 各层职责明确，通过接口通信
> 2. **回调机制** - 引擎与GUI通过回调通信，避免紧耦合
> 3. **异步优先** - 核心操作使用async/await，提高并发性能
> 4. **错误隔离** - API调用失败不影响主循环运行
> 5. **可配置性** - 关键参数通过环境变量配置

---

## 相关文档

- [[data-flow|数据流设计]]
- [[../modules/backend-modules|后端模块详解]]
- [[../modules/gui-modules|GUI模块详解]]
- [[../database/database-design|数据库设计]]