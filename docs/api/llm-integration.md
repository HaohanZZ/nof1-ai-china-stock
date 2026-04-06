---
title: LLM集成设计
date: 2026-04-06
tags:
  - LLM
  - OpenRouter
  - AI决策
parent: "[[../README|设计文档首页]]"
---

# LLM集成设计

> [!abstract] 文档概述
> 本文档描述 OpenRouter LLM API 的集成设计，包括提示词工程、结构化输出、工具调用和错误处理。

## API概述

- **服务**: OpenRouter (多模型统一接口)
- **基础URL**: `https://openrouter.ai/api/v1`
- **端点**: `/chat/completions`
- **支持模型**: Grok, DeepSeek, Qwen, GPT, Claude, Gemini等

---

## TradingAgent 设计

```python
class TradingAgent:
    """
    高级交易代理，将推理委托给LLM服务。
    """
    
    def __init__(self):
        self.model = CONFIG["llm_model"]  # 默认: x-ai/grok-4
        self.api_key = CONFIG["openrouter_api_key"]
        self.base_url = f"{CONFIG['openrouter_base_url']}/chat/completions"
        self.taapi = TAAPIClient()
        self.sanitize_model = CONFIG.get("sanitize_model") or "openai/gpt-5"
```

---

## 系统提示词设计

### 提示词结构

```python
system_prompt = (
    "You are a rigorous QUANTITATIVE TRADER and interdisciplinary "
    "MATHEMATICIAN-ENGINEER optimizing risk-adjusted returns for perpetual futures..."
    
    # === 核心策略部分 ===
    "Core policy (low-churn, position-aware)\n"
    "1) Respect prior plans: If an active trade has an exit_plan with explicit invalidation, "
    "DO NOT close or flip early unless that invalidation has occurred.\n"
    "2) Hysteresis: Require stronger evidence to CHANGE a decision than to keep it.\n"
    "3) Cooldown: After opening, adding, reducing, or flipping, impose a self-cooldown...\n"
    "4) Funding is a tilt, not a trigger: Do NOT open/close/flip solely due to funding...\n"
    "5) Overbought/oversold ≠ reversal by itself...\n"
    "6) Prefer adjustments over exits...\n\n"
    
    # === 杠杆策略 ===
    "Leverage policy (perpetual futures)\n"
    "- YOU CAN USE LEVERAGE, ATLEAST 3X LEVERAGE TO GET BETTER RETURN\n"
    "- In high volatility or during funding spikes, reduce or avoid leverage.\n\n"
    
    # === 工具使用 ===
    "Tool usage\n"
    "- Aggressively leverage fetch_taapi_indicator whenever an additional datapoint could sharpen your thesis...\n\n"
    
    # === 推理方法 ===
    "Reasoning recipe (first principles)\n"
    "- Structure (trend, EMAs slope/cross, HH/HL vs LH/LL)\n"
    "- Momentum (MACD regime, RSI slope)\n"
    "- Liquidity/volatility (ATR, volume)\n"
    "- Positioning tilt (funding, OI)\n\n"
    
    # === 输出格式 ===
    "Output contract\n"
    "- Output a STRICT JSON object with exactly two properties:\n"
    "  • reasoning: long-form string capturing detailed analysis\n"
    "  • trade_decisions: array ordered to match the provided assets list\n"
    "- Each item must contain: {asset, action, allocation_usd, tp_price, sl_price, exit_plan, rationale}\n"
)
```

### 策略要点

| 策略 | 说明 |
|------|------|
| 尊重既有计划 | 不提前平仓，除非触及止损条件 |
| 滞后性 | 改变方向需要更强证据 |
| 冷却期 | 操作后至少等待3根K线 |
| 杠杆管理 | 高波动时降低杠杆 |
| 调整优先 | 优先调整止损/止盈而非平仓 |

---

## 结构化输出

### JSON Schema 定义

