## Why

现有项目（nof1.ai Alpha Arena）是一个加密货币AI自主交易机器人，无法直接应用于A股市场。A股具有独特特点：

| 特性 | 说明 |
|------|------|
| T+1交易限制 | 当日买入次日才能卖出 |
| 固定交易时间 | 9:30-11:30, 13:00-15:00（集合竞价9:15-9:25） |
| 涨跌停机制 | 主板±10%、创业板/科创板±20%、北交所±30%、ST股±5% |
| 板块轮动 | 概念炒作、政策敏感性强 |
| 停牌复牌 | 股票可能暂停交易数日甚至数月 |

用户需要一个**LLM驱动的A股监控与分析工具**，而非全自动交易系统（规避合规风险）。该方案将：
- 实现个股、板块、市场整体的多维度监控
- 利用LLM进行技术分析、新闻解读、风险预警
- 自动生成日报/周报，推送关键信息到手机

## What Changes

### 新增模块
- **A股数据源模块**：集成Akshare/Tushare获取实时行情、历史数据、板块信息、指数数据
- **A股技术指标模块**：本地计算EMA、MACD、RSI、KDJ、BOLL等指标（替代TAAPI）
- **新闻/公告分析模块**：抓取财经新闻、公司公告，LLM提炼关键信息判断利好/利空
- **风险预警模块**：监控异常波动、跌停预警、利空消息、资金异动等风险信号
- **报告生成模块**：每日/每周自动生成监控股票池的分析报告
- **企业微信推送模块**：替代Telegram，推送预警和报告到手机

### 修改模块
- **GUI Dashboard**：适配A股数据展示（涨跌停状态、板块信息、A股图表）
- **LLM引擎提示词**：修改TradingAgent的system prompt，适配A股分析逻辑
- **配置系统**：添加A股特定配置项（股票池、监控间隔、推送渠道等）

### 移除/禁用模块
- **交易执行模块**：禁用Hyperliquid交易API（仅保留监控分析）
- **加密货币特定逻辑**：移除杠杆、Funding Rate、Open Interest等概念

## Capabilities

### New Capabilities

- `astock-data-source`: A股数据获取能力 - 使用Akshare/Tushare获取实时行情、历史K线、板块数据、指数数据、财务指标（PE/PB/ROE）、龙虎榜数据
- `astock-indicators`: A股技术指标计算能力 - 本地计算EMA、MACD、RSI、KDJ、BOLL、量价关系等指标，支持A股特有指标（筹码分布、主力资金）
- `astock-market-rules`: A股交易规则处理能力 - 处理涨跌停阈值（主板/创业板/科创板/北交所/ST）、交易日历、停牌状态、集合竞价阶段、新股上市特殊规则
- `news-analysis`: 新闻/公告分析能力 - 抓取财经新闻、公司公告，LLM提炼关键信息并判断市场影响，支持研报摘要、政策文件解读
- `risk-alert`: 风险预警能力 - 监控异常波动、跌停风险、利空消息、资金异动等风险信号，触发预警推送（动态阈值）
- `report-generation`: 报告生成能力 - 每日收盘后生成日报，每周生成周报，汇总监控股票池的分析结论
- `wecom-push`: 企业微信推送能力 - 集成企业微信Webhook，推送预警消息和报告摘要到手机
- `astock-monitor-engine`: A股监控引擎 - 核心监控循环，整合数据获取、指标计算、LLM分析、预警触发，仅交易时间运行

### Modified Capabilities

- `gui-dashboard`: 需修改适配A股数据展示 - 添加涨跌停状态、板块信息、A股特有图表样式
- `gui-watchlist`: 新增自选股池管理页面 - 用户可添加/删除监控股票，设置关注重点
- `state-management`: 需修改状态结构 - 适配A股数据格式（股票代码、板块归属等）

## Impact

### 新增代码路径
- `src/backend/astock/` - A股数据源、指标计算、监控引擎
- `src/backend/news/` - 新闻抓取与分析
- `src/backend/push/` - 推送通知模块
- `src/backend/reports/` - 报告生成模块
- `src/gui/pages/watchlist.py` - 自选股管理页面
- `src/gui/pages/alerts.py` - 预警历史页面

### 修改代码路径
- `src/gui/pages/dashboard.py` - 适配A股展示
- `src/backend/agent/decision_maker.py` - 修改LLM提示词
- `src/backend/config_loader.py` - 添加A股配置
- `src/database/models.py` - 添加A股相关数据表

### 新依赖包
- `akshare` - A股数据源
- `tushare` - 备用数据源（需token）
- `pandas-ta` - 技术指标计算
- `requests` - 新闻抓取
- 企业微信API依赖

### 数据库变更
新增表：`astock_stocks`（股票信息）、`astock_alerts`（预警记录）、`astock_reports`（报告存档）、`news_entries`（新闻条目）、`trading_calendar`（交易日历）、`stock_attributes`（股票属性：板块、是否ST等）

## 合规边界

### 允许行为（系统核心功能）
- ✅ 技术指标分析和趋势判断
- ✅ 公开新闻摘要和关键信息提取（不转发原文）
- ✅ 风险信号检测和预警推送
- ✅ 个人自选股监控和报告生成

### 禁止行为（规避合规风险）
- ❌ 自动执行交易（违反证券投资咨询规定）
- ❌ 转发完整公告原文（涉及信息披露合规）
- ❌ 提供具体买卖建议（可能被视为投资咨询）
- ❌ 高频实时数据获取（可能违反数据源使用条款）

### 免责声明
本系统仅供个人研究学习使用，不构成任何投资建议。LLM分析结果仅供参考，投资决策由用户自行负责。