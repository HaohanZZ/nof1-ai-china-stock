---
title: TAAPI API设计
date: 2026-04-06
tags:
  - API
  - TAAPI
  - 技术指标
parent: "[[../README|设计文档首页]]"
---

# TAAPI API设计

> [!abstract] 文档概述
> 本文档描述 TAAPI 技术指标 API 的封装设计，包括批量请求、缓存策略和速率限制处理。

## API概述

- **服务**: TAAPI.io (技术分析指标API)
- **基础URL**: `https://api.taapi.io/`
- **批量URL**: `https://api.taapi.io/bulk`
- **免费版限制**: 1次请求/15秒

---

## 类设计

```python
class TAAPIClient:
    """
    TAAPI技术指标客户端。
    支持批量请求、缓存和速率限制处理。
    """
    
    def __init__(self, enable_cache: bool = True, cache_ttl: int = 60):
        self.api_key = CONFIG["taapi_api_key"]
        self.base_url = "https://api.taapi.io/"
        self.bulk_url = "https://api.taapi.io/bulk"
        self.enable_cache = enable_cache
        self.cache = get_cache(ttl=cache_ttl) if enable_cache else None
```

---

## 批量请求设计

> [!important] 速率限制
> TAAPI免费版限制 **1次请求/15秒**。
> 使用批量请求最大化每次调用的价值。

### 批量请求方法

```python
def fetch_bulk_indicators(self, symbol, interval, indicators_config) -> Dict:
    """
    批量获取多个指标。
    
    Args:
        symbol: 交易对 (BTC/USDT)
        interval: 时间框架 (5m, 4h)
        indicators_config: 指标配置列表
        
    Example:
        indicators_config = [
            {"id": "ema20", "indicator": "ema", "period": 20, "results": 5},
            {"id": "macd", "indicator": "macd", "results": 5},
            {"id": "rsi14", "indicator": "rsi", "period": 14, "results": 5}
        ]
    
    Returns:
        {"ema20": [...], "macd": {...}, "rsi14": [...]}
    """
    indicators = []
    for config in indicators_config:
        indicator_def = {
            "id": config.get("id", config["indicator"]),
            "indicator": config["indicator"]
        }
        if "period" in config:
            indicator_def["period"] = config["period"]
        if "results" in config:
            indicator_def["results"] = config["results"]
        if "backtrack" in config:
            indicator_def["backtrack"] = config["backtrack"]
        indicators.append(indicator_def)
    
    payload = {
        "secret": self.api_key,
        "construct": {
            "exchange": "binance",
            "symbol": symbol,
            "interval": interval,
            "indicators": indicators
        }
    }
    
    response = self._post_with_retry(self.bulk_url, payload)
    
    # 解析结果
    results = {}
    if isinstance(response, dict) and "data" in response:
        for item in response["data"]:
            indicator_id = item.get("id")
            if indicator_id:
                results[indicator_id] = item.get("result")
    
    return results
```

### 资产指标获取

