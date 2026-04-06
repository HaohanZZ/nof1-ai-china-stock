---
title: 测试与部署指南
date: 2026-04-06
tags:
  - 测试
  - 部署
parent: "[[../README|设计文档首页]]"
---

# 测试与部署指南

> [!abstract] 文档概述
> 本文档描述项目的测试策略、部署流程和监控配置。

## 测试策略

### 测试结构

```
tests/
├── __init__.py
├── conftest.py           # 测试配置和fixtures
├── test_bot_engine.py    # 引擎测试
├── test_trading_agent.py # 代理测试
├── test_hyperliquid.py   # API测试
├── test_taapi.py         # 指标测试
├── test_database.py      # 数据库测试
└── test_gui.py           # GUI测试
```

### 运行测试

```bash
# 运行所有测试
pytest

# 运行特定测试文件
pytest tests/test_bot_engine.py

# 运行特定测试
pytest tests/test_bot_engine.py::test_main_loop

# 详细输出
pytest -v

# 覆盖率报告
pytest --cov=src --cov-report=html
```

---

## 单元测试

### BotEngine测试

```python
# tests/test_bot_engine.py

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from src.backend.bot_engine import TradingBotEngine, BotState

@pytest.fixture
def mock_hyperliquid():
    with patch('src.backend.bot_engine.HyperliquidAPI') as mock:
        api = mock.return_value
        api.get_user_state = AsyncMock(return_value={
            'balance': 10000.0,
            'total_value': 10500.0,
            'positions': []
        })
        api.get_current_price = AsyncMock(return_value=67500.0)
        yield api

@pytest.fixture
def mock_taapi():
    with patch('src.backend.bot_engine.TAAPIClient') as mock:
        client = mock.return_value
        client.fetch_asset_indicators = MagicMock(return_value={
            '5m': {'ema20': [67000, 67100, 67200]},
            '4h': {'ema20': 66800, 'ema50': 66000}
        })
        yield client

@pytest.mark.asyncio
async def test_bot_start_stop(mock_hyperliquid, mock_taapi):
    """测试Bot启动和停止"""
    engine = TradingBotEngine(
        assets=['BTC'],
        interval='5m'
    )
    
    # 启动
    await engine.start()
    assert engine.is_running
    
    # 停止
    await engine.stop()
    assert not engine.is_running

@pytest.mark.asyncio
async def test_get_interval_seconds():
    """测试间隔转换"""
    engine = TradingBotEngine(assets=['BTC'], interval='5m')
    assert engine._get_interval_seconds() == 300
    
    engine.interval = '1h'
    assert engine._get_interval_seconds() == 3600
    
    engine.interval = '4h'
    assert engine._get_interval_seconds() == 14400
```

### TradingAgent测试

```python
# tests/test_trading_agent.py

import pytest
from unittest.mock import patch, MagicMock
from src.backend.agent.decision_maker import TradingAgent

@pytest.fixture
def agent():
    with patch('src.backend.agent.decision_maker.CONFIG', {
        'llm_model': 'test-model',
        'openrouter_api_key': 'test-key',
        'openrouter_base_url': 'https://test.com',
        'taapi_api_key': 'test-taapi'
    }):
        yield TradingAgent()

def test_build_schema(agent):
    """测试JSON Schema构建"""
    schema = agent._build_schema(['BTC', 'ETH'])
    
    assert schema['type'] == 'object'
    assert 'reasoning' in schema['properties']
    assert 'trade_decisions' in schema['properties']
    
    # 检查asset枚举
    item_props = schema['properties']['trade_decisions']['items']['properties']
    assert item_props['asset']['enum'] == ['BTC', 'ETH']

def test_extract_series(agent):
    """测试数据提取"""
    data = {'value': [100.12345, 200.23456, 300.34567]}
    result = agent.taapi._extract_series(data, 'value')
    
    assert len(result) == 3
    assert result[0] == 100.1235  # 四舍五入到4位
```

### 数据库测试

```python
# tests/test_database.py

import pytest
from src.database.db_manager import DatabaseManager, get_db_manager
from src.database.models import Trade, Position, DiaryEntry

@pytest.fixture
def db():
    """使用内存数据库进行测试"""
    db = DatabaseManager(db_url='sqlite:///:memory:')
    yield db

def test_create_trade(db):
    """测试创建交易"""
    trade = db.create_trade(
        asset='BTC',
        action='buy',
        entry_price=67500.0,
        entry_size=0.01,
        entry_value=675.0,
        leverage=5.0
    )
    
    assert trade.id is not None
    assert trade.asset == 'BTC'
    assert trade.status == 'open'

def test_close_trade(db):
    """测试关闭交易"""
    trade = db.create_trade(
        asset='BTC',
        action='buy',
        entry_price=67500.0,
        entry_size=0.01,
        entry_value=675.0
    )
    
    closed = db.close_trade(
        trade_id=trade.id,
        exit_price=68500.0,
        exit_value=685.0,
        realized_pnl=10.0,
        realized_pnl_pct=1.48
    )
    
    assert closed.status == 'closed'
    assert closed.realized_pnl == 10.0

def test_get_trade_stats(db):
    """测试交易统计"""
    # 创建一些交易
    for i in range(5):
        trade = db.create_trade(
            asset='BTC',
            action='buy',
            entry_price=67000.0 + i * 100,
            entry_size=0.01,
            entry_value=670.0 + i
        )
        db.close_trade(
            trade_id=trade.id,
            exit_price=68000.0,
            exit_value=680.0,
            realized_pnl=10.0 if i < 3 else -5.0,
            realized_pnl_pct=1.5 if i < 3 else -0.75
        )
    
    stats = db.get_trade_stats()
    
    assert stats['total_trades'] == 5
    assert stats['winning_trades'] == 3
    assert stats['losing_trades'] == 2
    assert stats['win_rate'] == 0.6
```

