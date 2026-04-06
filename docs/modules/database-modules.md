---
title: 数据库模块详解
date: 2026-04-06
tags:
  - 数据库
  - SQLAlchemy
parent: "[[../README|设计文档首页]]"
---

# 数据库模块详解

> [!abstract] 文档概述
> 本文档详细解析 `src/database/` 目录下的数据库模块，包括模型定义和数据管理器。

## 模块概览

```
src/database/
├── __init__.py
├── models.py       # SQLAlchemy模型定义
├── db_manager.py   # 数据库管理器
└── README.md       # 模块说明
```

---

## 1. 数据模型 (models.py)

> [!info] 文件位置
> `src/database/models.py`

### 模型列表

| 模型 | 表名 | 说明 |
|------|------|------|
| `Trade` | trades | 交易历史记录 |
| `Position` | positions | 当前持仓 |
| `DiaryEntry` | diary_entries | 交易日记 |
| `BotState` | bot_states | Bot状态快照 |
| `TradeProposal` | trade_proposals | 交易提案(Manual模式) |
| `MarketData` | market_data | 市场数据快照 |

### Trade 模型

```python
class Trade(Base):
    """交易历史记录 - 已完成的交易"""
    __tablename__ = 'trades'
    
    # 主键
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # 交易标识
    asset = Column(String(20), nullable=False, index=True)  # BTC, ETH, SOL
    action = Column(String(10), nullable=False, index=True)  # buy, sell
    
    # 入场信息
    entry_timestamp = Column(DateTime, nullable=False, default=func.now())
    entry_price = Column(Float, nullable=False)
    entry_size = Column(Float, nullable=False)
    entry_value = Column(Float, nullable=False)
    
    # 出场信息
    exit_timestamp = Column(DateTime, nullable=True)
    exit_price = Column(Float, nullable=True)
    exit_value = Column(Float, nullable=True)
    
    # 盈亏
    realized_pnl = Column(Float, nullable=True)
    realized_pnl_pct = Column(Float, nullable=True)
    
    # 风险管理
    leverage = Column(Float, default=1.0)
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    
    # AI决策上下文
    llm_model = Column(String(100), nullable=True)
    rationale = Column(Text, nullable=True)
    reasoning_tokens = Column(Text, nullable=True)
    
    # 执行详情
    order_id = Column(String(100), nullable=True)
    status = Column(String(20), default='open', index=True)
```

### Position 模型

```python
class Position(Base):
    """当前持仓 - 与Hyperliquid账户状态同步"""
    __tablename__ = 'positions'
    
    id = Column(Integer, primary_key=True)
    asset = Column(String(20), nullable=False, unique=True, index=True)
    
    # 持仓信息
    side = Column(String(10), nullable=False)  # long, short
    size = Column(Float, nullable=False)
    entry_price = Column(Float, nullable=False)
    current_price = Column(Float, nullable=False)
    liquidation_price = Column(Float, nullable=True)
    
    # 未实现盈亏
    unrealized_pnl = Column(Float, nullable=False, default=0.0)
    unrealized_pnl_pct = Column(Float, nullable=False, default=0.0)
    
    # 风险参数
    leverage = Column(Float, default=1.0)
    margin = Column(Float, nullable=False)
    
    # 关联交易
    trade_id = Column(Integer, ForeignKey('trades.id'))
    trade = relationship('Trade', backref='position')
```

### DiaryEntry 模型

```python
class DiaryEntry(Base):
    """交易日记 - AI决策日志，包括HOLD操作"""
    __tablename__ = 'diary_entries'
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, nullable=False, default=func.now())
    asset = Column(String(20), nullable=False, index=True)
    action = Column(String(10), nullable=False, index=True)  # hold, buy, sell
    
    # AI推理
    rationale = Column(Text, nullable=False)
    llm_model = Column(String(100), nullable=True)
    reasoning_tokens = Column(Text, nullable=True)
    
    # 市场上下文
    price = Column(Float, nullable=True)
    indicators = Column(Text, nullable=True)  # JSON快照
```

### BotState 模型

```python
class BotState(Base):
    """Bot状态快照 - 用于历史分析"""
    __tablename__ = 'bot_states'
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, nullable=False, default=func.now())
    
    # 账户指标
    balance = Column(Float, nullable=False)
    total_value = Column(Float, nullable=False)
    equity = Column(Float, nullable=False)
    total_return_pct = Column(Float, nullable=False, default=0.0)
    sharpe_ratio = Column(Float, nullable=True)
    
    # 交易统计
    total_trades = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    win_rate = Column(Float, nullable=True)
    
    # 风险指标
    max_drawdown = Column(Float, nullable=True)
    avg_profit = Column(Float, nullable=True)
    avg_loss = Column(Float, nullable=True)
    profit_factor = Column(Float, nullable=True)
```

### TradeProposal 模型

