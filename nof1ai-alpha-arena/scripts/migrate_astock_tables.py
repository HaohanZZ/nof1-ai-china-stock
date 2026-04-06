"""
Database Migration Script for A-Stock Extension Models.

This script creates the new tables for A-stock monitoring functionality:
- astock_stocks: Stock information cache
- astock_alerts: Alert history storage
- astock_reports: Report archival
- news_entries: News/announcement storage
- trading_calendar: Trading calendar cache
- stock_attributes: Stock metadata

Usage:
    python scripts/migrate_astock_tables.py [--drop-existing]

Author: Agent-DB
"""

import argparse
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from sqlalchemy import create_engine, inspect
from src.database.models import (
    Base,
    AStockStock,
    AStockAlert,
    AStockReport,
    NewsEntry,
    TradingCalendarModel,
    StockAttribute,
    create_tables,
    drop_tables,
)
from src.backend.config_loader import CONFIG


def get_database_url():
    """Get database URL from configuration."""
    # Default to SQLite database in data directory
    db_path = project_root / "data" / "trading_bot.db"
    db_url = CONFIG.get("database_url", f"sqlite:///{db_path}")

    # Ensure data directory exists
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    return db_url


def check_tables_exist(engine):
    """Check which A-stock tables already exist."""
    inspector = inspect(engine)
    existing_tables = inspector.get_table_names()

    astock_tables = [
        'astock_stocks',
        'astock_alerts',
        'astock_reports',
        'news_entries',
        'trading_calendar',
        'stock_attributes',
    ]

    return {table: table in existing_tables for table in astock_tables}


def migrate(drop_existing=False):
    """Run the migration to create A-stock tables."""
    db_url = get_database_url()
    print(f"[INFO] Database URL: {db_url}")

    engine = create_engine(db_url, echo=False)

    # Check existing tables
    existing = check_tables_exist(engine)
    print("\n[INFO] Checking existing tables...")
    for table, exists in existing.items():
        status = "EXISTS" if exists else "NOT EXISTS"
        print(f"  - {table}: {status}")

    if drop_existing:
        print("\n[WARNING] Drop existing tables requested!")
        for table in existing.keys():
            if existing[table]:
                print(f"  - Dropping {table}...")
        # Drop all A-stock specific tables
        for table_name in existing.keys():
            if engine.dialect.has_table(engine, table_name):
                Base.metadata.tables[table_name].drop(engine)
        print("[OK] Existing A-stock tables dropped")

    # Create new tables
    print("\n[INFO] Creating A-stock tables...")
    create_tables(engine)

    # Verify tables created
    print("\n[INFO] Verifying table creation...")
    final_existing = check_tables_exist(engine)
    all_created = all(final_existing.values())

    for table, exists in final_existing.items():
        status = "CREATED" if exists else "FAILED"
        print(f"  - {table}: {status}")

    if all_created:
        print("\n[SUCCESS] Migration completed successfully!")
        print("New tables created:")
        print("  - astock_stocks: Stock information cache")
        print("  - astock_alerts: Alert history storage")
        print("  - astock_reports: Report archival")
        print("  - news_entries: News/announcement storage")
        print("  - trading_calendar: Trading calendar cache")
        print("  - stock_attributes: Stock metadata")
    else:
        print("\n[ERROR] Migration failed! Some tables were not created.")
        return False

    return True


def show_table_info():
    """Show information about the new tables."""
    print("\n" + "="*60)
    print("A-Stock Database Models Information")
    print("="*60)

    tables_info = [
        {
            "name": "astock_stocks",
            "model": AStockStock,
            "description": "Stock information cache",
            "columns": [
                "code (PK): Stock code (e.g., 600519)",
                "name: Stock name",
                "stock_type: main/gem/star/bse/st",
                "sector: Sector classification",
                "is_st: ST status flag",
                "listing_date: Listing date",
                "updated_at: Last update timestamp",
            ]
        },
        {
            "name": "astock_alerts",
            "model": AStockAlert,
            "description": "Alert history storage",
            "columns": [
                "id (PK): Auto-increment ID",
                "stock_code: Related stock code",
                "alert_type: price_abnormal/limit_down/volume_surge/etc.",
                "risk_level: low/medium/high/critical",
                "details: JSON details",
                "created_at: Alert timestamp",
                "INDEX: (stock_code, created_at)",
            ]
        },
        {
            "name": "astock_reports",
            "model": AStockReport,
            "description": "Report archival",
            "columns": [
                "id (PK): Auto-increment ID",
                "report_type: daily/weekly/single_stock",
                "content: Full report content (Markdown)",
                "generated_at: Generation timestamp",
                "sent_at: WeChat Work send timestamp (nullable)",
            ]
        },
        {
            "name": "news_entries",
            "model": NewsEntry,
            "description": "News/announcement storage",
            "columns": [
                "id (PK): Auto-increment ID",
                "stock_code: Related stock code (nullable)",
                "title: News title",
                "source: News source",
                "url: News URL",
                "summary: News summary",
                "sentiment: positive/negative/neutral",
                "published_at: Publication timestamp",
                "INDEX: (stock_code, published_at)",
            ]
        },
        {
            "name": "trading_calendar",
            "model": TradingCalendarModel,
            "description": "Trading calendar cache",
            "columns": [
                "date (PK): Calendar date",
                "is_trading_day: Trading day flag",
                "is_holiday: Holiday flag",
                "holiday_name: Holiday name (nullable)",
            ]
        },
        {
            "name": "stock_attributes",
            "model": StockAttribute,
            "description": "Stock metadata",
            "columns": [
                "code (PK): Stock code",
                "sector: Sector classification",
                "industry: Industry classification",
                "market_cap: Market capitalization",
                "updated_at: Last update timestamp",
            ]
        },
    ]

    for table in tables_info:
        print(f"\n{table['name']}:")
        print(f"  Description: {table['description']}")
        print("  Columns:")
        for col in table['columns']:
            print(f"    - {col}")

    print("\n" + "="*60)


def main():
    """Main entry point for migration script."""
    parser = argparse.ArgumentParser(
        description="Migrate A-stock extension database tables"
    )
    parser.add_argument(
        '--drop-existing',
        action='store_true',
        help='Drop existing A-stock tables before creating new ones'
    )
    parser.add_argument(
        '--info',
        action='store_true',
        help='Show information about new tables without running migration'
    )

    args = parser.parse_args()

    if args.info:
        show_table_info()
        return

    print("="*60)
    print("A-Stock Database Migration Script")
    print("="*60)

    success = migrate(drop_existing=args.drop_existing)

    if success:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()