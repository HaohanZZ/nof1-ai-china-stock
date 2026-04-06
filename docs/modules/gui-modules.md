---
title: GUI模块详解
date: 2026-04-06
tags:
  - GUI
  - NiceGUI
parent: "[[../README|设计文档首页]]"
---

# GUI模块详解

> [!abstract] 文档概述
> 本文档详细解析 `src/gui/` 目录下的所有GUI模块，包括应用入口、页面组件、服务层设计。

## 模块概览

```
src/gui/
├── __init__.py
├── app.py                 # 应用入口
├── components/
│   ├── __init__.py
│   ├── header.py          # 顶部导航栏
│   └── sidebar.py         # 侧边栏导航
├── pages/
│   ├── __init__.py
│   ├── dashboard.py       # 主仪表盘
│   ├── positions.py       # 持仓管理
│   ├── history.py         # 交易历史
│   ├── market.py          # 市场数据
│   ├── reasoning.py       # AI推理日志
│   ├── recommendations.py # AI推荐(Manual模式)
│   └── settings.py        # 设置页面
└── services/
    ├── __init__.py
    ├── bot_service.py     # Bot服务层
    └── state_manager.py   # 状态管理器
```

---

## 1. 应用入口 (app.py)

> [!info] 文件位置
> `src/gui/app.py`

### 应用创建

```python
from nicegui import ui
from src.gui.components.header import create_header
from src.gui.services.bot_service import BotService
from src.gui.services.state_manager import StateManager

# 全局服务实例
bot_service = BotService()
state_manager = StateManager()

# 连接服务
bot_service.state_manager = state_manager

def create_app():
    """初始化并配置NiceGUI应用"""
    # 添加Material Icons
    ui.add_head_html('<link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">')
    
    # 添加全局样式
    ui.add_head_html('''<style>...</style>''')
    
    # 主布局
    with ui.column().classes('w-full h-screen'):
        create_header(state_manager)
        
        with ui.row().classes('w-full flex-grow'):
            # 侧边栏
            with ui.column().classes('w-64 bg-gray-800 p-4'):
                # 导航按钮...
            
            # 主内容区
            global content_container
            content_container = ui.column().classes('flex-grow p-6 overflow-auto')
    
    # 加载默认页面
    with content_container:
        dashboard.create_dashboard(bot_service, state_manager)
```

### 导航系统

```python
def navigate(page: str):
    """页面导航"""
    global content_container
    
    content_container.clear()
    
    with content_container:
        if page == 'Dashboard':
            dashboard.create_dashboard(bot_service, state_manager)
        elif page == 'Recommendations':
            recommendations.create_recommendations(bot_service, state_manager)
        elif page == 'Positions':
            positions.create_positions(bot_service, state_manager)
        # ...
```

### 页面菜单

```python
menu_items = [
    ('Dashboard', '📊 Dashboard', 'Main dashboard with metrics'),
    ('Recommendations', '🤖 AI Recommendations', 'Review and approve AI trade proposals'),
    ('Positions', '💼 Positions', 'Active trading positions'),
    ('History', '📜 History', 'Trade history and logs'),
    ('Market', '📈 Market', 'Market data and indicators'),
    ('Reasoning', '🧠 AI Reasoning', 'LLM decision logic'),
    ('Settings', '⚙️ Settings', 'Configuration'),
]
```

---

## 2. 服务层 (services/)

### BotService

> [!info] 文件位置
> `src/gui/services/bot_service.py`

BotService是GUI层与引擎层的桥梁，负责：
- Bot生命周期管理
- 数据访问封装
- 事件处理与回调
- 配置管理

#### 核心属性

```python
class BotService:
    def __init__(self):
        self.bot_engine: Optional[TradingBotEngine] = None
        self.state_manager = None  # 外部注入
        self.equity_history: List[Dict] = []
        self.recent_events: List[Dict] = []
        
        self.config = {
            'assets': ['BTC', 'ETH'],
            'interval': '5m',
            'model': 'x-ai/grok-4'
        }
```

#### 生命周期管理

