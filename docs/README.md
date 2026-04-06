---
title: nof1.ai Alpha Arena 设计文档
date: 2026-04-06
tags:
  - 设计文档
  - AI交易系统
  - 架构设计
aliases:
  - Alpha Arena文档
  - NOF1AI设计文档
status: published
---

# nof1.ai Alpha Arena 设计文档

> [!info] 文档概述
> 本设计文档为 `nof1.ai Alpha Arena` 项目的完整架构设计说明，旨在帮助开发人员理解系统设计，便于二次开发和维护。

## 项目简介

**nof1.ai Alpha Arena** 是一个AI驱动的自主加密货币交易系统，通过LLM（如Grok、DeepSeek、Qwen等）进行市场分析，在Hyperliquid交易所执行加密货币永续合约交易。

### 核心特性

- 🧠 **AI智能交易** - 基于LLM的自主交易决策
- 🔄 **自动/手动模式** - 支持全自动执行或人工审批
- 📊 **技术指标分析** - 集成TAAPI获取EMA、MACD、RSI等指标
- 💼 **风险管理** - 止盈止损、杠杆控制、回撤防护
- 🖥️ **桌面GUI** - NiceGUI构建的本地桌面应用
- 🗄️ **数据持久化** - SQLAlchemy + SQLite存储交易历史

### 技术栈

| 类别 | 技术 |
|------|------|
| 语言 | Python 3.10+ |
| GUI框架 | NiceGUI + pywebview |
| 数据库 | SQLAlchemy + SQLite |
| 交易所API | Hyperliquid Python SDK |
| 技术指标 | TAAPI.io API |
| LLM接口 | OpenRouter API |

---

## 文档导航

### 📐 架构设计

| 文档 | 说明 |
|------|------|
| [[architecture/system-architecture]] | 系统整体架构、分层设计、模块依赖 |
| [[architecture/data-flow]] | 主循环12阶段流程、数据流图、状态同步 |

### 📦 模块详解

| 文档 | 说明 |
|------|------|
| [[modules/backend-modules]] | 后端核心模块（BotEngine、TradingAgent、API封装） |
| [[modules/gui-modules]] | GUI模块（应用入口、页面、服务层） |
| [[modules/database-modules]] | 数据库模块（模型定义、数据管理器） |

### 🗄️ 数据库设计

| 文档 | 说明 |
|------|------|
| [[database/database-design]] | ER图、表结构、索引设计、迁移策略 |

### 🔌 API集成

| 文档 | 说明 |
|------|------|
| [[api/hyperliquid-api]] | Hyperliquid交易所API封装设计 |
| [[api/taapi-api]] | TAAPI技术指标API设计 |
| [[api/llm-integration]] | OpenRouter LLM集成设计 |

### 📖 开发指南

| 文档 | 说明 |
|------|------|
| [[guides/development-guide]] | 二次开发详细指南 |
| [[guides/testing-deployment]] | 测试策略与部署流程 |

---

## 快速开始

### 环境要求

- Python 3.10+
- API密钥：Hyperliquid、TAAPI、OpenRouter

### 安装运行

```bash
cd nof1ai-alpha-arena
pip install -r requirements.txt
python main.py
```

### 配置文件

在项目根目录创建 `.env` 文件：

```env
# 必需配置
TAAPI_API_KEY=your_taapi_key
HYPERLIQUID_PRIVATE_KEY=your_private_key
OPENROUTER_API_KEY=your_openrouter_key

# 可选配置
LLM_MODEL=x-ai/grok-4
ASSETS=BTC ETH SOL
INTERVAL=5m
TRADING_MODE=auto
```

---

## 核心文件索引

### 入口文件

| 文件 | 职责 |
|------|------|
| `nof1ai-alpha-arena/main.py` | 应用程序入口，NiceGUI启动 |
| `nof1ai-alpha-arena/src/gui/app.py` | GUI应用创建与页面导航 |

### 后端核心

| 文件 | 职责 |
|------|------|
| `nof1ai-alpha-arena/src/backend/bot_engine.py` | 交易引擎主循环 |
| `nof1ai-alpha-arena/src/backend/agent/decision_maker.py` | LLM决策代理 |
| `nof1ai-alpha-arena/src/backend/trading/hyperliquid_api.py` | 交易所API |
| `nof1ai-alpha-arena/src/backend/indicators/taapi_client.py` | 技术指标API |
| `nof1ai-alpha-arena/src/backend/config_loader.py` | 配置加载 |

### 数据库

| 文件 | 职责 |
|------|------|
| `nof1ai-alpha-arena/src/database/models.py` | SQLAlchemy数据模型 |
| `nof1ai-alpha-arena/src/database/db_manager.py` | 数据库管理器 |

### GUI

| 文件 | 职责 |
|------|------|
| `nof1ai-alpha-arena/src/gui/services/bot_service.py` | 服务层，生命周期管理 |
| `nof1ai-alpha-arena/src/gui/services/state_manager.py` | UI状态管理 |

---

## 系统架构概览

```mermaid
graph TB
    subgraph GUI层
        A[main.py] --> B[app.py]
        B --> C[Pages]
        B --> D[Components]
    end

    subgraph 服务层
        E[BotService] --> F[StateManager]
    end

    subgraph 引擎层
        G[TradingBotEngine]
    end

    subgraph 代理层
        H[TradingAgent]
    end

    subgraph API层
        I[HyperliquidAPI]
        J[TAAPIClient]
    end

    subgraph 数据层
        K[DatabaseManager]
        L[(SQLite)]
    end

    C --> E
    E --> G
    G --> H
    G --> I
    G --> J
    G --> K
    K --> L
```

---

## 相关链接

- [项目GitHub](https://github.com/nof1-ai/alpha-arena)
- [nof1.ai官网](https://nof1.ai)
- [[../nof1ai-alpha-arena/README.zh-CN|中文README]]
- [[../nof1ai-alpha-arena/CLAUDE|开发指南(CLAUDE.md)]]