```python
class TradeProposal(Base):
    """交易提案 - Manual模式下的AI推荐"""
    __tablename__ = 'trade_proposals'
    
    id = Column(Integer, primary_key=True)
    asset = Column(String(20), nullable=False, index=True)
    action = Column(String(10), nullable=False)
    
    proposed_at = Column(DateTime, nullable=False, default=func.now())
    size = Column(Float, nullable=False)
    price = Column(Float, nullable=False)
    
    # 风险管理
    stop_loss = Column(Float, nullable=True)
    take_profit = Column(Float, nullable=True)
    leverage = Column(Float, default=1.0)
    
    # AI分析
    rationale = Column(Text, nullable=False)
    confidence = Column(Float, nullable=True)  # 0-1
    
    # 状态
    status = Column(String(20), default='pending', index=True)
    reviewed_at = Column(DateTime, nullable=True)
    rejection_reason = Column(Text, nullable=True)
```

### MarketData 模型

```python
class MarketData(Base):
    """市场数据快照 - 用于回测"""
    __tablename__ = 'market_data'
    
    id = Column(Integer, primary_key=True)
    asset = Column(String(20), nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    interval = Column(String(10), nullable=False)
    
    # OHLCV
    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(Float, nullable=False)
    
    # 衍生品数据
    open_interest = Column(Float, nullable=True)
    funding_rate = Column(Float, nullable=True)
    indicators = Column(Text, nullable=True)  # JSON
```

---

## 2. 数据库管理器 (db_manager.py)

> [!info] 文件位置
> `src/database/db_manager.py`

### 类定义

```python
class DatabaseManager:
    """
    高级数据库管理器，提供所有交易数据的持久化接口。
    使用SQLAlchemy ORM和自动会话管理。
    """
    
    def __init__(self, db_url: str = None):
        if db_url is None:
            db_path = os.path.join('data', 'bot.db')
            db_url = f'sqlite:///{db_path}'
        
        self.engine = create_engine(db_url, echo=False, pool_pre_ping=True)
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine
        )
        
        # 创建表
        create_tables(self.engine)
```

### 会话管理

```python
@contextmanager
def session_scope(self):
    """
    提供事务范围的上下文管理器。
    自动提交或回滚。
    
    Usage:
        with db_manager.session_scope() as session:
            session.add(trade)
    """
    session = self.SessionLocal()
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Database session error: {e}")
        raise
    finally:
        session.close()
```

### Trade 操作

```python
def create_trade(self, asset, action, entry_price, entry_size, entry_value, ...) -> Trade:
    """创建新交易记录"""
    with self.session_scope() as session:
        trade = Trade(
            asset=asset,
            action=action,
            entry_timestamp=datetime.utcnow(),
            entry_price=entry_price,
            entry_size=entry_size,
            entry_value=entry_value,
            leverage=leverage,
            stop_loss=stop_loss,
            take_profit=take_profit,
            llm_model=llm_model,
            rationale=rationale,
            status='open'
        )
        session.add(trade)
        session.flush()
        session.refresh(trade)
        return trade

def close_trade(self, trade_id, exit_price, exit_value, realized_pnl, realized_pnl_pct) -> Trade:
    """关闭交易"""
    with self.session_scope() as session:
        trade = session.query(Trade).filter(Trade.id == trade_id).first()
        trade.exit_timestamp = datetime.utcnow()
        trade.exit_price = exit_price
        trade.exit_value = exit_value
        trade.realized_pnl = realized_pnl
        trade.realized_pnl_pct = realized_pnl_pct
        trade.status = 'closed'
        return trade

def get_trade_stats(self) -> Dict[str, Any]:
    """获取交易统计"""
    with self.session_scope() as session:
        closed_trades = session.query(Trade).filter(Trade.status == 'closed').all()
        
        winning = [t for t in closed_trades if t.realized_pnl and t.realized_pnl > 0]
        losing = [t for t in closed_trades if t.realized_pnl and t.realized_pnl < 0]
        
        return {
            'total_trades': len(closed_trades),
            'winning_trades': len(winning),
            'losing_trades': len(losing),
            'win_rate': len(winning) / len(closed_trades) if closed_trades else 0,
            'total_pnl': sum(t.realized_pnl for t in closed_trades if t.realized_pnl),
            'avg_profit': sum(t.realized_pnl for t in winning) / len(winning) if winning else 0,
            'avg_loss': sum(t.realized_pnl for t in losing) / len(losing) if losing else 0,
        }
```

### Position 操作

