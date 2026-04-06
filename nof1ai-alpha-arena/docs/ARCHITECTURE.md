# A股LLM监控系统 - 架构图

## 系统架构概览

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              用户界面层 (GUI)                                │
│                                                                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │  Dashboard  │  │  Watchlist  │  │   Alerts    │  │  Settings   │        │
│  │  仪表盘页面  │  │  自选股页面  │  │  预警页面   │  │  设置页面   │        │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘        │
│         │                │                │                │               │
│  ┌──────┴────────────────┴────────────────┴────────────────┴──────┐        │
│  │                    AStockService (服务层)                       │        │
│  └─────────────────────────────┬──────────────────────────────────┘        │
└─────────────────────────────────┼───────────────────────────────────────────┘
                                  │
┌─────────────────────────────────┼───────────────────────────────────────────┐
│                         业务逻辑层 (Backend)                                │
│                                  │                                          │
│  ┌───────────────────────────────┴───────────────────────────────┐          │
│  │                   AStockMonitorEngine                          │          │
│  │                   (继承 BaseMonitorEngine)                      │          │
│  └───────────────────────────────┬───────────────────────────────┘          │
│                                  │                                          │
│  ┌───────────┬───────────┬───────┴───────┬───────────┬───────────┐          │
│  │           │           │               │           │           │          │
│  ▼           ▼           ▼               ▼           ▼           ▼          │
│ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐    │
│ │ 数据源  │ │ 技术指标│ │ 风险预警│ │ 新闻分析│ │ 报告生成│ │LLM分析  │    │
│ │DataSource│ │Indicators│ │RiskAlert│ │ News    │ │Reports  │ │Analysis │    │
│ └────┬────┘ └─────────┘ └─────────┘ └────┬────┘ └─────────┘ └─────────┘    │
│      │                                  │                                  │
└──────┼──────────────────────────────────┼──────────────────────────────────┘
       │                                  │
┌──────┼──────────────────────────────────┼──────────────────────────────────┐
│      │         数据源层 (Data)           │                                  │
│      ▼                                  ▼                                  │
│ ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐         │
│ │   Akshare   │  │   Tushare   │  │  efinance   │  │  Feedparser │         │
│ │  (主数据源)  │  │  (备用源)   │  │ (分钟数据)  │  │  (RSS新闻)  │         │
│ └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘         │
│                                                                             │
│ ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                          │
│ │  OpenRouter │  │ 企业微信API │  │   SQLite    │                          │
│ │  (LLM服务)  │  │  (推送服务)  │  │  (数据库)   │                          │
│ └─────────────┘  └─────────────┘  └─────────────┘                          │
└─────────────────────────────────────────────────────────────────────────────┘
```

## 模块依赖关系

```
main_astock.py
    │
    ├── src/gui/app_astock.py
    │       ├── pages/astock_dashboard.py
    │       ├── pages/watchlist.py
    │       ├── pages/alerts.py
    │       └── pages/astock_settings.py
    │
    └── src/backend/astock/monitor_engine.py
            │
            ├── data_source.py ────── Akshare, Tushare, efinance
            │
            ├── calendar.py ───────── TradingCalendar
            │
            ├── market_rules.py ───── StockType, Thresholds
            │
            ├── indicators.py ─────── pandas-ta
            │
            ├── risk_alert.py
            │       └── RiskAlertManager
            │
            ├── analysis_agent.py ─── OpenRouter API
            │
            └── news/
                    ├── fetcher.py ─── RSS, Akshare
                    └── analyzer.py ── LLM Sentiment
