"""Centralized environment variable loading for the trading agent configuration."""

import json
import os
from dotenv import load_dotenv

load_dotenv()


def _get_env(name: str, default: str | None = None, required: bool = False) -> str | None:
    """Fetch an environment variable with optional default and required validation."""
    value = os.getenv(name, default)
    if required and (value is None or value == ""):
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _get_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(name: str, default: int | None = None) -> int | None:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"Invalid integer for {name}: {raw}") from exc


def _get_json(name: str, default: dict | None = None) -> dict | None:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise RuntimeError(f"Environment variable {name} must be a JSON object")
        return parsed
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON for {name}: {raw}") from exc


def _get_list(name: str, default: list[str] | None = None) -> list[str] | None:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    raw = raw.strip()
    # Support JSON-style lists
    if raw.startswith("[") and raw.endswith("]"):
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, list):
                raise RuntimeError(f"Environment variable {name} must be a list if using JSON syntax")
            return [str(item).strip().strip('"\'') for item in parsed if str(item).strip()]
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Invalid JSON list for {name}: {raw}") from exc
    # Fallback: comma separated string
    values = []
    for item in raw.split(","):
        cleaned = item.strip().strip('"\'')
        if cleaned:
            values.append(cleaned)
    return values or default


CONFIG = {
    # API keys - not required during module import (checked when bot starts)
    "taapi_api_key": _get_env("TAAPI_API_KEY"),
    "hyperliquid_private_key": _get_env("HYPERLIQUID_PRIVATE_KEY") or _get_env("LIGHTER_PRIVATE_KEY"),
    "mnemonic": _get_env("MNEMONIC"),
    # Hyperliquid network/base URL overrides
    "hyperliquid_base_url": _get_env("HYPERLIQUID_BASE_URL"),
    "hyperliquid_network": _get_env("HYPERLIQUID_NETWORK", "mainnet"),
    # LLM via OpenRouter
    "openrouter_api_key": _get_env("OPENROUTER_API_KEY"),
    "openrouter_base_url": _get_env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
    "openrouter_referer": _get_env("OPENROUTER_REFERER"),
    "openrouter_app_title": _get_env("OPENROUTER_APP_TITLE", "trading-agent"),
    "llm_model": _get_env("LLM_MODEL", "x-ai/grok-4"),
    # Reasoning tokens
    "reasoning_enabled": _get_bool("REASONING_ENABLED", False),
    "reasoning_effort": _get_env("REASONING_EFFORT", "high"),
    # Provider routing
    "provider_config": _get_json("PROVIDER_CONFIG"),
    "provider_quantizations": _get_list("PROVIDER_QUANTIZATIONS"),
    # Runtime controls via env
    "assets": _get_env("ASSETS"),  # e.g., "BTC ETH SOL" or "BTC,ETH,SOL"
    "interval": _get_env("INTERVAL"),  # e.g., "5m", "1h"
    "trading_mode": _get_env("TRADING_MODE", "auto"),  # manual or auto
    # API server
    "api_host": _get_env("API_HOST", "0.0.0.0"),
    "api_port": _get_env("APP_PORT") or _get_env("API_PORT") or "3000",

    # ===== A-Stock Configuration =====
    "astock_watchlist": _get_list("ASTOCK_WATCHLIST", []),
    "astock_data_source": _get_env("ASTOCK_DATA_SOURCE", "akshare"),
    "astock_monitor_interval": _get_int("ASTOCK_MONITOR_INTERVAL", 5),
    "tushare_token": _get_env("TUSHARE_TOKEN"),
    # WeChat Work push
    "wecom_alert_webhook": _get_env("WECOM_ALERT_WEBHOOK"),
    "wecom_report_webhook": _get_env("WECOM_REPORT_WEBHOOK"),
    "wecom_backup_webhook": _get_env("WECOM_BACKUP_WEBHOOK"),
    "notification_hours": _get_env("NOTIFICATION_HOURS", "9-22"),
    # Report configuration
    "daily_report_time": _get_env("DAILY_REPORT_TIME", "15:30"),
    "weekly_report_day": _get_env("WEEKLY_REPORT_DAY", "Friday"),
    # A-stock LLM model (defaults to main LLM model)
    "astock_llm_model": _get_env("ASTOCK_LLM_MODEL") or _get_env("LLM_MODEL", "x-ai/grok-4"),
    # Application mode
    "astock_mode": _get_env("ASTOCK_MODE", "monitor"),
}