```python
def upsert_position(self, asset, side, size, entry_price, current_price, ...) -> Position:
    """创建或更新持仓"""
    with self.session_scope() as session:
        position = session.query(Position).filter(Position.asset == asset).first()
        
        if position:
            # 更新现有持仓
            position.side = side
            position.size = size
            position.current_price = current_price
            position.unrealized_pnl = unrealized_pnl
            # ...
        else:
            # 创建新持仓
            position = Position(asset=asset, side=side, ...)
            session.add(position)
        
        return position

def close_position(self, asset: str) -> None:
    """关闭持仓（删除记录）"""
    with self.session_scope() as session:
        position = session.query(Position).filter(Position.asset == asset).first()
        if position:
            session.delete(position)
```

### Diary 操作

```python
def create_diary_entry(self, asset, action, rationale, llm_model=None, ...) -> DiaryEntry:
    """创建日记条目"""
    with self.session_scope() as session:
        entry = DiaryEntry(
            timestamp=datetime.utcnow(),
            asset=asset,
            action=action,
            rationale=rationale,
            llm_model=llm_model,
            price=price,
            indicators=indicators
        )
        session.add(entry)
        return entry

def get_recent_diary(self, limit=10) -> List[Dict]:
    """获取最近日记条目"""
    entries = self.get_diary_entries(limit=limit)
    return [
        {
            'timestamp': entry.timestamp.isoformat(),
            'asset': entry.asset,
            'action': entry.action,
            'rationale': entry.rationale
        }
        for entry in entries
    ]
```

### TradeProposal 操作

```python
def create_trade_proposal(self, asset, action, size, price, rationale, ...) -> TradeProposal:
    """创建交易提案"""
    with self.session_scope() as session:
        proposal = TradeProposal(
            asset=asset,
            action=action,
            proposed_at=datetime.utcnow(),
            size=size,
            price=price,
            rationale=rationale,
            stop_loss=stop_loss,
            take_profit=take_profit,
            status='pending'
        )
        session.add(proposal)
        return proposal

def approve_proposal(self, proposal_id: int) -> TradeProposal:
    """批准提案"""
    with self.session_scope() as session:
        proposal = session.query(TradeProposal).filter(TradeProposal.id == proposal_id).first()
        proposal.status = 'approved'
        proposal.reviewed_at = datetime.utcnow()
        return proposal

def get_pending_proposals(self, asset=None) -> List[TradeProposal]:
    """获取待处理提案"""
    with self.session_scope() as session:
        query = session.query(TradeProposal).filter(TradeProposal.status == 'pending')
        if asset:
            query = query.filter(TradeProposal.asset == asset)
        return query.all()
```

### 数据迁移

```python
def migrate_jsonl_diary(self, jsonl_path='data/diary.jsonl'):
    """从JSONL文件迁移日记数据"""
    if not os.path.exists(jsonl_path):
        return 0
    
    count = 0
    with open(jsonl_path, 'r') as f:
        for line in f:
            entry = json.loads(line.strip())
            with self.session_scope() as session:
                diary_entry = DiaryEntry(
                    timestamp=parse_timestamp(entry.get('timestamp')),
                    asset=entry.get('asset', 'UNKNOWN'),
                    action=entry.get('action', 'hold'),
                    rationale=entry.get('rationale', '')
                )
                session.add(diary_entry)
                count += 1
    
    return count
```

### 单例模式

```python
# 全局数据库管理器实例
_db_manager: Optional[DatabaseManager] = None

def get_db_manager(db_url: str = None) -> DatabaseManager:
    """获取或创建全局数据库管理器实例"""
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager(db_url=db_url)
    return _db_manager
```

---

## 3. 使用示例

### 初始化

```python
from src.database.db_manager import get_db_manager

# 获取管理器实例
db = get_db_manager()
```

### 记录交易

```python
# 创建交易
trade = db.create_trade(
    asset='BTC',
    action='buy',
    entry_price=67500.0,
    entry_size=0.01,
    entry_value=675.0,
    leverage=5.0,
    stop_loss=66500.0,
    take_profit=69000.0,
    llm_model='x-ai/grok-4',
    rationale='技术面突破确认'
)

# 关闭交易
db.close_trade(
    trade_id=trade.id,
    exit_price=68500.0,
    exit_value=685.0,
    realized_pnl=10.0,
    realized_pnl_pct=1.48
)
```

### 记录日记

```python
# 记录AI决策
db.create_diary_entry(
    asset='BTC',
    action='hold',
    rationale='当前价格位于EMA20和EMA50之间，等待明确信号',
    llm_model='x-ai/grok-4',
    price=67500.0
)
```

### 查询数据

```python
# 获取交易统计
stats = db.get_trade_stats()
print(f"Win rate: {stats['win_rate']:.1%}")
print(f"Total PnL: ${stats['total_pnl']:.2f}")

# 获取权益曲线
equity_curve = db.get_equity_curve(days=30)

# 获取待处理提案
proposals = db.get_pending_proposals()
```

---

## 相关文档

- [[../database/database-design|数据库设计]]
- [[backend-modules|后端模块详解]]
- [[../guides/development-guide|开发指南]]