```python
async def start(self, assets=None, interval=None):
    """启动Bot"""
    # 验证API密钥
    if not CONFIG.get('taapi_api_key'):
        raise ValueError("TAAPI_API_KEY not configured")
    
    # 创建引擎
    self.bot_engine = TradingBotEngine(
        assets=assets or self.config['assets'],
        interval=interval or self.config['interval'],
        on_state_update=self._on_state_update,
        on_trade_executed=self._on_trade_executed,
        on_error=self._on_error
    )
    
    await self.bot_engine.start()

async def stop(self):
    """停止Bot"""
    if self.bot_engine:
        await self.bot_engine.stop()
```

#### 数据访问

```python
def get_state(self) -> BotState:
    """获取当前状态"""
    if self.bot_engine:
        return self.bot_engine.get_state()
    return BotState()

def get_equity_history(self, limit=100) -> List[Dict]:
    """获取权益历史"""
    return self.equity_history[-limit:]

def get_trade_history(self, asset=None, action=None, limit=100) -> List[Dict]:
    """获取交易历史"""
    # 从diary.jsonl加载...
```

#### Manual模式支持

```python
def approve_proposal(self, proposal_id: str) -> bool:
    """批准提案"""
    if not self.bot_engine or not self.bot_engine.is_running:
        return False
    asyncio.create_task(self.bot_engine.approve_proposal(proposal_id))
    return True

def reject_proposal(self, proposal_id: str, reason: str = "User rejected") -> bool:
    """拒绝提案"""
    if not self.bot_engine or not self.bot_engine.is_running:
        return False
    asyncio.create_task(self.bot_engine.reject_proposal(proposal_id, reason))
    return True
```

#### 回调处理

```python
def _on_state_update(self, state: BotState):
    """状态更新回调"""
    if self.state_manager:
        self.state_manager.update(state)
    
    # 记录权益历史
    self.equity_history.append({
        'time': state.last_update,
        'value': state.total_value
    })

def _on_trade_executed(self, trade: Dict):
    """交易执行回调"""
    message = f"{trade['action'].upper()} {trade['amount']:.6f} {trade['asset']}"
    self._add_event(message)

def _on_error(self, error: str):
    """错误回调"""
    self._add_event(f"ERROR: {error}", level="error")
```

### StateManager

> [!info] 文件位置
> `src/gui/services/state_manager.py`

StateManager提供响应式状态管理，用于UI数据绑定。

```python
class StateManager:
    """响应式状态管理器"""
    
    def __init__(self):
        self._state = {}
        self._callbacks = []
    
    def update(self, state: BotState):
        """更新状态"""
        self._state = {
            'is_running': state.is_running,
            'balance': state.balance,
            'total_value': state.total_value,
            'positions': state.positions,
            # ...
        }
        self._notify()
    
    def subscribe(self, callback):
        """订阅状态变化"""
        self._callbacks.append(callback)
    
    def _notify(self):
        """通知所有订阅者"""
        for callback in self._callbacks:
            callback(self._state)
```

---

## 3. 页面组件 (pages/)

### Dashboard (dashboard.py)

主仪表盘，展示核心指标和图表。

#### 功能模块

```mermaid
graph TB
    subgraph Dashboard
        METRICS["核心指标卡片<br/>Balance/Total Value/Return%/Sharpe"]
        CHART["权益曲线图<br/>Plotly"]
        POSITIONS["持仓列表<br/>实时PnL"]
        EVENTS["活动日志<br/>最近事件"]
    end
```

#### 核心代码

```python
def create_dashboard(bot_service: BotService, state_manager: StateManager):
    """创建Dashboard页面"""
    state = bot_service.get_state()
    
    # 指标卡片行
    with ui.row().classes('w-full gap-4'):
        create_metric_card('💰 Balance', f"${state.balance:,.2f}")
        create_metric_card('📈 Total Value', f"${state.total_value:,.2f}")
        create_metric_card('📊 Return', f"{state.total_return_pct:+.2f}%")
        create_metric_card('📉 Sharpe', f"{state.sharpe_ratio:.2f}")
    
    # 权益曲线
    with ui.card().classes('w-full mt-4'):
        ui.label('Equity Curve').classes('text-xl font-bold')
        # Plotly图表...
    
    # 持仓列表
    with ui.card().classes('w-full mt-4'):
        ui.label('Active Positions').classes('text-xl font-bold')
        create_positions_table(state.positions)
    
    # 活动日志
    with ui.card().classes('w-full mt-4'):
        ui.label('Recent Activity').classes('text-xl font-bold')
        events = bot_service.get_recent_events()
        # 显示事件列表...
```

