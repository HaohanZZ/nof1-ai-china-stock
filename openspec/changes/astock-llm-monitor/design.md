## Context

### 背景
现有项目（nof1.ai Alpha Arena）是一个加密货币自主交易机器人，核心架构：
- **NiceGUI桌面应用**：Python GUI框架，支持实时更新
- **OpenRouter LLM集成**：多模型支持（GPT、DeepSeek、Qwen、Grok）
- **Hyperliquid交易API**：加密货币永续合约交易
- **TAAPI技术指标**：云端API获取EMA、MACD、RSI等指标
- **SQLAlchemy数据库**：交易历史、持仓、决策日志

### A股市场约束
| 特性 | 加密货币 | A股 |
|------|---------|-----|
| 交易时间 | 24/7 | 9:15-9:25(集合竞价), 9:30-11:30, 13:00-15:00, 15:05-15:30(盘后-科创/创业) |
| 交易制度 | T+0 | T+1（当日买入次日才能卖出） |
| 涨跌限制 | 无限制 | 主板±10%、创业板/科创板±20%、北交所±30%、ST股±5% |
| 杠杆 | 最高10x | 无杠杆（融资融券需单独开通） |
| 市场结构 | 全球统一 | 板块轮动、概念炒作、政策敏感 |
| 特殊状态 | 无 | 停牌、复牌、退市整理、新股上市(前5日无涨跌限制) |

### 技术约束
- **数据源**：Akshare免费但有速率限制，Tushare需积分/Token
- **新闻数据**：财经网站爬虫需遵守robots.txt，避免被封
- **推送渠道**：企业微信需企业管理员配置Webhook
- **合规性**：不能自动交易，仅监控分析推送

## Goals / Non-Goals

**Goals:**
1. 实现A股多维度监控（个股、板块、市场、自选股池）
2. 利用LLM进行技术分析、新闻解读、风险预警
3. 自动生成日报/周报，推送到企业微信
4. 保持NiceGUI桌面应用架构，复用现有GUI组件
5. 本地计算技术指标（不依赖云端API）

**Non-Goals:**
1. ❌ 不实现自动交易执行（合规风险）
2. ❌ 不支持融资融券监控（超出普通投资者范围）
3. ❌ 不做高频实时监控（5分钟级别足够）
4. ❌ 不集成付费数据源（用户未选择）
5. ❌ 不支持期权/期货监控（复杂衍生品）

## Decisions

### D1: 数据源选择 - Akshare为主，Tushare/efinance备用

**决策**：使用Akshare作为主要数据源，Tushare作为备用，efinance作为分钟级数据补充。

**理由**：
- Akshare免费开源，覆盖基础行情、板块、指数数据
- Tushare数据更全面（财务数据、龙虎榜），但需积分Token
- efinance（东方财富官方库）分钟级数据更稳定
- 三者API风格相似，易于切换

**备选方案**：
- 东方财富API：需付费，数据更专业
- Wind/同花顺：机构级，成本高
- 聚宽/米筐：量化平台，需注册

**数据源健康检查机制**：
```python
# src/backend/astock/data_source.py
class DataSourceHealthChecker:
    def __init__(self):
        self.sources = ["akshare", "tushare", "efinance"]
        self.health_status = {s: True for s in self.sources}
        
    async def check_health(self) -> dict:
        """定期检查各数据源可用性"""
        for source in self.sources:
            try:
                # 发送测试请求
                result = self._test_request(source)
                self.health_status[source] = result is not None
            except Exception:
                self.health_status[source] = False
        return self.health_status
    
    def get_best_source(self) -> str:
        """返回当前最佳数据源"""
        for source in self.sources:
            if self.health_status[source]:
                return source
        raise NoDataSourceAvailableError()
```

**实现**：
```python
# src/backend/astock/data_source.py
class AStockDataSource:
    def __init__(self, provider="auto"):
        self.provider = provider
        self.health_checker = DataSourceHealthChecker()
        
    def get_realtime_quote(self, symbol: str) -> dict:
        if self.provider == "auto":
            provider = self.health_checker.get_best_source()
        else:
            provider = self.provider
            
        if provider == "akshare":
            return ak.stock_zh_a_spot_em().query(f"symbol == '{symbol}'")
        elif provider == "tushare":
            return ts.get_realtime_quotes(symbol)
        elif provider == "efinance":
            return ef.stock.get_quote_history(symbol)
```