```python
def _build_schema(assets):
    """构建输出JSON Schema"""
    return {
        "type": "object",
        "properties": {
            "reasoning": {"type": "string"},
            "trade_decisions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "asset": {"type": "string", "enum": assets},
                        "action": {"type": "string", "enum": ["buy", "sell", "hold"]},
                        "allocation_usd": {"type": "number", "minimum": 0},
                        "tp_price": {"type": ["number", "null"]},
                        "sl_price": {"type": ["number", "null"]},
                        "exit_plan": {"type": "string"},
                        "rationale": {"type": "string"}
                    },
                    "required": ["asset", "action", "allocation_usd", "tp_price", "sl_price", "exit_plan", "rationale"],
                    "additionalProperties": False
                },
                "minItems": 1
            }
        },
        "required": ["reasoning", "trade_decisions"],
        "additionalProperties": False
    }
```

### 请求配置

```python
data = {
    "model": self.model,
    "messages": messages,
    "response_format": {
        "type": "json_schema",
        "json_schema": {
            "name": "trade_decisions",
            "strict": True,
            "schema": _build_schema(assets)
        }
    }
}
```

---

## 工具调用

### 工具定义

```python
tools = [{
    "type": "function",
    "function": {
        "name": "fetch_taapi_indicator",
        "description": (
            "Fetch any TAAPI indicator. Available: ema, sma, rsi, macd, bbands, "
            "stochastic, stochrsi, adx, atr, cci, dmi, ichimoku, supertrend, "
            "vwap, obv, mfi, willr, roc, mom, sar, fibonacci, pivotpoints, "
            "keltner, donchian, awesome, gator, alligator, and 200+ more."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "indicator": {"type": "string"},
                "symbol": {"type": "string"},
                "interval": {"type": "string"},
                "period": {"type": "integer"},
                "backtrack": {"type": "integer"},
                "other_params": {"type": "object", "additionalProperties": {"type": ["string", "number", "boolean"]}}
            },
            "required": ["indicator", "symbol", "interval"]
        }
    }
}]
```

### 工具执行

```python
# 检测工具调用
tool_calls = message.get("tool_calls") or []
if tool_calls:
    for tc in tool_calls:
        if tc.get("type") == "function" and tc.get("function", {}).get("name") == "fetch_taapi_indicator":
            args = json.loads(tc["function"].get("arguments") or "{}")
            
            # 构建TAAPI请求
            params = {
                "secret": self.taapi.api_key,
                "exchange": "binance",
                "symbol": args["symbol"],
                "interval": args["interval"]
            }
            if args.get("period"):
                params["period"] = args["period"]
            if args.get("backtrack"):
                params["backtrack"] = args["backtrack"]
            if isinstance(args.get("other_params"), dict):
                params.update(args["other_params"])
            
            # 执行请求
            ind_resp = requests.get(f"{self.taapi.base_url}{args['indicator']}", params=params).json()
            
            # 添加工具响应到消息
            messages.append({
                "role": "tool",
                "tool_call_id": tc.get("id"),
                "name": "fetch_taapi_indicator",
                "content": json.dumps(ind_resp)
            })
    
    # 继续对话获取最终响应
    continue
```

---

## 推理模式

### 启用推理

```python
if CONFIG.get("reasoning_enabled"):
    data["reasoning"] = {
        "enabled": True,
        "effort": CONFIG.get("reasoning_effort") or "high",
        "exclude": False
    }
```

### 推理输出

推理内容在响应的 `reasoning` 字段中返回，包含详细的思维链。

---

## 错误处理

### 模型兼容性检查

```python
# 警告不支持工具的模型
if ":free" in self.model.lower() or "deepseek" in self.model.lower():
    logging.info(f"[INFO] Using model {self.model} - dynamic tool use may not be available")
```

### 错误恢复