### Recommendations (recommendations.py)

AI推荐页面，用于Manual模式下审批交易提案。

#### 功能模块

```mermaid
sequenceDiagram
    participant AI as LLM
    participant ENG as Engine
    participant GUI as Recommendations页面
    participant User as 用户
    
    AI->>ENG: 生成交易决策
    ENG->>ENG: 创建TradeProposal
    ENG->>GUI: 更新pending_proposals
    
    GUI->>User: 显示待审批提案
    User->>GUI: 点击批准/拒绝
    GUI->>ENG: approve_proposal/reject_proposal
    ENG->>ENG: 执行交易或标记拒绝
```

#### 核心代码

```python
def create_recommendations(bot_service: BotService, state_manager: StateManager):
    """创建AI推荐页面"""
    state = bot_service.get_state()
    proposals = state.pending_proposals
    
    if not proposals:
        ui.label('No pending proposals').classes('text-gray-400')
        return
    
    for proposal in proposals:
        with ui.card().classes('w-full mb-4'):
            # 提案头部
            with ui.row().classes('w-full justify-between'):
                ui.label(f"{proposal['action'].upper()} {proposal['asset']}")
                ui.label(f"Confidence: {proposal['confidence']:.0f}%")
            
            # 交易参数
            ui.label(f"Entry: ${proposal['entry_price']:,.2f}")
            ui.label(f"TP: ${proposal['tp_price']:,.2f}" if proposal['tp_price'] else "")
            ui.label(f"SL: ${proposal['sl_price']:,.2f}" if proposal['sl_price'] else "")
            
            # 理由
            ui.label(proposal['rationale']).classes('text-sm text-gray-400')
            
            # 操作按钮
            with ui.row():
                ui.button('Approve', on_click=lambda p=proposal: approve(p))
                ui.button('Reject', on_click=lambda p=proposal: reject(p))
```

### Positions (positions.py)

持仓管理页面，显示当前持仓并支持手动平仓。

```python
def create_positions(bot_service: BotService, state_manager: StateManager):
    """创建持仓页面"""
    state = bot_service.get_state()
    
    # 持仓表格
    columns = [
        {'name': 'asset', 'label': 'Asset', 'field': 'symbol'},
        {'name': 'side', 'label': 'Side', 'field': 'side'},
        {'name': 'size', 'label': 'Size', 'field': 'quantity'},
        {'name': 'entry', 'label': 'Entry', 'field': 'entry_price'},
        {'name': 'current', 'label': 'Current', 'field': 'current_price'},
        {'name': 'pnl', 'label': 'PnL', 'field': 'unrealized_pnl'},
        {'name': 'actions', 'label': 'Actions', 'field': 'actions'},
    ]
    
    rows = []
    for pos in state.positions:
        rows.append({
            'symbol': pos['symbol'],
            'side': 'LONG' if pos['quantity'] > 0 else 'SHORT',
            'quantity': abs(pos['quantity']),
            'entry_price': pos['entry_price'],
            'current_price': pos['current_price'],
            'unrealized_pnl': pos['unrealized_pnl'],
            'actions': create_close_button(pos['symbol'])
        })
    
    ui.table(columns=columns, rows=rows)
```

### History (history.py)

交易历史页面，从日记文件加载历史记录。

```python
def create_history(bot_service: BotService, state_manager: StateManager):
    """创建历史页面"""
    # 筛选器
    with ui.row().classes('gap-4 mb-4'):
        asset_select = ui.select(['All', 'BTC', 'ETH', 'SOL'], label='Asset')
        action_select = ui.select(['All', 'buy', 'sell', 'hold'], label='Action')
    
    # 加载历史
    history = bot_service.get_trade_history(
        asset=asset_select.value if asset_select.value != 'All' else None,
        action=action_select.value if action_select.value != 'All' else None
    )
    
    # 显示表格
    # ...
```

### Market (market.py)

市场数据页面，展示各资产的价格、指标、资金费率。