---

## 集成测试

### API集成测试

```python
# tests/test_integration.py

import pytest
import asyncio
from src.backend.bot_engine import TradingBotEngine

@pytest.mark.integration
@pytest.mark.asyncio
async def test_full_trading_cycle():
    """完整交易周期测试（需要真实API密钥）"""
    engine = TradingBotEngine(
        assets=['BTC'],
        interval='5m'
    )
    
    # 运行一个周期
    await engine.start()
    await asyncio.sleep(5)  # 等待第一个周期完成
    await engine.stop()
    
    # 验证状态
    state = engine.get_state()
    assert state.balance > 0
    assert state.last_update != ""
```

---

## 部署流程

### 本地部署

```bash
# 1. 克隆代码
git clone https://github.com/nof1-ai/alpha-arena.git
cd alpha-arena

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env
# 编辑 .env 填入API密钥

# 4. 运行
python main.py
```

### 打包发布

```bash
# 使用PyInstaller打包
pyinstaller --onefile --windowed main.py

# 输出在 dist/ 目录
```

### Docker部署

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "main.py"]
```

```bash
# 构建镜像
docker build -t nof1-trading-bot .

# 运行容器
docker run -d \
  --name trading-bot \
  -e TAAPI_API_KEY=xxx \
  -e HYPERLIQUID_PRIVATE_KEY=xxx \
  -e OPENROUTER_API_KEY=xxx \
  nof1-trading-bot
```

---

## 监控与日志

### 日志配置

```python
# logging_config.py

import logging

def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler("logs/bot.log", encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    
    # 单独配置第三方库日志级别
    logging.getLogger("hyperliquid").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
```

### 日志文件

| 文件 | 内容 | 保留期限 |
|------|------|----------|
| `logs/bot.log` | 主运行日志 | 30天 |
| `logs/llm_requests.log` | LLM请求日志 | 7天 |
| `data/prompts.log` | 完整上下文日志 | 7天 |
| `data/diary.jsonl` | 交易日记 | 永久 |

### 监控指标

```python
# 可以添加Prometheus监控
from prometheus_client import Counter, Gauge, start_http_server

# 定义指标
TRADES_TOTAL = Counter('trading_bot_trades_total', 'Total trades executed')
BALANCE = Gauge('trading_bot_balance', 'Current account balance')
POSITIONS = Gauge('trading_bot_positions', 'Number of open positions')

# 在bot_engine中更新
def update_metrics(state):
    BALANCE.set(state.balance)
    POSITIONS.set(len(state.positions))
```

---

## 安全检查清单

### API密钥安全

- [ ] API密钥存储在 `.env` 文件中
- [ ] `.env` 文件已添加到 `.gitignore`
- [ ] 使用测试账户进行开发测试
- [ ] 生产环境使用环境变量而非文件

### 交易安全

- [ ] 设置每日最大亏损限制
- [ ] 使用合理的杠杆倍数（≤10x）
- [ ] 每笔交易设置止损
- [ ] 启用回撤防护

### 数据安全

- [ ] 定期备份 `data/` 目录
- [ ] 数据库文件权限设置正确
- [ ] 日志文件不包含敏感信息

---

## 故障排除

### 常见错误

| 错误 | 原因 | 解决方案 |
|------|------|----------|
| `TAAPI rate limit` | TAAPI请求过快 | 等待15秒后重试 |
| `Hyperliquid connection error` | 网络问题 | 检查网络连接 |
| `Invalid private key` | 私钥格式错误 | 检查私钥格式 |
| `LLM parse error` | LLM输出格式不正确 | 检查sanitize_model配置 |

### 调试命令

```bash
# 检查API连接
python -c "
import asyncio
from src.backend.trading.hyperliquid_api import HyperliquidAPI

async def test():
    api = HyperliquidAPI()
    price = await api.get_current_price('BTC')
    print(f'BTC price: {price}')

asyncio.run(test())
"

# 检查数据库
python -c "
from src.database.db_manager import get_db_manager
db = get_db_manager()
stats = db.get_database_stats()
print(stats)
"
```

---

## 相关文档

- [[development-guide|开发指南]]
- [[../architecture/system-architecture|系统架构设计]]
- [[../modules/backend-modules|后端模块详解]]