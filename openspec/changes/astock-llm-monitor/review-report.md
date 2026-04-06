# A股LLM监控方案全面审查报告

## 一、Proposal审查

### 🔴 识别的缺陷

#### 1. A股特有场景遗漏
**问题**：Proposal中提到了T+1、涨跌停、板块轮动，但没有定义对应的capability来处理这些特殊性。

**遗漏场景**：
- **集合竞价阶段（9:15-9:25）**：开盘前5分钟撮合，这段时间数据特殊
- **盘后固定价格交易**：科创板/创业板15:05-15:30有盘后交易
- **北交所股票**：涨跌幅30%，与主板/创业板规则不同
- **ST股票**：涨跌幅5%，特殊标记股票的处理
- **停牌/复牌**：股票暂停交易和恢复交易的监控
- **新股上市**：前5个交易日无涨跌限制的特殊处理

**改进建议**：
- 新增 `astock-market-rules` capability，专门处理A股交易规则
- 在 `astock-data-source` 中增加股票状态检测（停牌、ST、新股）

#### 2. 财务数据缺失
**问题**：Proposal提到"财务指标"但未定义具体内容，对于A股投资分析，财务数据至关重要。

**遗漏**：
- PE/PB/ROE等估值指标
- 财务报表数据（营收、净利润、毛利率）
- 季报/年报披露时间监控

**改进建议**：
- 新增 `financial-data` capability，或扩展 `astock-data-source` 包含财务数据获取
- 添加财报披露日历监控

#### 3. 合规风险定义不足
**问题**：提到"不自动交易规避合规风险"，但没有详细说明哪些监控行为可能涉及合规问题。

**潜在合规风险**：
- 新闻抓取可能涉及版权问题
- 公告内容转发可能涉及信息披露合规
- LLM分析建议可能被视为投资咨询（需备案）

**改进建议**：
- 在Proposal中添加"合规边界"章节，明确：
  - 禁止行为：不转发完整公告原文，只提取摘要
  - 允许行为：技术分析、新闻摘要
  - 声明：系统仅供个人研究使用，不构成投资建议

---

## 二、Design审查

### 🔴 识别的缺陷

#### 1. Akshare数据可靠性未验证
**问题**：Akshare作为主数据源，但其API稳定性未经验证。

**风险**：
- Akshare是开源项目，API可能随上游网站变化而失效
- 部分接口（如分钟级K线）可能不稳定
- 新闻接口依赖东方财富网站，易被封

**改进建议**：
- 增加数据源健康检查机制
- 设计数据质量监控：对比不同数据源结果
- 考虑使用 efinance（东方财富官方库）替代部分Akshare功能
- 添加离线数据备份机制（本地存储历史K线）

#### 2. pandas-ta指标覆盖度不足
**问题**：A股常用指标不仅限于列出的EMA/MACD/RSI/KDJ/BOLL。

**遗漏指标**：
- **筹码分布**：A股特有概念，pandas-ta不支持
- **主力资金**：大单净流入、主力成本线
- **涨跌停统计**：连板天数、涨停打开次数
- **龙虎榜数据**：游资动向分析

**改进建议**：
- 使用自定义函数实现A股特有指标
- 考虑集成 `efinance` 或 `tushare` 的资金流向数据
- 在design中明确：哪些指标本地计算，哪些需要外部数据

#### 3. 新闻抓取方案不可靠
**问题**：依赖网站爬虫风险高，东方财富/新浪可能随时封IP。

**改进建议**：
- 优先使用 Akshare 内置的新闻接口（如果有）
- 使用 RSS feed 替代直接爬虫（更稳定）
- 添加备用新闻源：同花顺、证券时报RSS
- 设计"新闻缓存+延迟更新"机制，减少实时抓取压力

#### 4. 监控引擎继承模式不适合
**问题**：TradingBotEngine设计用于24/7交易执行，A股监控仅需交易时间运行。

**架构差异**：
| TradingBotEngine | AStockMonitorEngine需求 |
|-----------------|------------------------|
| 无限循环 | 仅交易时间循环 |
| 即时执行交易 | 延迟分析报告 |
| 全天候状态更新 | 收盘后停止 |

**改进建议**：
- 不要直接继承，而是抽取共同部分为 `BaseMonitorEngine`
- 新建 `TradingBotEngine` 和 `AStockMonitorEngine` 继承基类
- A股引擎增加：交易日历、交易时间检测、停牌处理

#### 5. 风险缓解措施不够具体
**问题**：Risk表格中的缓解措施过于笼统。

**改进建议**：
- 每个风险需要具体的实现方案：
  - "Akshare API变更" → 定义 `DataSourceAdapter` 接口，支持热切换
  - "网站封IP" → 使用 `requests.Session` + User-Agent轮换 + 代理池
  - "企业微信失效" → 定期心跳检测 + 邮件备用通道

---

## 三、Specs审查