```python
try:
    resp_json = _post(data)
except requests.HTTPError as e:
    err = e.response.json()
    error_message = err.get("error", {}).get("message", "")
    
    # 模型不支持工具调用
    if "no endpoints found" in error_message.lower() and "tool" in error_message.lower():
        logging.warning(f"Model {self.model} doesn't support tool use; retrying without tools")
        allow_tools = False
        continue
    
    # 模型不支持结构化输出
    if e.response.status_code in (400, 422) and "response_format" in error_message.lower():
        logging.warning("Provider rejected structured outputs; retrying without response_format")
        allow_structured = False
        continue
    
    raise
```

### 输出清理

```python
def _sanitize_output(raw_content: str, assets_list) -> Dict:
    """
    使用sanitizer模型清理非标准输出。
    """
    schema = {...}  # JSON Schema
    
    payload = {
        "model": self.sanitize_model,
        "messages": [
            {"role": "system", "content": "You are a strict JSON normalizer..."},
            {"role": "user", "content": raw_content}
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "trade_decisions",
                "strict": True,
                "schema": schema
            }
        },
        "temperature": 0
    }
    
    resp = _post(payload)
    return resp.get("choices", [{}])[0].get("message", {}).get("parsed", {})
```

---

## Provider配置

### 自定义Provider

```python
if CONFIG.get("provider_config") or CONFIG.get("provider_quantizations"):
    provider_payload = dict(CONFIG.get("provider_config") or {})
    quantizations = CONFIG.get("provider_quantizations")
    if quantizations:
        provider_payload["quantizations"] = quantizations
    data["provider"] = provider_payload
```

### 示例配置

```env
# 指定provider
PROVIDER_CONFIG={"provider": {"only": ["anthropic"]}}

# 指定量化
PROVIDER_QUANTIZATIONS=["fp8", "bf16"]
```

---

## 使用示例

### 初始化

```python
from src.backend.agent.decision_maker import TradingAgent

agent = TradingAgent()
```

### 获取决策

```python
# 构建上下文
context = json.dumps({
    "invocation": {"count": 1, "current_time": "2026-04-06T10:00:00Z"},
    "account": {"balance": 10000, "total_value": 10500, "positions": []},
    "market_data": [
        {"asset": "BTC", "current_price": 67500, "intraday": {...}, "long_term": {...}}
    ]
})

# 获取决策
decision = agent.decide_trade(["BTC", "ETH"], context)

print(decision["reasoning"])
for trade in decision["trade_decisions"]:
    print(f"{trade['action']} {trade['asset']}: ${trade['allocation_usd']}")
```

### 输出示例

```json
{
  "reasoning": "BTC突破EMA20阻力位，MACD金叉确认，RSI14为58未超买。4h趋势向上，EMA20>EMA50。建议轻仓做多，目标前高69000，止损EMA50附近66500...",
  "trade_decisions": [
    {
      "asset": "BTC",
      "action": "buy",
      "allocation_usd": 500.0,
      "tp_price": 69000.0,
      "sl_price": 66500.0,
      "exit_plan": "若4h收盘跌破EMA50(66500)则平仓；若触及TP则平仓50%，剩余50%追踪止损",
      "rationale": "技术面突破确认，风险回报比2.5:1，建议3x杠杆"
    },
    {
      "asset": "ETH",
      "action": "hold",
      "allocation_usd": 0.0,
      "tp_price": null,
      "sl_price": null,
      "exit_plan": "",
      "rationale": "等待BTC走势确认后再入场"
    }
  ]
}
```

---

## 支持的模型

| 模型 | 模型ID | 特点 |
|------|--------|------|
| Grok 4 | `x-ai/grok-4` | 默认模型，推理能力强 |
| DeepSeek | `deepseek/deepseek-chat` | 中文支持好 |
| Qwen Max | `qwen/qwen-max` | 多语言支持 |
| GPT-4o | `openai/gpt-4o` | 综合能力强 |
| Claude | `anthropic/claude-3.5-sonnet` | 安全性高 |
| Gemini | `google/gemini-pro` | Google生态 |

---

## 相关文档

- [[hyperliquid-api|Hyperliquid API设计]]
- [[taapi-api|TAAPI API设计]]
- [[../modules/backend-modules|后端模块详解]]