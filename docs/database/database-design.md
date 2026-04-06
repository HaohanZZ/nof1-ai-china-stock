---
title: 数据库设计
date: 2026-04-06
tags:
  - 数据库设计
  - ER图
parent: "[[../README|设计文档首页]]"
---

# 数据库设计

> [!abstract] 文档概述
> 本文档描述系统的数据库设计，包括ER图、表结构、索引设计和数据迁移策略。

## 数据库概述

- **数据库类型**: SQLite
- **ORM框架**: SQLAlchemy
- **文件位置**: `data/bot.db`

---

## ER图

```mermaid
erDiagram
    TRADES ||--o{ POSITIONS : "has"
    TRADES ||--o{ DIARY_ENTRIES : "logs"
    TRADES ||--o{ TRADE_PROPOSALS : "from"
    POSITIONS ||--|| TRADES : "associated_with"
    DIARY_ENTRIES ||--o| TRADES : "references"
    TRADE_PROPOSALS ||--o| TRADES : "executes_as"
    
    TRADES {
        int id PK
        string asset
        string action
        datetime entry_timestamp
        float entry_price
        float entry_size
        float entry_value
        datetime exit_timestamp
        float exit_price
        float exit_value
        float realized_pnl
        float realized_pnl_pct
        float leverage
        float stop_loss
        float take_profit
        string llm_model
        text rationale
        string order_id
        string status
    }
    
    POSITIONS {
        int id PK
        string asset UK
        string side
        float size
        float entry_price
        float current_price
        float liquidation_price
        float unrealized_pnl
        float unrealized_pnl_pct
        float leverage
        float margin
        int trade_id FK
        datetime opened_at
    }
    
    DIARY_ENTRIES {
        int id PK
        datetime timestamp
        string asset
        string action
        text rationale
        string llm_model
        text reasoning_tokens
        float price
        text indicators
        int trade_id FK
    }
    
    BOT_STATES {
        int id PK
        datetime timestamp
        float balance
        float total_value
        float equity
        float total_return_pct
        float sharpe_ratio
        int open_positions_count
        float total_position_value
        int total_trades
        int winning_trades
        int losing_trades
        float win_rate
        float max_drawdown
        float profit_factor
        boolean is_running
        string trading_mode
    }
    
    TRADE_PROPOSALS {
        int id PK
        string asset
        string action
        datetime proposed_at
        float size
        float price
        float stop_loss
        float take_profit
        float leverage
        text rationale
        string llm_model
        float confidence
        string status
        datetime reviewed_at
        string rejection_reason
        datetime executed_at
        float execution_price
        int trade_id FK
    }
    
    MARKET_DATA {
        int id PK
        string asset
        datetime timestamp
        string interval
        float open
        float high
        float low
        float close
        float volume
        float open_interest
        float funding_rate
        text indicators
    }
```

---

## 表结构详解

### trades 表

> [!info] 用途
> 存储所有已执行交易的历史记录，包括开仓和平仓详情。

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| `id` | INTEGER | PK, AUTO | 主键 |
| `asset` | VARCHAR(20) | NOT NULL, IDX | 资产代码 (BTC, ETH, SOL) |
| `action` | VARCHAR(10) | NOT NULL, IDX | 操作类型 (buy, sell) |
| `entry_timestamp` | DATETIME | NOT NULL, IDX | 入场时间 |
| `entry_price` | FLOAT | NOT NULL | 入场价格 |
| `entry_size` | FLOAT | NOT NULL | 仓位大小(资产单位) |
| `entry_value` | FLOAT | NOT NULL | 入场价值(USD) |
| `exit_timestamp` | DATETIME | NULL | 出场时间 |
| `exit_price` | FLOAT | NULL | 出场价格 |
| `exit_value` | FLOAT | NULL | 出场价值(USD) |
| `realized_pnl` | FLOAT | NULL | 已实现盈亏(USD) |
| `realized_pnl_pct` | FLOAT | NULL | 已实现盈亏(%) |
| `leverage` | FLOAT | DEFAULT 1.0 | 杠杆倍数 |
| `stop_loss` | FLOAT | NULL | 止损价格 |
| `take_profit` | FLOAT | NULL | 止盈价格 |
| `llm_model` | VARCHAR(100) | NULL | 使用的LLM模型 |
| `rationale` | TEXT | NULL | AI决策理由 |
| `reasoning_tokens` | TEXT | NULL | 完整推理链(JSON) |
| `order_id` | VARCHAR(100) | NULL | Hyperliquid订单ID |
| `fill_count` | INTEGER | DEFAULT 1 | 成交次数 |
| `status` | VARCHAR(20) | DEFAULT 'open', IDX | 状态 (open, closed, cancelled) |
| `created_at` | DATETIME | DEFAULT NOW | 创建时间 |
| `updated_at` | DATETIME | ON UPDATE NOW | 更新时间 |

**索引**:
- `idx_trade_asset_timestamp` ON (asset, entry_timestamp)
- `idx_trade_status_timestamp` ON (status, entry_timestamp)

---

### positions 表