### D2: 技术指标本地计算 - pandas-ta + 自定义A股指标

**决策**：使用pandas-ta库本地计算通用技术指标，自定义实现A股特有指标。

**理由**：
- TAAPI是云端API，不适合A股（数据格式不同）
- pandas-ta支持60+指标，计算速度快
- 本地计算无速率限制，无额外费用
- A股特有指标（筹码分布、主力资金）需自定义

**指标分类**：
| 类型 | pandas-ta支持 | 需自定义/外部数据 |
|------|--------------|-----------------|
| 趋势 | EMA, SMA, MA | - |
| 动量 | MACD, RSI, KDJ | - |
| 波动 | BOLL, ATR | - |
| 成交量 | OBV | 量比、换手率 |
| 资金 | - | 主力净流入、大单占比(需efinance) |
| 筹码 | - | 筹码分布(需计算) |
| 涨跌统计 | - | 连板天数、涨停打开次数 |

**实现**：
```python
# src/backend/astock/indicators.py
import pandas_ta as ta
import numpy as np

def calculate_indicators(df: pd.DataFrame) -> dict:
    # pandas-ta标准指标
    df['EMA20'] = ta.ema(df['close'], length=20)
    df['MACD'] = ta.macd(df['close'])
    df['RSI'] = ta.rsi(df['close'], length=14)
    df['KDJ'] = ta.kdj(df['high'], df['low'], df['close'])
    
    # A股特有指标
    df['量比'] = calculate_volume_ratio(df)
    df['换手率'] = calculate_turnover_rate(df)
    return df

def calculate_volume_ratio(df: pd.DataFrame, period: int = 20) -> pd.Series:
    """计算量比：当前成交量/均量"""
    avg_volume = df['volume'].rolling(period).mean()
    return df['volume'] / avg_volume

def get_limit_up_count(df: pd.DataFrame) -> int:
    """计算连板天数"""
    # 检测连续涨停
    limit_up_threshold = 0.095  # 9.5%视为涨停
    is_limit_up = df['pct_change'] >= limit_up_threshold
    # 计算连续涨停天数
    return count_consecutive_true(is_limit_up)
```

### D3: 新闻抓取 - RSS优先 + API备用

**决策**：优先使用RSS feed获取新闻，Akshare/efinance API作为备用，网站爬虫作为最后手段。

**理由**：
- RSS feed更稳定，不易被封（东方财富、证券时报、新浪财经均提供RSS）
- Akshare/efinance有内置新闻接口
- 直接爬虫风险高，仅作为备用方案

**新闻源优先级**：
1. **RSS Feed**（首选）：
   - 东方财富要闻: `http://news.10jqka.com.cn/guonei_list.shtml`
   - 证券时报: `https://www.stcn.com/rss/`
   - 新浪财经RSS
2. **Akshare/efinance API**（备用）
3. **直接爬虫**（最后手段，需控制频率）

**实现**：
```python
# src/backend/news/fetcher.py
import feedparser

class NewsFetcher:
    def __init__(self):
        self.rss_feeds = {
            "eastmoney": "http://news.10jqka.com.cn/guonei_list.shtml",
            "stcn": "https://www.stcn.com/rss/",
        }
        self.fallback_apis = ["akshare", "efinance"]
    
    def fetch_news_rss(self, source: str) -> list:
        """通过RSS获取新闻"""
        feed = feedparser.parse(self.rss_feeds.get(source, ""))
        return [{
            "title": entry.title,
            "link": entry.link,
            "published": entry.published,
            "summary": entry.summary
        } for entry in feed.entries[:20]]
    
    def fetch_news_fallback(self, symbol: str) -> list:
        """API备用方案"""
        try:
            # Akshare新闻接口
            return ak.stock_news_em(symbol=symbol)
        except Exception:
            # efinance备用
            return ef.stock.get_news(symbol)
```

**风险**：RSS源可能变更地址，需定期检查可用性

### D4: 企业微信推送 - Webhook机器人

**决策**：使用企业微信Webhook机器人推送消息。

**理由**：
- 配置简单，管理员创建群机器人获取Webhook URL
- 支持Markdown格式消息
- 免费，无额外费用

**实现**：
```python
# src/backend/push/wecom.py
def send_wecom_message(webhook_url: str, content: str):
    payload = {
        "msgtype": "markdown",
        "markdown": {"content": content}
    }
    requests.post(webhook_url, json=payload)
```

