"""Reports module - Daily/Weekly report generation.

This module provides report generation for A-share market monitoring:
- Daily report (after 15:00)
- Weekly report (on Friday)
- Single stock deep analysis
- LLM-powered market commentary
- WeChat Work formatting
- Message truncation
- Report archiving

Tasks 77-88 implementation.
"""

from src.backend.reports.generator import (
    ReportGenerator,
    ReportType,
    Report,
    generate_daily_report,
    generate_weekly_report,
    generate_single_stock_report,
    create_market_commentary_prompt,
    generate_llm_summary,
    add_week_comparison,
    format_markdown_for_wecom,
    truncate_message,
    save_report_to_db,
    extract_actionable_items,
    schedule_report_send,
    get_report_generator,
)

__all__ = [
    "ReportGenerator",
    "ReportType",
    "Report",
    "generate_daily_report",
    "generate_weekly_report",
    "generate_single_stock_report",
    "create_market_commentary_prompt",
    "generate_llm_summary",
    "add_week_comparison",
    "format_markdown_for_wecom",
    "truncate_message",
    "save_report_to_db",
    "extract_actionable_items",
    "schedule_report_send",
    "get_report_generator",
]