```python
def fetch_asset_indicators(self, asset) -> Dict:
    """
    获取单个资产的所有指标。
    使用2次批量请求(5m + 4h)替代多次单独请求。
    
    Returns:
        {
            "5m": {"ema20": [...], "macd": [...], "rsi7": [...], "rsi14": [...]},
            "4h": {"ema20": value, "ema50": value, "atr3": value, ...}
        }
    """
    interval = CONFIG.get("interval", "1h")
    
    # 检查缓存
    if self.enable_cache and self.cache:
        cached_5m = self.cache.get(asset, "5m")
        cached_interval = self.cache.get(asset, interval)
        if cached_5m and cached_interval:
            return {"5m": cached_5m, interval: cached_interval}
    
    symbol = f"{asset}/USDT"
    
    # === 批量请求 5m 指标 ===
    # 免费版限制: 每次请求最多20个计算
    # 4指标 × 5结果 = 20计算 (达到上限)
    indicators_5m = [
        {"id": "ema20", "indicator": "ema", "period": 20, "results": 5},
        {"id": "macd", "indicator": "macd", "results": 5},
        {"id": "rsi7", "indicator": "rsi", "period": 7, "results": 5},
        {"id": "rsi14", "indicator": "rsi", "period": 14, "results": 5}
    ]
    bulk_5m = self.fetch_bulk_indicators(symbol, "5m", indicators_5m)
    
    # === 等待15秒 (速率限制) ===
    logging.info("Waiting 15s for TAAPI rate limit...")
    time.sleep(15)
    
    # === 批量请求 4h 指标 ===
    # 4单值 + MACD(5) + RSI(5) = 14计算
    indicators_4h = [
        {"id": "ema20", "indicator": "ema", "period": 20},
        {"id": "ema50", "indicator": "ema", "period": 50},
        {"id": "atr3", "indicator": "atr", "period": 3},
        {"id": "atr14", "indicator": "atr", "period": 14},
        {"id": "macd", "indicator": "macd", "results": 5},
        {"id": "rsi14", "indicator": "rsi", "period": 14, "results": 5}
    ]
    bulk_4h = self.fetch_bulk_indicators(symbol, "4h", indicators_4h)
    
    # 构建结果
    result = {
        "5m": {
            "ema20": self._extract_series(bulk_5m.get("ema20"), "value"),
            "macd": self._extract_series(bulk_5m.get("macd"), "valueMACD"),
            "rsi7": self._extract_series(bulk_5m.get("rsi7"), "value"),
            "rsi14": self._extract_series(bulk_5m.get("rsi14"), "value")
        },
        interval: {
            "ema20": self._extract_value(bulk_4h.get("ema20")),
            "ema50": self._extract_value(bulk_4h.get("ema50")),
            "atr3": self._extract_value(bulk_4h.get("atr3")),
            "atr14": self._extract_value(bulk_4h.get("atr14")),
            "macd": self._extract_series(bulk_4h.get("macd"), "valueMACD"),
            "rsi14": self._extract_series(bulk_4h.get("rsi14"), "value")
        }
    }
    
    # 缓存结果
    if self.enable_cache and self.cache:
        self.cache.set(asset, "5m", result["5m"])
        self.cache.set(asset, interval, result[interval])
    
    return result
```

---

## 缓存策略

### 缓存实现

```python
# src/backend/indicators/taapi_cache.py

from functools import lru_cache
from datetime import datetime, timedelta
from threading import Lock

class TAAPICache:
    """带TTL的LRU缓存"""
    
    def __init__(self, ttl: int = 60):
        self.ttl = ttl
        self._cache = {}
        self._lock = Lock()
    
    def get(self, asset: str, interval: str):
        key = f"{asset}:{interval}"
        with self._lock:
            if key in self._cache:
                data, timestamp = self._cache[key]
                if datetime.now() - timestamp < timedelta(seconds=self.ttl):
                    return data
                else:
                    del self._cache[key]
        return None
    
    def set(self, asset: str, interval: str, data):
        key = f"{asset}:{interval}"
        with self._lock:
            self._cache[key] = (data, datetime.now())

def get_cache(ttl: int = 60) -> TAAPICache:
    """获取缓存实例"""
    return TAAPICache(ttl=ttl)
```

### 缓存策略

| 参数 | 值 | 说明 |
|------|------|------|
| TTL | 60秒 | 缓存有效期 |
| 键格式 | `asset:interval` | 如 `BTC:5m` |
| 更新策略 | 惰性更新 | 过期时重新获取 |

---

## 重试机制

```python
def _get_with_retry(self, url, params, retries=3, backoff=0.5):
    """带重试的GET请求"""
    for attempt in range(retries):
        try:
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            return resp.json()
        except requests.HTTPError as e:
            # 429 或 5xx 错误重试
            if (e.response.status_code == 429 or e.response.status_code >= 500) and attempt < retries - 1:
                wait = backoff * (2 ** attempt)
                if e.response.status_code == 429:
                    logging.warning(f"TAAPI rate limit (429), retrying in {wait}s")
                time.sleep(wait)
            else:
                raise
        except requests.Timeout:
            if attempt < retries - 1:
                wait = backoff * (2 ** attempt)
                time.sleep(wait)
            else:
                raise
    raise RuntimeError("Max retries exceeded")

def _post_with_retry(self, url, payload, retries=3, backoff=0.5):
    """带重试的POST请求(批量请求)"""
    # 类似逻辑...
```