### D5: 监控引擎架构 - BaseMonitorEngine基类

**决策**：抽取共同的监控引擎抽象为 `BaseMonitorEngine`，分别实现 `TradingBotEngine`（加密货币）和 `AStockMonitorEngine`（A股）。

**理由**：
- 两者共享：状态管理、回调机制、LLM调用结构
- 两者差异：运行时间、数据处理、输出格式
- 便于后续扩展其他市场（港股、美股）

**架构设计**：
```python
# src/core/base_monitor.py
from abc import ABC, abstractmethod

class BaseMonitorEngine(ABC):
    """监控引擎基类"""
    
    def __init__(self, on_state_update, on_error):
        self.is_running = False
        self.on_state_update = on_state_update
        self.on_error = on_error
        self.state = MonitorState()
        
    @abstractmethod
    async def _main_loop(self):
        """子类实现主循环"""
        pass
    
    @abstractmethod
    def _should_run(self) -> bool:
        """判断是否应该运行（交易时间检测）"""
        pass
    
    async def start(self):
        """启动监控"""
        self.is_running = True
        self._task = asyncio.create_task(self._main_loop())
        
    async def stop(self):
        """停止监控"""
        self.is_running = False
        if self._task:
            self._task.cancel()

# src/backend/astock/monitor_engine.py
class AStockMonitorEngine(BaseMonitorEngine):
    """A股监控引擎"""
    
    def _should_run(self) -> bool:
        """A股交易时间检测"""
        now = datetime.now()
        # 检查是否交易日
        if not self.calendar.is_trading_day(now):
            return False
        # 检查是否交易时间
        return self._is_trading_hours(now)
    
    def _is_trading_hours(self, dt: datetime) -> bool:
        """判断是否交易时间"""
        time = dt.time()
        # 集合竞价: 9:15-9:25
        # 上午: 9:30-11:30
        # 下午: 13:00-15:00
        # 盘后: 15:05-15:30 (科创/创业)
        return (
            (time >= time(9, 15) and time <= time(11, 30)) or
            (time >= time(13, 0) and time <= time(15, 30))
        )
```

**架构对比**：
```
BaseMonitorEngine           (抽象基类)
├── TradingBotEngine        (加密货币: 24/7运行)
└── AStockMonitorEngine     (A股: 交易时间运行)
    ├── 交易日历检测
    ├── 集合竞价处理
    ├── 涨跌停处理
    └── 盘后固定价格交易(科创/创业)
```

### D6: LLM分析模块 - 修改提示词，保留结构

**决策**：保留TradingAgent的LLM调用结构，重写system prompt。

**理由**：
- OpenRouter接口成熟，支持多模型
- JSON Schema输出格式可靠
- 只需修改提示词内容（从"交易决策"变为"分析报告")

**提示词调整**：
```python
# 从交易决策提示词 → 分析报告提示词
system_prompt = """
你是一位专业的A股分析师，负责监控和分析指定股票池。

你将收到：
- 股票实时行情和技术指标
- 相关新闻和公告摘要
- 板块和市场整体走势

输出要求：
- reasoning: 详细分析过程
- analysis_result: {
    "stock": "代码",
    "trend": "上涨/下跌/震荡",
    "strength": "强/中/弱",
    "risk_level": "低/中/高",
    "key_factors": ["因素1", "因素2"],
    "suggestion": "持有/关注/规避"
  }
"""
```

### D7: 动态阈值设计 - 根据股票类型调整预警阈值

**决策**：根据股票类型（主板/创业板/科创板/北交所/ST）动态计算涨跌停预警阈值。

**理由**：
- 不同板块涨跌限制不同，固定阈值会导致误报或漏报
- ST股票涨跌5%，用9%预警无意义
- 创业板涨跌20%，用9%预警过于敏感