> [!info] 用途
> 存储当前活跃持仓，与交易所账户状态实时同步。

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| `id` | INTEGER | PK, AUTO | 主键 |
| `asset` | VARCHAR(20) | NOT NULL, UK, IDX | 资产代码(唯一) |
| `side` | VARCHAR(10) | NOT NULL | 方向 (long, short) |
| `size` | FLOAT | NOT NULL | 仓位大小 |
| `entry_price` | FLOAT | NOT NULL | 入场价格 |
| `current_price` | FLOAT | NOT NULL | 当前价格 |
| `liquidation_price` | FLOAT | NULL | 强平价格 |
| `unrealized_pnl` | FLOAT | NOT NULL | 未实现盈亏(USD) |
| `unrealized_pnl_pct` | FLOAT | NOT NULL | 未实现盈亏(%) |
| `leverage` | FLOAT | DEFAULT 1.0 | 杠杆倍数 |
| `margin` | FLOAT | NOT NULL | 保证金 |
| `trade_id` | INTEGER | FK | 关联交易ID |
| `opened_at` | DATETIME | NOT NULL, IDX | 开仓时间 |
| `updated_at` | DATETIME | ON UPDATE NOW | 更新时间 |

---

### diary_entries 表

> [!info] 用途
> 记录所有AI决策，包括未执行的HOLD操作，用于历史分析和策略复盘。

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| `id` | INTEGER | PK, AUTO | 主键 |
| `timestamp` | DATETIME | NOT NULL, IDX | 决策时间 |
| `asset` | VARCHAR(20) | NOT NULL, IDX | 资产代码 |
| `action` | VARCHAR(10) | NOT NULL, IDX | 决策动作 (hold, buy, sell) |
| `rationale` | TEXT | NOT NULL | AI决策理由 |
| `llm_model` | VARCHAR(100) | NULL | 使用的LLM模型 |
| `reasoning_tokens` | TEXT | NULL | 完整推理链 |
| `price` | FLOAT | NULL | 决策时价格 |
| `indicators` | TEXT | NULL | 指标快照(JSON) |
| `trade_id` | INTEGER | FK | 关联交易ID(如有) |
| `created_at` | DATETIME | DEFAULT NOW | 创建时间 |

**索引**:
- `idx_diary_asset_timestamp` ON (asset, timestamp)
- `idx_diary_action_timestamp` ON (action, timestamp)

---

### bot_states 表

> [!info] 用途
> 定期保存Bot状态快照，用于权益曲线绘制和性能分析。

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| `id` | INTEGER | PK, AUTO | 主键 |
| `timestamp` | DATETIME | NOT NULL, IDX | 快照时间 |
| `balance` | FLOAT | NOT NULL | 账户余额 |
| `total_value` | FLOAT | NOT NULL | 账户总价值 |
| `equity` | FLOAT | NOT NULL | 净值 |
| `total_return_pct` | FLOAT | NOT NULL | 总收益率(%) |
| `daily_return_pct` | FLOAT | NULL | 日收益率(%) |
| `sharpe_ratio` | FLOAT | NULL | 夏普比率 |
| `open_positions_count` | INTEGER | DEFAULT 0 | 持仓数量 |
| `total_position_value` | FLOAT | DEFAULT 0 | 持仓总价值 |
| `total_unrealized_pnl` | FLOAT | DEFAULT 0 | 总未实现盈亏 |
| `total_trades` | INTEGER | DEFAULT 0 | 总交易次数 |
| `winning_trades` | INTEGER | DEFAULT 0 | 盈利交易次数 |
| `losing_trades` | INTEGER | DEFAULT 0 | 亏损交易次数 |
| `win_rate` | FLOAT | NULL | 胜率 |
| `max_drawdown` | FLOAT | NULL | 最大回撤 |
| `avg_profit` | FLOAT | NULL | 平均盈利 |
| `avg_loss` | FLOAT | NULL | 平均亏损 |
| `profit_factor` | FLOAT | NULL | 盈利因子 |
| `is_running` | BOOLEAN | DEFAULT FALSE | 运行状态 |
| `trading_mode` | VARCHAR(20) | NULL | 交易模式 |
| `created_at` | DATETIME | DEFAULT NOW | 创建时间 |

---

### trade_proposals 表

