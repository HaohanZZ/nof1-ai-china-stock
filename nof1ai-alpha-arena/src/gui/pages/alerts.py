"""
Alerts History Page - Display A-Stock risk alert history with filtering
"""

import asyncio
from datetime import datetime, timedelta
from nicegui import ui
from src.gui.services.astock_service import AStockBotService
from src.gui.services.astock_state_manager import AStockStateManager


def create_alerts(astock_service: AStockBotService, state_manager: AStockStateManager):
    """Create alerts history page"""

    ui.label('预警历史').classes('text-3xl font-bold mb-4 text-white')

    # Filter Section
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('筛选条件').classes('text-xl font-bold text-white mb-4')

        with ui.row().classes('gap-4 items-center w-full'):
            # Stock code filter
            stock_filter = ui.input(
                label='股票代码',
                placeholder='全部或输入代码',
            ).classes('w-32')

            # Risk level filter
            risk_filter = ui.select(
                label='风险等级',
                options=['全部', '低风险', '中风险', '高风险', '严重'],
                value='全部'
            ).classes('w-32')

            # Alert type filter
            alert_type_filter = ui.select(
                label='预警类型',
                options=['全部', '异常波动', '跌停预警', '量价异常', '负面新闻', '指标反转', '板块弱势'],
                value='全部'
            ).classes('w-32')

            # Date range
            date_from = ui.date(label='开始日期', value=datetime.now().strftime('%Y-%m-%d')).classes('w-32')
            date_to = ui.date(label='结束日期', value=datetime.now().strftime('%Y-%m-%d')).classes('w-32')

            # Apply filter button
            filter_btn = ui.button('应用筛选', on_click=lambda: apply_filters()).classes('bg-blue-600')

            # Clear filters button
            clear_btn = ui.button('清除筛选', on_click=lambda: clear_filters()).classes('bg-gray-600')

    # Active Alerts Section (实时预警)
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('当前活跃预警').classes('text-xl font-bold text-white mb-4')

        active_alerts_container = ui.column().classes('w-full gap-2')

        # Refresh button for active alerts
        refresh_active_btn = ui.button('刷新实时预警', on_click=lambda: refresh_active_alerts()).classes('bg-blue-600 mb-4')

    # Alert History Section
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('预警历史记录').classes('text-xl font-bold text-white mb-4')

        history_container = ui.column().classes('w-full gap-2')

        with ui.row().classes('gap-4 items-center mb-4'):
            # Load more button
            load_more_btn = ui.button('加载更多', on_click=lambda: load_more_history()).classes('bg-gray-600')

            # Total count label
            total_count_label = ui.label('共 0 条记录').classes('text-gray-400')

    # Statistics Section
    with ui.card().classes('w-full p-4'):
        ui.label('预警统计').classes('text-xl font-bold text-white mb-4')

        stats_container = ui.row().classes('w-full gap-4')

    # State variables for pagination
    history_offset = 0
    history_limit = 20
    current_filters = {}

    # Helper functions

    def apply_filters():
        """Apply filters to alert history"""
        nonlocal current_filters

        current_filters = {
            'stock_code': stock_filter.value.strip() if stock_filter.value else None,
            'risk_level': risk_filter.value if risk_filter.value != '全部' else None,
            'alert_type': alert_type_filter.value if alert_type_filter.value != '全部' else None,
            'date_from': date_from.value,
            'date_to': date_to.value,
        }

        history_offset = 0
        load_alert_history()
        ui.notify('筛选条件已应用', type='info')

    def clear_filters():
        """Clear all filters"""
        nonlocal current_filters
        current_filters = {}

        stock_filter.value = ''
        risk_filter.value = '全部'
        alert_type_filter.value = '全部'
        date_from.value = datetime.now().strftime('%Y-%m-%d')
        date_to.value = datetime.now().strftime('%Y-%m-%d')

        history_offset = 0
        load_alert_history()
        ui.notify('筛选条件已清除', type='info')

    def refresh_active_alerts():
        """Refresh active alerts from current state"""
        active_alerts_container.clear()
        state = state_manager.get_state()

        alerts = state.alerts
        if not alerts:
            with active_alerts_container:
                ui.label('当前无活跃预警').classes('text-gray-400 text-center py-4')
            return

        # Filter only high/critical alerts for active display
        active_alerts = [a for a in alerts if a.get('risk_level') in ['高风险', '严重', 'high', 'critical']]

        if not active_alerts:
            with active_alerts_container:
                ui.label('当前无高风险预警').classes('text-gray-400 text-center py-4')
            return

        with active_alerts_container:
            for alert in active_alerts[-10:]:  # Show last 10
                create_alert_card(alert, is_active=True)

    def load_alert_history():
        """Load alert history from database"""
        history_container.clear()

        try:
            from src.database.db_manager import DatabaseManager
            db = DatabaseManager()

            # Build query filters
            filters = {}
            if current_filters.get('stock_code'):
                filters['stock_code'] = current_filters['stock_code']
            if current_filters.get('risk_level'):
                level_map = {'低风险': 'low', '中风险': 'medium', '高风险': 'high', '严重': 'critical'}
                filters['risk_level'] = level_map.get(current_filters['risk_level'], current_filters['risk_level'])
            if current_filters.get('alert_type'):
                type_map = {'异常波动': 'abnormal_price', '跌停预警': 'limit_down', '量价异常': 'volume_surge',
                           '负面新闻': 'negative_news', '指标反转': 'indicator_reversal', '板块弱势': 'sector_weakness'}
                filters['alert_type'] = type_map.get(current_filters['alert_type'], current_filters['alert_type'])

            # Query alerts
            alerts = db.get_astock_alerts(filters=filters, limit=history_limit, offset=history_offset)

            if not alerts:
                with history_container:
                    ui.label('无预警记录').classes('text-gray-400 text-center py-4')
                total_count_label.text = '共 0 条记录'
                return

            with history_container:
                for alert in alerts:
                    create_alert_card(alert, is_active=False)

            # Update total count
            total_count = db.count_astock_alerts(filters=filters)
            total_count_label.text = f'共 {total_count} 条记录'

        except Exception as e:
            with history_container:
                ui.label(f'加载失败: {str(e)}').classes('text-red-400')
            ui.notify(f'加载预警历史失败: {e}', type='negative')

    def load_more_history():
        """Load more history records"""
        nonlocal history_offset
        history_offset += history_limit
        load_alert_history()

    def create_alert_card(alert: dict, is_active: bool = False):
        """Create a card for single alert"""
        # Risk level colors
        risk_level = alert.get('risk_level', 'unknown')
        risk_colors = {
            'low': 'bg-green-900',
            'medium': 'bg-yellow-900',
            'high': 'bg-orange-900',
            'critical': 'bg-red-900',
            '低风险': 'bg-green-900',
            '中风险': 'bg-yellow-900',
            '高风险': 'bg-orange-900',
            '严重': 'bg-red-900',
        }
        bg_color = risk_colors.get(risk_level, 'bg-gray-800')

        with ui.card().classes(f'{bg_color} p-4 mb-2'):
            with ui.row().classes('w-full items-center gap-4'):
                # Stock code
                ui.label(alert.get('stock_code', 'N/A')).classes('text-blue-400 font-bold text-lg')

                # Alert type
                alert_type_display = {
                    'abnormal_price': '异常波动',
                    'limit_down': '跌停预警',
                    'volume_surge': '量价异常',
                    'negative_news': '负面新闻',
                    'indicator_reversal': '指标反转',
                    'sector_weakness': '板块弱势',
                }.get(alert.get('alert_type', 'unknown'), alert.get('alert_type', '未知'))
                ui.label(alert_type_display).classes('text-white')

                # Risk level badge
                risk_level_display = {
                    'low': '低风险',
                    'medium': '中风险',
                    'high': '高风险',
                    'critical': '严重',
                }.get(risk_level, risk_level)
                risk_text_color = {
                    'low': 'text-green-400',
                    'medium': 'text-yellow-400',
                    'high': 'text-orange-400',
                    'critical': 'text-red-400',
                }.get(risk_level, 'text-gray-400')

                with ui.badge().classes(risk_text_color):
                    ui.label(risk_level_display)

                # Timestamp
                timestamp = alert.get('timestamp', alert.get('created_at', 'N/A'))
                if isinstance(timestamp, str):
                    # Format timestamp
                    try:
                        dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                        timestamp_display = dt.strftime('%Y-%m-%d %H:%M:%S')
                    except:
                        timestamp_display = timestamp
                else:
                    timestamp_display = str(timestamp)
                ui.label(timestamp_display).classes('text-gray-400')

            # Alert message
            message = alert.get('message', alert.get('alert_message', ''))
            if message:
                ui.label(message).classes('text-gray-300 mt-2')

            # Risk score (if available)
            risk_score = alert.get('risk_score')
            if risk_score:
                with ui.row().classes('mt-2 items-center gap-2'):
                    ui.label('风险评分:').classes('text-gray-400')
                    ui.label(f'{risk_score:.1f}').classes('text-white font-bold')

            # Action buttons for active alerts
            if is_active:
                with ui.row().classes('mt-2 gap-2'):
                    ui.button('查看详情', on_click=lambda: view_alert_detail(alert)).classes('bg-blue-600 text-xs')
                    ui.button('标记处理', on_click=lambda: mark_alert_handled(alert)).classes('bg-green-600 text-xs')

    def view_alert_detail(alert: dict):
        """Show alert detail dialog"""
        with ui.dialog() as dialog, ui.card().classes('w-96 p-4'):
            ui.label('预警详情').classes('text-xl font-bold text-white mb-4')

            ui.label(f'股票代码: {alert.get("stock_code", "N/A")}').classes('text-gray-300')
            ui.label(f'预警类型: {alert.get("alert_type", "N/A")}').classes('text-gray-300')
            ui.label(f'风险等级: {alert.get("risk_level", "N/A")}').classes('text-gray-300')
            ui.label(f'风险评分: {alert.get("risk_score", "N/A")}').classes('text-gray-300')

            message = alert.get('message', alert.get('alert_message', ''))
            ui.label(f'预警信息: {message}').classes('text-gray-300 mt-2')

            # Show factors if available
            factors = alert.get('factors', [])
            if factors:
                ui.label('风险因素:').classes('text-gray-400 mt-2')
                for factor in factors:
                    ui.label(f'  - {factor}').classes('text-gray-400')

            ui.button('关闭', on_click=dialog.close).classes('bg-gray-600 mt-4')

        dialog.open()

    def mark_alert_handled(alert: dict):
        """Mark alert as handled"""
        try:
            from src.database.db_manager import DatabaseManager
            db = DatabaseManager()
            alert_id = alert.get('id')
            if alert_id:
                db.update_astock_alert_status(alert_id, 'handled')
                ui.notify('预警已标记为已处理', type='positive')
                refresh_active_alerts()
        except Exception as e:
            ui.notify(f'标记失败: {e}', type='negative')

    def update_statistics():
        """Update alert statistics display"""
        stats_container.clear()

        try:
            from src.database.db_manager import DatabaseManager
            db = DatabaseManager()

            # Get stats for today
            today = datetime.now().date()
            stats = db.get_alert_stats_by_date(today)

            with stats_container:
                # Total alerts today
                with ui.card().classes('bg-gray-800 p-4'):
                    ui.label('今日预警总数').classes('text-gray-400')
                    ui.label(str(stats.get('total', 0))).classes('text-3xl font-bold text-white')

                # High risk alerts
                with ui.card().classes('bg-red-900 p-4'):
                    ui.label('高风险预警').classes('text-gray-400')
                    ui.label(str(stats.get('high', 0))).classes('text-3xl font-bold text-red-400')

                # Medium risk alerts
                with ui.card().classes('bg-yellow-900 p-4'):
                    ui.label('中风险预警').classes('text-gray-400')
                    ui.label(str(stats.get('medium', 0))).classes('text-3xl font-bold text-yellow-400')

                # Low risk alerts
                with ui.card().classes('bg-green-900 p-4'):
                    ui.label('低风险预警').classes('text-gray-400')
                    ui.label(str(stats.get('low', 0))).classes('text-3xl font-bold text-green-400')

                # By alert type
                with ui.card().classes('bg-gray-800 p-4 flex-grow'):
                    ui.label('按类型分布').classes('text-gray-400 mb-2')
                    type_stats = stats.get('by_type', {})
                    for alert_type, count in type_stats.items():
                        type_display = {
                            'abnormal_price': '异常波动',
                            'limit_down': '跌停预警',
                            'volume_surge': '量价异常',
                            'negative_news': '负面新闻',
                            'indicator_reversal': '指标反转',
                            'sector_weakness': '板块弱势',
                        }.get(alert_type, alert_type)
                        ui.label(f'{type_display}: {count}').classes('text-gray-300')

        except Exception as e:
            with stats_container:
                ui.label(f'统计加载失败: {str(e)}').classes('text-red-400')

    # Initial load
    refresh_active_alerts()
    load_alert_history()
    update_statistics()

    # Auto-refresh
    ui.timer(10.0, refresh_active_alerts)
    ui.timer(60.0, update_statistics)