```python
def create_market(bot_service: BotService, state_manager: StateManager):
    """创建市场页面"""
    state = bot_service.get_state()
    
    for market in state.market_data:
        with ui.card().classes('w-full mb-4'):
            ui.label(f"{market['asset']}").classes('text-xl font-bold')
            ui.label(f"Price: ${market['current_price']:,.2f}")
            
            # 指标显示
            with ui.expansion('Indicators', icon='analytics'):
                ui.label(f"EMA20 (5m): {market['intraday']['ema20'][-1]:.2f}")
                ui.label(f"RSI14 (5m): {market['intraday']['rsi14'][-1]:.1f}")
                ui.label(f"Funding: {market['funding_annualized_pct']:.2f}% annualized")
            
            # 指标图表
            create_indicator_chart(market)
```

### Reasoning (reasoning.py)

AI推理日志页面，展示LLM的决策推理过程。

```python
def create_reasoning(bot_service: BotService, state_manager: StateManager):
    """创建推理页面"""
    state = bot_service.get_state()
    reasoning = state.last_reasoning
    
    if reasoning:
        # 推理过程
        with ui.card().classes('w-full mb-4'):
            ui.label('AI Reasoning').classes('text-xl font-bold mb-2')
            ui.label(reasoning.get('reasoning', '')).classes('text-sm whitespace-pre-wrap')
        
        # 决策详情
        for decision in reasoning.get('trade_decisions', []):
            with ui.card().classes('w-full mb-2'):
                ui.label(f"{decision['action'].upper()} {decision['asset']}")
                ui.label(decision['rationale'])
    else:
        ui.label('No reasoning data available')
```

### Settings (settings.py)

设置页面，配置API密钥、交易参数。

```python
def create_settings(bot_service: BotService, state_manager: StateManager):
    """创建设置页面"""
    config = await bot_service.get_current_config()
    
    with ui.card().classes('w-full'):
        ui.label('Configuration').classes('text-xl font-bold mb-4')
        
        # API密钥
        with ui.expansion('API Keys', icon='key'):
            ui.input('TAAPI API Key', value=config.get('taapi_key', ''))
            ui.input('Hyperliquid Private Key', value=config.get('hyperliquid_private_key', ''))
            ui.input('OpenRouter API Key', value=config.get('openrouter_key', ''))
        
        # 交易参数
        with ui.expansion('Trading', icon='trending_up'):
            ui.input('Assets (space-separated)', value=' '.join(config.get('assets', [])))
            ui.select(['5m', '15m', '1h', '4h'], label='Interval', value=config.get('interval'))
            ui.select(['auto', 'manual'], label='Mode', value=config.get('trading_mode'))
        
        # 保存按钮
        ui.button('Save Configuration', on_click=save_config)
```

---

## 4. 组件 (components/)

### Header (header.py)

```python
def create_header(state_manager: StateManager):
    """创建顶部导航栏"""
    with ui.header().classes('bg-gray-900 p-4'):
        with ui.row().classes('w-full items-center justify-between'):
            # Logo
            ui.label('🤖 AI Trading Bot').classes('text-xl font-bold')
            
            # 状态指示器
            with ui.row():
                status_indicator = ui.label('● Stopped').classes('text-red-500')
                
                # 启动/停止按钮
                start_btn = ui.button('Start', on_click=start_bot)
                stop_btn = ui.button('Stop', on_click=stop_bot).props('disable')
```

### Sidebar (sidebar.py)

```python
def create_sidebar():
    """创建侧边栏导航"""
    with ui.column().classes('w-64 bg-gray-800 p-4'):
        for page_id, label, tooltip in menu_items:
            btn = ui.button(label, on_click=lambda p=page_id: navigate(p))
            btn.classes('w-full justify-start text-left')
            btn.props('flat')
            with btn:
                ui.tooltip(tooltip)
```

---

## 5. 样式系统

### 全局样式

```css
/* 全局字体 */
* { font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }

/* 指标卡片 */
.metric-card {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border-radius: 12px;
    padding: 24px;
    box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
}

/* 正负颜色 */
.positive { color: #10b981 !important; }
.negative { color: #ef4444 !important; }

/* 按钮样式 */
.q-btn { text-transform: none !important; }

/* 滚动条样式 */
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: #1f2937; }
::-webkit-scrollbar-thumb { background: #4b5563; border-radius: 4px; }
```

---

## 相关文档

- [[../architecture/system-architecture|系统架构设计]]
- [[backend-modules|后端模块详解]]
- [[../guides/development-guide|开发指南]]