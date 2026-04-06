---
title: Hyperliquid API设计
date: 2026-04-06
tags:
  - API
  - Hyperliquid
parent: "[[../README|设计文档首页]]"
---

# Hyperliquid API设计

> [!abstract] 文档概述
> 本文档描述 Hyperliquid 交易所 API 的封装设计，包括认证、交易执行、状态查询和错误处理机制。

## API概述

- **交易所**: Hyperliquid (去中心化永续合约交易所)
- **SDK**: `hyperliquid-python-sdk`
- **网络**: Mainnet / Testnet
- **认证**: 私钥签名 / 助记词

---

## 类设计

```python
class HyperliquidAPI:
    """
    Hyperliquid SDK 门面类。
    提供异步方法、重试机制和日志记录。
    """
    
    def __init__(self):
        # 钱包凭证
        self.wallet: LocalAccount
        
        # SDK客户端
        self.info: Info      # 查询客户端
        self.exchange: Exchange  # 交易客户端
        
        # 配置
        self.base_url: str
        self._meta_cache: Optional[List] = None
```

---

## 认证机制

### 私钥认证

```python
# 从环境变量加载
private_key = CONFIG.get("hyperliquid_private_key")
if private_key:
    self.wallet = Account.from_key(private_key)
```

### 助记词认证

```python
mnemonic = CONFIG.get("mnemonic")
if mnemonic:
    Account.enable_unaudited_hdwallet_features()
    self.wallet = Account.from_mnemonic(mnemonic)
```

### 网络选择

```python
network = CONFIG.get("hyperliquid_network", "mainnet")
base_url = CONFIG.get("hyperliquid_base_url")

if not base_url:
    if network == "testnet":
        base_url = "https://api.hyperliquid-testnet.xyz"
    else:
        base_url = constants.MAINNET_API_URL

self.info = Info(base_url)
self.exchange = Exchange(self.wallet, base_url)
```

---

## 交易执行方法

### 市价开仓

```python
async def place_buy_order(self, asset, amount, slippage=0.01) -> Dict:
    """
    市价买入开仓。
    
    Args:
        asset: 资产代码 (BTC, ETH)
        amount: 仓位大小(资产单位)
        slippage: 滑点容忍度(默认1%)
    
    Returns:
        SDK响应字典
    """
    amount = self.round_size(asset, amount)
    return await self._retry(
        lambda: self.exchange.market_open(asset, True, amount, None, slippage)
    )

async def place_sell_order(self, asset, amount, slippage=0.01) -> Dict:
    """市价卖出开仓"""
    amount = self.round_size(asset, amount)
    return await self._retry(
        lambda: self.exchange.market_open(asset, False, amount, None, slippage)
    )
```

### 止盈止损单

```python
async def place_take_profit(self, asset, is_buy, amount, tp_price) -> Dict:
    """
    设置止盈单。
    
    Args:
        asset: 资产代码
        is_buy: 原始仓位方向(True=多头)
        amount: 平仓数量
        tp_price: 触发价格
    """
    amount = self.round_size(asset, amount)
    order_type = {
        "trigger": {
            "triggerPx": tp_price,
            "isMarket": True,
            "tpsl": "tp"
        }
    }
    # 止盈是平仓，方向相反
    return await self._retry(
        lambda: self.exchange.order(asset, not is_buy, amount, tp_price, order_type, True)
    )

async def place_stop_loss(self, asset, is_buy, amount, sl_price) -> Dict:
    """设置止损单"""
    order_type = {
        "trigger": {
            "triggerPx": sl_price,
            "isMarket": True,
            "tpsl": "sl"
        }
    }
    return await self._retry(
        lambda: self.exchange.order(asset, not is_buy, amount, sl_price, order_type, True)
    )
```

### 订单管理