### 🔴 识别的缺陷

#### 1. 边界值定义不精确

**问题示例**：
- `risk-alert`: "5% in 15 minutes" - 主板ST股票跌幅限制只有5%，这个阈值不合理
- `risk-alert`: "-9%" for limit down warning - 创业板是-20%，科创板是-20%，北交所是-30%

**改进建议**：
- 根据股票类型动态调整阈值：
  ```python
  def get_limit_threshold(stock_type: str) -> float:
      if stock_type == "ST": return 0.05
      elif stock_type == "创业板": return 0.20
      elif stock_type == "北交所": return 0.30
      else: return 0.10  # 主板
  ```

#### 2. 集合竞价场景遗漏
**问题**：所有specs都假设交易时间9:30-15:00，但没有处理集合竞价阶段。

**遗漏场景**：
- 9:15-9:25集合竞价期间的价格变动监控
- 开盘价异常检测

**改进建议**：
- 在 `astock-monitor-engine` 中添加：
  ```
  ### Requirement: System handles pre-market auction phase
  #### Scenario: Monitor auction phase prices
  - **WHEN** time is between 9:15 and 9:25
  - **THEN** system monitors auction prices (撮合价) and detects unusual opening
  ```

#### 3. 新闻分析的A股特有场景遗漏

**遗漏**：
- 行业研报分析（券商研报摘要）
- 政策文件解读（证监会公告、发改委文件）
- 宏观经济数据发布（CPI、PMI等）

**改进建议**：
- 新增 `macro-analysis` capability
- 扩展 `news-analysis` 支持研报类型识别

#### 4. 报告生成的节假日处理

**遗漏**：
- 节假日前最后一个交易日报告（节前提醒）
- 节后开盘报告（回顾节间重大事件）

**改进建议**：
- 在 `report-generation` 中添加节假日特殊报告场景

---

## 四、Tasks审查

### 🔴 识别的缺陷

#### 1. 任务遗漏

**遗漏任务**：
- 交易日历集成任务（判断节假日）
- 股票类型检测任务（主板/创业板/科创板/北交所/ST）
- 停牌/复牌状态监控任务
- 财务数据获取任务（PE/PB等）
- 数据源健康检查任务

**改进建议**：
- 新增阶段：`## 13. Market Rules & Calendar`
  - 交易日历获取（从Akshare或tushare）
  - 股票属性检测（交易所、板块、是否ST）
  - 停牌状态监控
  - 节假日特殊处理

#### 2. 任务顺序问题

**问题**：GUI任务(阶段10)在数据库模型(阶段11)之前，但GUI依赖数据库。

**改进建议**：
- 调整顺序：阶段11→阶段10
- 或者拆分：11.1-11.3(基础模型)→阶段10(GUI)→11.4-11.6(扩展模型)

#### 3. 任务粒度不均匀

**问题**：部分任务过大。
- 2.1 "Create data_source.py with base class structure" - 需要拆分
- 8.5 "Implement monitoring cycle orchestration" - 实际包含7个步骤

**改进建议**：
- 拆分大任务为具体步骤
- 每个任务应可在1-2小时内完成

---

## 五、兼容性审查

### 🔴 识别的缺陷

#### 1. 代码结构冲突风险

**问题**：新增 `src/backend/astock/` 目录与现有 `src/backend/trading/` 结构不一致。

**改进建议**：
- 考虑重构为统一的模块命名：
  - `src/backend/markets/crypto/` - 加密货币模块
  - `src/backend/markets/astock/` - A股模块
  - `src/backend/core/` - 共享核心（LLM、GUI、DB）

#### 2. 数据库表命名冲突

**问题**：现有 `trades`, `positions` 表名与A股概念冲突（A股不叫trade）。

**改进建议**：
- A股表使用前缀：`astock_quotes`, `astock_positions`
- 或使用独立数据库 `astock.db`

#### 3. 配置系统扩展困难

**问题**：现有 `config_loader.py` 直接返回 CONFIG dict，难以支持多模式。

**改进建议**：
- 重构为配置管理器：
  ```python
  class ConfigManager:
      def get_mode(self) -> str:  # "crypto" or "astock"
      def get(self, key: str, default=None)
  ```
- 支持模式切换

---

## 六、总结与优先改进项

### 高优先级改进（必须）

| 序号 | 缺陷 | 改进方案 | 添加位置 |
|------|------|----------|----------|
| 1 | A股交易规则遗漏 | 新增 `astock-market-rules` capability | Proposal |
| 2 | 涨跌停阈值不精确 | 动态阈值计算函数 | specs/risk-alert |
| 3 | 交易日历缺失 | 新增阶段13 | tasks |
| 4 | 集合竞价遗漏 | 添加9:15-9:25监控场景 | specs/monitor-engine |
| 5 | 新闻爬虫不可靠 | RSS备用方案 | design |

### 中优先级改进（建议）