> [!info] 用途
> Manual模式下存储AI生成的交易提案，等待用户审批。

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| `id` | INTEGER | PK, AUTO | 主键 |
| `asset` | VARCHAR(20) | NOT NULL, IDX | 资产代码 |
| `action` | VARCHAR(10) | NOT NULL | 操作类型 (buy, sell) |
| `proposed_at` | DATETIME | NOT NULL, IDX | 提案时间 |
| `size` | FLOAT | NOT NULL | 仓位大小 |
| `price` | FLOAT | NOT NULL | 提案时价格 |
| `stop_loss` | FLOAT | NULL | 止损价格 |
| `take_profit` | FLOAT | NULL | 止盈价格 |
| `leverage` | FLOAT | DEFAULT 1.0 | 杠杆倍数 |
| `rationale` | TEXT | NOT NULL | AI决策理由 |
| `llm_model` | VARCHAR(100) | NULL | 使用的LLM模型 |
| `reasoning_tokens` | TEXT | NULL | 完整推理链 |
| `confidence` | FLOAT | NULL | 置信度(0-1) |
| `status` | VARCHAR(20) | DEFAULT 'pending', IDX | 状态 |
| `reviewed_at` | DATETIME | NULL | 审批时间 |
| `reviewed_by` | VARCHAR(100) | NULL | 审批人 |
| `rejection_reason` | TEXT | NULL | 拒绝原因 |
| `executed_at` | DATETIME | NULL | 执行时间 |
| `execution_price` | FLOAT | NULL | 执行价格 |
| `trade_id` | INTEGER | FK | 关联交易ID |
| `created_at` | DATETIME | DEFAULT NOW | 创建时间 |
| `updated_at` | DATETIME | ON UPDATE NOW | 更新时间 |

**状态值**:
- `pending` - 待审批
- `approved` - 已批准
- `rejected` - 已拒绝
- `executed` - 已执行
- `failed` - 执行失败
- `expired` - 已过期

**索引**:
- `idx_proposal_status_timestamp` ON (status, proposed_at)
- `idx_proposal_asset_status` ON (asset, status)

---

### market_data 表

> [!info] 用途
> 存储历史市场数据快照，用于回测和分析。

| 字段 | 类型 | 约束 | 说明 |
|------|------|------|------|
| `id` | INTEGER | PK, AUTO | 主键 |
| `asset` | VARCHAR(20) | NOT NULL, IDX | 资产代码 |
| `timestamp` | DATETIME | NOT NULL, IDX | 数据时间 |
| `interval` | VARCHAR(10) | NOT NULL | 时间框架 (5m, 1h, 4h) |
| `open` | FLOAT | NOT NULL | 开盘价 |
| `high` | FLOAT | NOT NULL | 最高价 |
| `low` | FLOAT | NOT NULL | 最低价 |
| `close` | FLOAT | NOT NULL | 收盘价 |
| `volume` | FLOAT | NOT NULL | 成交量 |
| `open_interest` | FLOAT | NULL | 未平仓合约 |
| `funding_rate` | FLOAT | NULL | 资金费率 |
| `indicators` | TEXT | NULL | 指标快照(JSON) |
| `created_at` | DATETIME | DEFAULT NOW | 创建时间 |

**唯一约束**:
- `uq_market_data` ON (asset, timestamp, interval)

---

## 索引设计策略

### 查询模式分析

| 表 | 常见查询 | 索引支持 |
|----|----------|----------|
| trades | 按资产+时间查询 | `idx_trade_asset_timestamp` |
| trades | 按状态+时间查询 | `idx_trade_status_timestamp` |
| positions | 按资产查询 | `asset` (UK) |
| diary_entries | 按资产+时间查询 | `idx_diary_asset_timestamp` |
| diary_entries | 按动作+时间查询 | `idx_diary_action_timestamp` |
| trade_proposals | 按状态+时间查询 | `idx_proposal_status_timestamp` |
| trade_proposals | 按资产+状态查询 | `idx_proposal_asset_status` |
| market_data | 按资产+时间查询 | `idx_market_asset_timestamp` |

---

## 数据迁移策略

### JSONL 到 SQLite 迁移

系统从 JSONL 文件格式迁移到 SQLite 数据库。

```python
# 迁移脚本: scripts/migrate_to_database.py
def migrate():
    db = get_db_manager()
    
    # 迁移日记数据
    count = db.migrate_jsonl_diary('data/diary.jsonl')
    print(f"Migrated {count} diary entries")
    
    # 验证迁移
    stats = db.get_database_stats()
    print(f"Database stats: {stats}")
```

### 运行迁移

```bash
python scripts/migrate_to_database.py
```

### 迁移后数据保留

迁移完成后，原始 JSONL 文件保留作为备份：
- `data/diary.jsonl` - 保留原始日记
- `data/bot.db` - 新数据库文件

---

## 数据生命周期

```mermaid
graph TB
    subgraph 交易流程
        PROP["创建TradeProposal"] --> REVIEW["用户审批"]
        REVIEW -->|批准| EXEC["执行交易"]
        REVIEW -->|拒绝| REJ["标记rejected"]
        EXEC --> TRADE["创建Trade记录"]
        EXEC --> POS["创建Position记录"]
    end
    
    subgraph 日常记录
        DEC["AI决策"] --> DIARY["创建DiaryEntry"]
        STATE["状态快照"] --> BOTSTATE["创建BotState"]
        MKT["市场数据"] --> MARKET["创建MarketData"]
    end
    
    subgraph 平仓流程
        CLOSE["平仓"] --> UPD["更新Trade.status=closed"]
        CLOSE --> DEL["删除Position记录"]
    end
```

---

## 相关文档

- [[database-modules|数据库模块详解]]
- [[../modules/backend-modules|后端模块详解]]
- [[../guides/development-guide|开发指南]]