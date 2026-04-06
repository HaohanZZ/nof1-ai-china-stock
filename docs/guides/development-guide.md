---
title: 二次开发指南
date: 2026-04-06
tags:
  - 开发指南
  - 二次开发
parent: "[[../README|设计文档首页]]"
---

# 二次开发指南

> [!abstract] 文档概述
> 本文档为开发人员提供详细的二次开发指南，包括扩展交易资产、添加技术指标、修改LLM策略、扩展GUI页面等。

## 开发环境搭建

### 系统要求

- Python 3.10+
- Git
- 现代浏览器（用于GUI调试）

### 环境配置

```bash
# 克隆项目
git clone https://github.com/nof1-ai/alpha-arena.git
cd alpha-arena

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt

# 创建配置文件
cp .env.example .env
# 编辑 .env 填入API密钥
```

### 依赖说明

```
# 核心依赖
hyperliquid-python-sdk>=0.20.0  # 交易所SDK
nicegui>=2.0.0                   # GUI框架
sqlalchemy>=2.0.0                # ORM
openai>=2.5.0                    # OpenRouter客户端

# 工具依赖
python-dotenv>=1.1.1             # 环境变量
aiohttp>=3.13.1                  # 异步HTTP
plotly>=5.18.0                   # 图表
pandas>=2.1.0                    # 数据处理
```

---

## 扩展交易资产

### 步骤1: 更新配置

在 `.env` 文件中添加新资产：

```env
# 原有配置
ASSETS=BTC ETH

# 添加新资产
ASSETS=BTC ETH SOL ARB
```

### 步骤2: 验证交易所支持

确保Hyperliquid支持该资产：

```python
# 测试脚本
import asyncio
from hyperliquid.info import Info

async def check_asset(asset):
    info = Info()
    mids = info.all_mids()
    if asset in mids:
        print(f"✓ {asset} is supported, price: {mids[asset]}")
    else:
        print(f"✗ {asset} is NOT supported")

asyncio.run(check_asset("SOL"))
```

### 步骤3: 更新LLM提示词（可选）

如需针对特定资产调整策略，修改 `decision_maker.py` 中的系统提示词：

```python
# src/backend/agent/decision_maker.py
system_prompt = (
    # ...
    "Special considerations:\n"
    "- SOL: Higher volatility, use wider stops\n"
    "- ARB: Lower liquidity, reduce position size\n"
)
```

---

## 添加新技术指标

### 方法1: 更新批量指标配置

修改 `taapi_client.py` 中的 `fetch_asset_indicators` 方法：

```python
# src/backend/indicators/taapi_client.py

def fetch_asset_indicators(self, asset) -> Dict:
    # ...existing code...
    
    # 添加新指标到5m批量请求
    indicators_5m = [
        # ...existing indicators...
        {"id": "adx", "indicator": "adx", "period": 14, "results": 5},  # 新增
    ]
    
    # 添加新指标到4h批量请求
    indicators_4h = [
        # ...existing indicators...
        {"id": "bbands", "indicator": "bbands", "period": 20},  # 新增
    ]
    
    # 提取新指标数据
    result["5m"]["adx"] = self._extract_series(bulk_5m.get("adx"), "value")
    result["4h"]["bbands"] = bulk_4h.get("bbands")  # 布林带返回上中下轨
```

### 方法2: 添加动态指标工具

LLM可以通过工具调用获取额外指标：

```python
# 已内置在 decision_maker.py 中
# LLM可以调用 fetch_taapi_indicator 获取任意指标

# 例如，LLM可以请求：
# fetch_taapi_indicator(indicator="fibonacci", symbol="BTC/USDT", interval="4h")
```

### 方法3: 在bot_engine中使用新指标

```python
# src/backend/bot_engine.py

# 在 Phase 8 中提取新指标
adx_series = indicators["5m"].get("adx", [])
bbands = indicators["4h"].get("bbands", {})

# 在 Phase 9 中添加到上下文
market_section = {
    # ...existing fields...
    "adx": adx_series[-1] if adx_series else None,
    "bbands_upper": bbands.get("valueUpperBand"),
    "bbands_middle": bbands.get("valueMiddleBand"),
    "bbands_lower": bbands.get("valueLowerBand"),
}
```

---

## 修改LLM决策策略

### 修改系统提示词

编辑 `src/backend/agent/decision_maker.py`：

```python
# src/backend/agent/decision_maker.py

def _decide(self, context, assets):
    system_prompt = (
        "You are a rigorous QUANTITATIVE TRADER...\n\n"
        
        # === 修改核心策略 ===
        "Core policy (your custom strategy)\n"
        "1) Your custom rule 1\n"
        "2) Your custom rule 2\n\n"
        
        # === 修改杠杆策略 ===
        "Leverage policy\n"
        "- Your custom leverage rules\n\n"
        
        # === 添加新策略 ===
        "Custom strategy section\n"
        "- Your proprietary trading logic\n"
    )
```

### 添加新的输出字段

```python
# 修改JSON Schema
def _build_schema(assets):
    return {
        "type": "object",
        "properties": {
            "reasoning": {"type": "string"},
            "trade_decisions": {
                "type": "array",
                "items": {
                    "properties": {
                        # ...existing fields...
                        "confidence": {"type": "number", "minimum": 0, "maximum": 100},  # 新增
                        "time_horizon": {"type": "string", "enum": ["scalp", "day", "swing"]},  # 新增
                    }
                }
            }
        }
    }
```