**阈值配置**：
| 股票类型 | 涨跌停限制 | 预警触发阈值 |
|---------|-----------|-------------|
| 主板 | ±10% | ±9% |
| 创业板 | ±20% | ±18% |
| 科创板 | ±20% | ±18% |
| 北交所 | ±30% | ±27% |
| ST/*ST | ±5% | ±4.5% |
| 新股(前5日) | 无限制 | ±15% 异动预警 |

**实现**：
```python
# src/backend/astock/market_rules.py
from enum import Enum

class StockType(Enum):
    MAIN_BOARD = "main"        # 主板
    GEM = "gem"               # 创业板
    STAR = "star"             # 科创板
    BSE = "bse"               # 北交所
    ST = "st"                 # ST股票
    NEW_STOCK = "new"         # 新股

def get_limit_threshold(stock_type: StockType) -> dict:
    """获取涨跌停阈值"""
    limits = {
        StockType.MAIN_BOARD: {"up": 0.10, "down": -0.10, "alert": 0.09},
        StockType.GEM: {"up": 0.20, "down": -0.20, "alert": 0.18},
        StockType.STAR: {"up": 0.20, "down": -0.20, "alert": 0.18},
        StockType.BSE: {"up": 0.30, "down": -0.30, "alert": 0.27},
        StockType.ST: {"up": 0.05, "down": -0.05, "alert": 0.045},
        StockType.NEW_STOCK: {"up": None, "down": None, "alert": 0.15},
    }
    return limits.get(stock_type, limits[StockType.MAIN_BOARD])

def detect_stock_type(code: str) -> StockType:
    """根据股票代码判断类型"""
    if code.startswith("688"): return StockType.STAR
    if code.startswith("300"): return StockType.GEM
    if code.startswith("8") or code.startswith("4"): return StockType.BSE
    if "ST" in get_stock_name(code): return StockType.ST
    return StockType.MAIN_BOARD
```

### D8: 交易日历设计 - 节假日和停牌处理

**决策**：集成交易日历API，支持节假日检测和停牌状态查询。

**实现**：
```python
# src/backend/astock/calendar.py
import akshare as ak
from datetime import date

class TradingCalendar:
    def __init__(self):
        self.holiday_cache = set()
        self._load_holidays()
    
    def _load_holidays(self):
        """从Akshare加载节假日数据"""
        try:
            df = ak.tool_trade_date_hist_sina()
            self.holiday_cache = set(df['trade_date'].tolist())
        except Exception:
            # 使用硬编码的最近节假日作为备用
            pass
    
    def is_trading_day(self, d: date = None) -> bool:
        """判断是否为交易日"""
        if d is None:
            d = date.today()
        # 周末不是交易日
        if d.weekday() >= 5:
            return False
        # 检查节假日
        return d in self.holiday_cache
    
    def get_next_trading_day(self, d: date = None) -> date:
        """获取下一个交易日"""
        if d is None:
            d = date.today()
        next_day = d
        while not self.is_trading_day(next_day):
            next_day += timedelta(days=1)
        return next_day
```

## Risks / Trade-offs

| 风险 | 影响 | 缓解措施 |
|------|------|----------|
| AkshareAPI变更 | 数据获取失败 | 封装DataSourceAdapter接口，支持热切换Tushare/efinance |
| 网站封IP | 新闻抓取失败 | RSS优先策略，User-Agent轮换，请求频率≤5次/分钟 |
| 企业微信Webhook失效 | 推送失败 | 心跳检测(每小时)，多Webhook备份，邮件备用通道 |
| LLM输出格式不稳定 | 解析失败 | JSON Schema强制输出，sanitize模型备用，重试3次 |
| 监控股票数量增加 | 性能下降 | 限制≤10只，asyncio并发获取，缓存30秒 |
| 收盘后无数据 | 监控空跑 | 交易日历检测，仅交易时间运行，收盘后生成报告 |
| 交易日历过期 | 节假日误判 | 每周自动更新，硬编码备用 |

## Migration Plan

### 部署步骤
1. 安装新依赖：`pip install akshare pandas-ta`
2. 创建`.env.astock`配置文件（股票池、企业微信Webhook）
3. 初始化A股数据库表
4. 启动应用：`python main_astock.py`

### 回滚策略
- 保留原加密货币功能（独立模块）
- A股模块可单独禁用（配置开关）

### 数据迁移
- 不迁移加密货币数据（新数据库表）
- 新建`astock.db`独立存储

## Open Questions

1. **监控间隔**：建议5分钟还是实时推送？
   - 建议：5分钟轮询，重大事件立即推送
   
2. **板块数据来源**：Akshare板块数据是否准确？
   - 待验证：东方财富板块定义作为参考
   
3. **财务数据深度**：是否需要F10财务分析？
   - 待讨论：基础财务指标（PE、PB、ROE）足够
   
4. **多模型协同**：是否需要不同模型分工？
   - 待讨论：初期单模型足够，后续可扩展