| 序号 | 缺陷 | 改进方案 |
|------|------|----------|
| 6 | 财务数据缺失 | 扩展data-source capability |
| 7 | 监控引擎继承不适合 | 抽取BaseMonitorEngine基类 |
| 8 | 风险缓解不具体 | 每个风险添加具体实现方案 |
| 9 | 任务顺序问题 | 调整阶段10和11顺序 |
| 10 | 配置系统扩展困难 | 重构ConfigManager |

### 低优先级改进（可选）

| 序号 | 缺陷 | 改进方案 |
|------|------|----------|
| 11 | 北交所股票未考虑 | 在market-rules中添加 |
| 12 | 研报分析遗漏 | 后续版本扩展 |
| 13 | 代码结构统一 | 大重构，推迟到后续版本 |

---

## 七、改进后的架构建议

```
src/
├── core/                    # 共享核心（新增）
│   ├── llm_engine.py        # LLM调用抽象
│   ├── config_manager.py    # 配置管理器
│   └── base_monitor.py      # 监控引擎基类
│
├── markets/                 # 按市场分类（重构）
│   ├── crypto/              # 加密货币模块（原backend）
│   │   ├── trading/         # 交易执行
│   │   ├── indicators/      # 指标计算
│   │   └── data_source.py   # Hyperliquid API
│   │
│   └── astock/              # A股模块（新增）
│   ├── data_source.py       # Akshare/Tushare
│   ├── indicators.py        # pandas-ta + 自定义
│   ├── market_rules.py      # 交易规则（涨跌停、ST等）
│   ├── news_analyzer.py     # 新闻分析
│   ├── risk_alert.py        # 风险预警
│   ├── monitor_engine.py    # A股监控引擎
│   └── calendar.py          # 交易日历
│
├── push/                    # 推送模块（共享）
│   ├── wecom.py             # 企业微信
│   └── telegram.py          # Telegram（保留）
│
├── reports/                 # 报告模块（共享）
│   └── generator.py         # 报告生成器
│
├── gui/                     # GUI（修改）
│   ├── pages/
│   │   ├── dashboard.py     # 统一仪表盘（支持切换模式）
│   │   ├── watchlist.py     # 自选股（A股专用）
│   │   └── settings.py      # 统一设置页
│   └── app.py               # 主应用（模式选择）
│
└── database/                # 数据库（扩展）
    ├── models_crypto.py     # 加密货币表
    ├── models_astock.py     # A股表
    └── db_manager.py        # 统一管理器
```

---

## 八、下一步行动

1. **更新Proposal**：添加 `astock-market-rules` capability 和合规边界章节 ✅ 已完成
2. **更新Design**：添加RSS新闻方案、BaseMonitorEngine设计 ✅ 已完成
3. **更新Specs**：修复边界值、添加集合竞价场景 ✅ 已完成
4. **更新Tasks**：新增阶段13、调整顺序、拆分大任务 ✅ 已完成

---

## 九、改进完成总结

### 已完成的改进

| 原缺陷 | 改进内容 | 状态 |
|--------|----------|------|
| A股交易规则遗漏 | 新增 `astock-market-rules` capability | ✅ |
| 涨跌停阈值不精确 | 添加D7动态阈值设计，StockType枚举 | ✅ |
| 交易日历缺失 | 新增D8交易日历设计，阶段3独立模块 | ✅ |
| 集合竞价遗漏 | specs中添加9:15-9:25监控场景 | ✅ |
| 新闻爬虫不可靠 | D3添加RSS优先+API备用方案 | ✅ |
| 财务数据缺失 | data-source增加财务指标获取任务 | ✅ |
| 监控引擎继承不适合 | 新增D5 BaseMonitorEngine基类设计 | ✅ |
| 风险缓解不具体 | 更新Risks表格，添加具体实现方案 | ✅ |
| 任务顺序问题 | 重新调整阶段顺序（数据库在GUI之前） | ✅ |
| 任务粒度不均匀 | 拆分大任务，如阶段9拆分为19个子任务 | ✅ |
| 股票类型检测遗漏 | 新增股票属性检测任务(2.8)和模块(3.2-3.4) | ✅ |
| 数据源健康检查缺失 | 新增DataSourceHealthChecker(2.2) | ✅ |
| 合规边界未定义 | Proposal添加合规边界章节 | ✅ |

### 任务数量变化

- 原任务数：89个
- 新任务数：**110个**（新增21个任务）

### 新增模块

- `src/core/base_monitor.py` - 监控引擎基类
- `src/backend/astock/market_rules.py` - 交易规则处理
- `src/backend/astock/calendar.py` - 交易日历

### 架构优化

- 抽取 `BaseMonitorEngine` 基类，便于扩展其他市场
- 数据源支持热切换（Akshare → Tushare → efinance）
- 动态阈值设计支持所有A股板块

---

**改进方案已全部实施完成，artifacts已更新。**