### 切换LLM模型

```env
# .env
LLM_MODEL=deepseek/deepseek-chat
# 或
LLM_MODEL=anthropic/claude-3.5-sonnet
# 或
LLM_MODEL=qwen/qwen-max
```

---

## 扩展GUI页面

### 添加新页面

**Step 1: 创建页面文件**

```python
# src/gui/pages/analytics.py

from nicegui import ui
from src.gui.services.bot_service import BotService
from src.gui.services.state_manager import StateManager

def create_analytics(bot_service: BotService, state_manager: StateManager):
    """创建分析页面"""
    ui.label('📊 Analytics').classes('text-2xl font-bold mb-4')
    
    # 添加页面内容
    with ui.card().classes('w-full'):
        ui.label('Performance Analytics')
        # 添加图表、统计等...
```

**Step 2: 注册页面**

```python
# src/gui/app.py

from src.gui.pages import analytics  # 导入新页面

menu_items = [
    # ...existing items...
    ('Analytics', '📊 Analytics', 'Performance analytics'),
]

def navigate(page: str):
    # ...existing code...
    elif page == 'Analytics':
        analytics.create_analytics(bot_service, state_manager)
```

### 添加新组件

```python
# src/gui/components/charts.py

from nicegui import ui
import plotly.graph_objects as go

def create_pnl_chart(trades):
    """创建盈亏图表组件"""
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=[t['asset'] for t in trades],
        y=[t['pnl'] for t in trades],
        marker_color=['green' if t['pnl'] > 0 else 'red' for t in trades]
    ))
    fig.update_layout(title='PnL by Asset')
    
    ui.plotly(fig)
```

### 自定义样式

```python
# src/gui/app.py

ui.add_head_html('''
<style>
    /* 自定义样式 */
    .custom-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border: 1px solid #0f3460;
    }
    
    .custom-button {
        background: #e94560;
        color: white;
    }
</style>
''')
```

---

## 扩展数据库

### 添加新表

```python
# src/database/models.py

class RiskLog(Base):
    """风险日志表"""
    __tablename__ = 'risk_logs'
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, nullable=False, default=func.now())
    event_type = Column(String(50), nullable=False)  # drawdown, margin_call, etc.
    severity = Column(String(20), nullable=False)  # info, warning, critical
    message = Column(Text, nullable=False)
    metadata = Column(Text, nullable=True)  # JSON
    
    __table_args__ = (
        Index('idx_risk_timestamp', 'timestamp'),
    )
```

### 添加新方法

```python
# src/database/db_manager.py

def log_risk_event(self, event_type, severity, message, metadata=None):
    """记录风险事件"""
    with self.session_scope() as session:
        log = RiskLog(
            event_type=event_type,
            severity=severity,
            message=message,
            metadata=json.dumps(metadata) if metadata else None
        )
        session.add(log)
        return log

def get_risk_events(self, limit=100):
    """获取风险事件列表"""
    with self.session_scope() as session:
        return session.query(RiskLog).order_by(desc(RiskLog.timestamp)).limit(limit).all()
```

---

## 添加通知功能

### Telegram通知

```python
# src/backend/notifications/telegram.py

import aiohttp

class TelegramNotifier:
    def __init__(self, token, chat_id):
        self.token = token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{token}"
    
    async def send_message(self, text):
        async with aiohttp.ClientSession() as session:
            await session.post(
                f"{self.base_url}/sendMessage",
                json={"chat_id": self.chat_id, "text": text}
            )

# 使用
notifier = TelegramNotifier(token, chat_id)
await notifier.send_message(f"🔔 Trade executed: BUY BTC @ ${price}")
```

### 集成到bot_engine

```python
# src/backend/bot_engine.py

async def _on_trade_executed(self, trade):
    # ...existing code...
    
    # 发送通知
    if self.telegram_notifier:
        await self.telegram_notifier.send_message(
            f"🔔 {trade['action'].upper()} {trade['asset']}\n"
            f"Amount: {trade['amount']:.6f}\n"
            f"Price: ${trade['price']:,.2f}"
        )
```

---

## 调试技巧

### 日志配置

```python
import logging

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler("debug.log"),
        logging.StreamHandler()
    ]
)
```

### 关键日志文件

| 文件 | 内容 |
|------|------|
| `bot.log` | 主循环日志 |
| `llm_requests.log` | LLM请求/响应 |
| `data/prompts.log` | 完整上下文 |

### 调试模式运行

```python
# 设置环境变量
export LOG_LEVEL=DEBUG

# 或在代码中
logging.getLogger().setLevel(logging.DEBUG)
```

---

## 常见问题

### Q: 如何添加新的交易所？

创建新的API客户端类，实现相同的接口：

```python
class BinanceAPI:
    async def place_buy_order(self, asset, amount): ...
    async def get_user_state(self): ...
    async def get_current_price(self, asset): ...
```

### Q: 如何修改交易间隔？

```env
# .env
INTERVAL=15m  # 支持: 5m, 15m, 1h, 4h, 1d
```

### Q: 如何禁用自动交易？

```env
# .env
TRADING_MODE=manual  # AI建议，用户审批
```

---

## 相关文档

- [[../architecture/system-architecture|系统架构设计]]
- [[../modules/backend-modules|后端模块详解]]
- [[testing-deployment|测试与部署指南]]