```python
async def cancel_order(self, asset, oid) -> Dict:
    """取消单个订单"""
    return await self._retry(
        lambda: self.exchange.cancel(asset, oid)
    )

async def cancel_all_orders(self, asset) -> Dict:
    """取消资产的所有挂单"""
    open_orders = await self._retry(
        lambda: self.info.frontend_open_orders(self.wallet.address)
    )
    
    cancelled_count = 0
    for order in open_orders:
        if order.get("coin") == asset:
            await self.cancel_order(asset, order.get("oid"))
            cancelled_count += 1
    
    return {"status": "ok", "cancelled_count": cancelled_count}
```

---

## 状态查询方法

### 账户状态

```python
async def get_user_state(self) -> Dict:
    """
    获取用户账户状态。
    
    Returns:
        {
            'balance': float,      # 可提取余额
            'total_value': float,  # 账户总价值
            'positions': List[Dict]  # 持仓列表
        }
    """
    state = await self._retry(
        lambda: self.info.user_state(self.wallet.address)
    )
    
    positions = state.get("assetPositions", [])
    balance = float(state.get("withdrawable", 0.0))
    total_value = float(state.get("accountValue", 0.0))
    
    # 丰富持仓信息
    enriched_positions = []
    for pos_wrap in positions:
        pos = pos_wrap["position"]
        entry_px = float(pos.get("entryPx", 0) or 0)
        size = float(pos.get("szi", 0) or 0)
        current_px = await self.get_current_price(pos["coin"]) if entry_px and size else 0.0
        
        # 计算未实现盈亏
        side = "long" if size > 0 else "short"
        pnl = (current_px - entry_px) * abs(size) if side == "long" else (entry_px - current_px) * abs(size)
        
        pos["pnl"] = pnl
        enriched_positions.append(pos)
    
    return {
        "balance": balance,
        "total_value": total_value,
        "positions": enriched_positions
    }
```

### 市场数据

```python
async def get_current_price(self, asset) -> float:
    """获取当前价格"""
    mids = await self._retry(self.info.all_mids)
    return float(mids.get(asset, 0.0))

async def get_open_interest(self, asset) -> Optional[float]:
    """获取未平仓合约"""
    data = await self.get_meta_and_ctxs()
    if isinstance(data, list) and len(data) >= 2:
        meta, asset_ctxs = data[0], data[1]
        universe = meta.get("universe", [])
        asset_idx = next(
            (i for i, u in enumerate(universe) if u.get("name") == asset),
            None
        )
        if asset_idx is not None and asset_idx < len(asset_ctxs):
            oi = asset_ctxs[asset_idx].get("openInterest")
            return round(float(oi), 2) if oi else None
    return None

async def get_funding_rate(self, asset) -> Optional[float]:
    """获取资金费率"""
    data = await self.get_meta_and_ctxs()
    # 类似逻辑提取funding...
```

### 订单查询

```python
async def get_open_orders(self) -> List[Dict]:
    """获取所有挂单"""
    orders = await self._retry(
        lambda: self.info.frontend_open_orders(self.wallet.address)
    )
    
    # 标准化触发价格
    for o in orders:
        ot = o.get("orderType")
        if isinstance(ot, dict) and "trigger" in ot:
            trig = ot.get("trigger") or {}
            if "triggerPx" in trig:
                o["triggerPx"] = float(trig["triggerPx"])
    
    return orders

async def get_recent_fills(self, limit=50) -> List[Dict]:
    """获取最近成交记录"""
    if hasattr(self.info, 'user_fills'):
        fills = await self._retry(lambda: self.info.user_fills(self.wallet.address))
    elif hasattr(self.info, 'fills'):
        fills = await self._retry(lambda: self.info.fills(self.wallet.address))
    else:
        return []
    
    return fills[-limit:] if isinstance(fills, list) else []
```

---

## 重试机制

### 设计原则

> [!important] 重试策略
> - 指数退避：每次重试等待时间翻倍
> - 最大重试次数：3次
> - 自动重建客户端：连接失败时重新初始化SDK