---

## 数据提取

```python
def _extract_series(self, data, value_key="value") -> List[float]:
    """
    从TAAPI响应中提取时间序列数据。
    
    Args:
        data: TAAPI响应数据
        value_key: 值字段名
    
    Returns:
        四舍五入后的数值列表
    """
    if not data:
        return []
    if isinstance(data, dict) and value_key in data:
        values = data[value_key]
        if isinstance(values, list):
            return [round(v, 4) if isinstance(v, (int, float)) else v for v in values]
    return []

def _extract_value(self, data, value_key="value") -> Optional[float]:
    """
    从TAAPI响应中提取单个值。
    """
    if not data:
        return None
    if isinstance(data, dict) and value_key in data:
        val = data[value_key]
        return round(val, 4) if isinstance(val, (int, float)) else val
    return None
```

---

## 支持的指标

### 趋势指标

| 指标 | 参数 | 说明 |
|------|------|------|
| EMA | period | 指数移动平均线 |
| SMA | period | 简单移动平均线 |
| WMA | period | 加权移动平均线 |
| VWAP | - | 成交量加权平均价 |
| Ichimoku | - | 一目均衡表 |
| SuperTrend | period, multiplier | 超级趋势 |

### 动量指标

| 指标 | 参数 | 说明 |
|------|------|------|
| RSI | period | 相对强弱指标 |
| MACD | - | 指数平滑异同移动平均线 |
| Stochastic | - | 随机指标 |
| CCI | period | 商品通道指标 |
| Williams %R | period | 威廉指标 |
| ROC | period | 变动率 |

### 波动率指标

| 指标 | 参数 | 说明 |
|------|------|------|
| ATR | period | 平均真实波幅 |
| Bollinger Bands | period | 布林带 |
| Keltner Channel | period | 肯特纳通道 |
| Donchian Channel | period | 唐奇安通道 |

### 成交量指标

| 指标 | 参数 | 说明 |
|------|------|------|
| OBV | - | 能量潮 |
| MFI | period | 资金流量指标 |
| CMF | period | 蔡金资金流量 |

---

## 使用示例

### 初始化

```python
from src.backend.indicators.taapi_client import TAAPIClient

client = TAAPIClient(enable_cache=True, cache_ttl=60)
```

### 获取资产指标

```python
# 获取BTC的所有指标
indicators = client.fetch_asset_indicators("BTC")

# 访问数据
print(f"EMA20 (5m): {indicators['5m']['ema20'][-1]}")
print(f"RSI14 (5m): {indicators['5m']['rsi14'][-1]}")
print(f"EMA50 (4h): {indicators['4h']['ema50']}")
print(f"ATR14 (4h): {indicators['4h']['atr14']}")
```

### 自定义指标请求

```python
# 批量获取自定义指标
custom_indicators = [
    {"id": "ema20", "indicator": "ema", "period": 20},
    {"id": "ema50", "indicator": "ema", "period": 50},
    {"id": "rsi", "indicator": "rsi", "period": 14}
]

result = client.fetch_bulk_indicators("ETH/USDT", "1h", custom_indicators)
```

### 单个指标获取

```python
# 获取单个指标值
rsi = client.fetch_value("rsi", "BTC/USDT", "5m", params={"period": 14})

# 获取历史序列
ema_series = client.fetch_series("ema", "BTC/USDT", "4h", results=10, params={"period": 20})
```

---

## 相关文档

- [[hyperliquid-api|Hyperliquid API设计]]
- [[llm-integration|LLM集成设计]]
- [[../modules/backend-modules|后端模块详解]]