```

## 数据流图

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              监控周期数据流                                  │
└─────────────────────────────────────────────────────────────────────────────┘

    ┌──────────────┐
    │  启动监控    │
    └──────┬───────┘
           │
           ▼
    ┌──────────────┐     否
    │ 是否交易日？ │─────────────┐
    └──────┬───────┘             │
           │ 是                   │
           ▼                      │
    ┌──────────────┐     否      ▼
    │ 是否交易时间？│───────► 等待下一周期
    └──────┬───────┘
           │ 是
           ▼
    ┌──────────────────────────────────────────────────────────────┐
    │                        监控周期                               │
    │                                                              │
    │  1. 获取行情 ──► 2. 获取K线 ──► 3. 计算指标                  │
    │       │              │              │                        │
    │       ▼              ▼              ▼                        │
    │  ┌─────────┐   ┌─────────┐   ┌─────────┐                     │
    │  │ 实时价格 │   │ 历史数据 │   │ MA/RSI  │                     │
    │  │ 成交量   │   │ OHLCV   │   │ MACD/KDJ│                     │
    │  └─────────┘   └─────────┘   └─────────┘                     │
    │                                                              │
    │  4. 获取新闻 ──► 5. LLM分析 ──► 6. 风险检测                  │
    │       │              │              │                        │
    │       ▼              ▼              ▼                        │
    │  ┌─────────┐   ┌─────────┐   ┌─────────┐                     │
    │  │ RSS新闻 │   │ 情感分析 │   │ 预警触发│                     │
    │  │ 公告解析 │   │ 趋势判断 │   │ 推送通知│                     │
    │  └─────────┘   └─────────┘   └─────────┘                     │
    │                                                              │
    │                       7. 更新状态                            │
    └──────────────────────────────────────────────────────────────┘
           │
           ▼
    ┌──────────────┐
    │  更新GUI     │
    │  记录日志    │
    └──────┬───────┘
           │
           ▼
    ┌──────────────┐
    │  等待下一周期 │
    │  (默认5分钟)  │
    └──────────────┘
```

## 目录结构

```
nof1ai-alpha-arena/
├── main_astock.py              # A股应用入口
├── main.py                     # 加密货币应用入口
├── requirements.txt            # 依赖包
├── .env.astock                 # A股配置模板
│
├── src/
│   ├── core/
│   │   └── base_monitor.py     # 监控引擎基类
│   │
│   ├── backend/
│   │   ├── astock/
│   │   │   ├── data_source.py  # 数据源模块
│   │   │   ├── calendar.py     # 交易日历
│   │   │   ├── market_rules.py # 市场规则
│   │   │   ├── indicators.py   # 技术指标
│   │   │   ├── risk_alert.py   # 风险预警
│   │   │   ├── monitor_engine.py # 监控引擎
│   │   │   └── analysis_agent.py # LLM分析
│   │   │
│   │   ├── news/
│   │   │   ├── fetcher.py      # 新闻获取
│   │   │   └── analyzer.py     # 新闻分析
│   │   │
│   │   ├── push/
│   │   │   └── wecom.py        # 企业微信推送
│   │   │
│   │   └── reports/
│   │       └── generator.py    # 报告生成
│   │
│   ├── gui/
│   │   ├── app_astock.py       # A股应用入口
│   │   ├── pages/
│   │   │   ├── astock_dashboard.py
│   │   │   ├── watchlist.py
│   │   │   ├── alerts.py
│   │   │   └── astock_settings.py
│   │   └── services/
│   │       ├── astock_service.py
│   │       └── astock_state_manager.py
│   │
│   └── database/
│       └── models.py           # 数据库模型
│
├── tests/
│   ├── test_data_source.py
│   ├── test_calendar.py
│   ├── test_market_rules.py
│   ├── test_indicators.py
│   ├── test_risk_alert.py
│   ├── test_news_fetcher.py
│   ├── test_news_analyzer.py
│   ├── test_wecom.py
│   ├── test_report_generator.py
│   ├── test_monitor_engine.py
│   ├── test_analysis_agent.py
│   └── test_astock_models.py
│
└── docs/
    ├── ASTOCK_USER_GUIDE.md    # 用户指南
    └── WECOM_WEBHOOK_GUIDE.md  # Webhook配置
```

## 关键类关系

```
                    BaseMonitorEngine (抽象基类)
                           │
            ┌──────────────┴──────────────┐
            │                             │
    TradingBotEngine              AStockMonitorEngine
    (加密货币24/7)                (A股交易时间)
            │                             │
            │                    ┌────────┴────────┐
            │                    │                 │
            │             TradingCalendar    AStockState
            │                    │                 │
            │             ┌──────┴──────┐   ┌──────┴──────┐
            │             │             │   │             │
            │        is_trading_day  is_trading_hours  watchlist
            │                                         quotes
            │                                         indicators
            │                                         alerts
```

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | NiceGUI 2.0+ |
| 后端 | Python 3.9+ |
| 数据库 | SQLAlchemy + SQLite |
| 数据源 | Akshare, Tushare, efinance |
| 技术指标 | pandas-ta |
| LLM | OpenRouter (DeepSeek/GPT/Claude) |
| 推送 | 企业微信 Webhook |
| 测试 | pytest |