```python
async def _retry(
    self,
    fn,
    *args,
    max_attempts: int = 3,
    backoff_base: float = 0.5,
    reset_on_fail: bool = True,
    to_thread: bool = True,
    **kwargs
):
    """
    带重试的异步执行。
    
    Args:
        fn: 要执行的函数
        max_attempts: 最大尝试次数
        backoff_base: 基础退避时间(秒)
        reset_on_fail: 失败时是否重建客户端
        to_thread: 是否在线程池执行
    """
    last_err = None
    
    for attempt in range(max_attempts):
        try:
            if to_thread:
                return await asyncio.to_thread(fn, *args, **kwargs)
            return await fn(*args, **kwargs)
            
        except (WebSocketConnectionClosedException, aiohttp.ClientError, ConnectionError, TimeoutError) as e:
            last_err = e
            logging.warning(f"HL call failed (attempt {attempt + 1}/{max_attempts}): {e}")
            
            if reset_on_fail:
                self._reset_clients()
            
            await asyncio.sleep(backoff_base * (2 ** attempt))
            continue
            
        except (RuntimeError, ValueError, KeyError, AttributeError) as e:
            # 非网络错误，只重试一次
            last_err = e
            if attempt == 0 and reset_on_fail:
                self._reset_clients()
                await asyncio.sleep(backoff_base)
                continue
            break
    
    raise last_err if last_err else RuntimeError("Unknown error")
```

### 客户端重建

```python
def _reset_clients(self):
    """重建SDK客户端实例"""
    try:
        self._build_clients()
        logging.warning("Hyperliquid clients re-instantiated after connection issue")
    except Exception as e:
        logging.error(f"Failed to reset Hyperliquid clients: {e}")
```

---

## 精度处理

```python
def round_size(self, asset, amount):
    """
    根据市场元数据四舍五入订单大小。
    
    Args:
        asset: 资产代码
        amount: 原始数量
    
    Returns:
        四舍五入后的数量
    """
    meta = self._meta_cache[0] if self._meta_cache else None
    if meta:
        universe = meta.get("universe", [])
        asset_info = next((u for u in universe if u.get("name") == asset), None)
        if asset_info:
            decimals = asset_info.get("szDecimals", 8)
            return round(amount, decimals)
    return round(amount, 8)
```

---

## 响应解析

```python
def extract_oids(self, order_result) -> List[str]:
    """
    从订单响应中提取订单ID。
    
    Args:
        order_result: SDK返回的订单结果
    
    Returns:
        订单ID列表
    """
    oids = []
    try:
        statuses = order_result["response"]["data"]["statuses"]
        for st in statuses:
            if "resting" in st and "oid" in st["resting"]:
                oids.append(st["resting"]["oid"])
            if "filled" in st and "oid" in st["filled"]:
                oids.append(st["filled"]["oid"])
    except (KeyError, TypeError):
        pass
    return oids
```

---

## 使用示例

### 初始化

```python
from src.backend.trading.hyperliquid_api import HyperliquidAPI

# 需要 HYPERLIQUID_PRIVATE_KEY 或 MNEMONIC 环境变量
api = HyperliquidAPI()
```

### 执行交易

```python
# 市价买入
result = await api.place_buy_order("BTC", 0.01)
oids = api.extract_oids(result)

# 设置止盈止损
await api.place_take_profit("BTC", True, 0.01, 70000.0)
await api.place_stop_loss("BTC", True, 0.01, 65000.0)
```

### 查询状态

```python
# 账户状态
state = await api.get_user_state()
print(f"Balance: ${state['balance']:,.2f}")
print(f"Positions: {len(state['positions'])}")

# 当前价格
price = await api.get_current_price("BTC")

# 资金费率
funding = await api.get_funding_rate("BTC")
```

### 手动平仓

```python
# 取消所有订单
await api.cancel_all_orders("BTC")

# 市价平仓(假设持有多头)
await api.place_sell_order("BTC", position_size)
```

---

## 相关文档

- [[../modules/backend-modules|后端模块详解]]
- [[taapi-api|TAAPI API设计]]
- [[llm-integration|LLM集成设计]]