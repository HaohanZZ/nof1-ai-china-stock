"""
A-Stock GUI Application - Single Page App with internal navigation for A-Stock monitoring
"""

from nicegui import ui
from src.gui.components.header import create_header
from src.gui.services.astock_service import AStockBotService
from src.gui.services.astock_state_manager import AStockStateManager

# Import A-Stock pages
from src.gui.pages import astock_dashboard, watchlist, alerts, astock_settings

# Global services
astock_service = AStockBotService()
astock_state_manager = AStockStateManager()

# Connect services
astock_service.state_manager = astock_state_manager


def create_app():
    """Initialize and configure the NiceGUI application for A-Stock monitoring"""

    # Add Material Icons font
    ui.add_head_html('<link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">')

    # Add global styles with A-stock color conventions
    ui.add_head_html('''
        <style>
            * { font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }

            /* A-Stock color convention: 涨=绿色, 跌=红色 (opposite to crypto) */
            .astock-up { color: #10b981 !important; }  /* Green for price increase */
            .astock-down { color: #ef4444 !important; }  /* Red for price decrease */
            .astock-limit-up { background: #10b981 !important; }  /* Green for limit up */
            .astock-limit-down { background: #ef4444 !important; }  /* Red for limit down */

            /* Stock type badges */
            .stock-type-main { color: #9ca3af; }
            .stock-type-gem { color: #a855f7; }
            .stock-type-star { color: #06b6d4; }
            .stock-type-bse { color: #f97316; }
            .stock-type-st { color: #ef4444; }

            /* Trading status */
            .trading-active { background: linear-gradient(135deg, #059669 0%, #10b981 100%); }
            .trading-pending { background: linear-gradient(135deg, #d97706 0%, #f59e0b 100%); }
            .trading-closed { background: linear-gradient(135deg, #374151 0%, #4b5563 100%); }

            /* Risk level colors */
            .risk-low { background: #065f46 !important; }
            .risk-medium { background: #92400e !important; }
            .risk-high { background: #991b1b !important; }
            .risk-critical { background: #7f1d1d !important; }

            .q-btn {
                text-transform: none !important;
            }

            /* Custom scrollbar for dark theme */
            ::-webkit-scrollbar {
                width: 8px;
                height: 8px;
            }

            ::-webkit-scrollbar-track {
                background: #1f2937;
            }

            ::-webkit-scrollbar-thumb {
                background: #4b5563;
                border-radius: 4px;
            }

            ::-webkit-scrollbar-thumb:hover {
                background: #6b7280;
            }
        </style>
    ''')

    # Main layout
    with ui.column().classes('w-full h-screen'):
        # Create modified header for A-Stock
        create_astock_header(astock_state_manager)

        with ui.row().classes('w-full flex-grow'):
            # 任务12.10: 更新侧边栏导航
            with ui.column().classes('w-64 bg-gray-800 p-4 gap-2 h-full'):
                # Navigation buttons for A-Stock specific pages
                menu_items = [
                    ('Dashboard', '📊 A股监控', 'A股监控面板'),
                    ('Watchlist', '📋 自选股', '管理监控股票列表'),
                    ('Alerts', '⚠️ 预警历史', '查看预警记录'),
                    ('Settings', '⚙️ 设置', '配置和参数'),
                ]

                # Create navigation buttons
                for page_id, label, tooltip in menu_items:
                    btn = ui.button(label, on_click=lambda p=page_id: navigate(p))
                    btn.classes('w-full justify-start text-left')
                    btn.props('flat')
                    with btn:
                        ui.tooltip(tooltip)

                ui.separator().classes('my-4')

                # Trading status indicator in sidebar
                trading_status_sidebar = ui.column().classes('gap-2')
                with trading_status_sidebar:
                    trading_phase_badge = ui.badge('').classes('bg-gray-700')
                    trading_day_label = ui.label('').classes('text-xs text-gray-400')

                ui.separator().classes('my-4')

                # Quick stats in sidebar
                with ui.column().classes('gap-1'):
                    watchlist_count_label = ui.label('监控: 0 只').classes('text-xs text-gray-400')
                    active_alerts_label = ui.label('预警: 0 条').classes('text-xs text-gray-400')

                ui.separator().classes('my-4')

                # Version info
                with ui.column().classes('mt-auto gap-1'):
                    ui.label('A股监控 v1.0.0').classes('text-xs text-gray-500 text-center')
                    ui.label('Powered by NiceGUI').classes('text-xs text-gray-600 text-center')

            # Main content area (will be updated by navigation)
            global content_container
            content_container = ui.column().classes('flex-grow p-6 overflow-auto items-start')

    # Load default page
    with content_container:
        astock_dashboard.create_astock_dashboard(astock_service, astock_state_manager)

    # Auto-update sidebar status
    def update_sidebar_status():
        state = astock_state_manager.get_state()

        # Update trading phase badge
        phase_display = {
            'closed': '休市',
            'call_auction': '集合竞价',
            'morning': '上午盘',
            'afternoon': '下午盘',
            'after_hours': '盘后',
        }
        phase = state.trading_phase or 'closed'
        trading_phase_badge.text = phase_display.get(phase, phase)

        if state.is_trading_hours:
            trading_phase_badge.classes(remove='bg-gray-700', add='bg-green-700')
            trading_day_label.text = '交易中'
            trading_day_label.classes(remove='text-gray-400', add='text-green-400')
        elif state.is_trading_day:
            trading_phase_badge.classes(remove='bg-green-700', add='bg-yellow-700')
            trading_day_label.text = '交易日'
            trading_day_label.classes(remove='text-green-400', add='text-yellow-400')
        else:
            trading_phase_badge.classes(remove='bg-green-700 bg-yellow-700', add='bg-gray-700')
            trading_day_label.text = '非交易日'
            trading_day_label.classes(remove='text-green-400 text-yellow-400', add='text-gray-400')

        # Update quick stats
        watchlist_count_label.text = f'监控: {len(state.watchlist or [])} 只'

        # Active alerts (high/critical only)
        active_alerts = [a for a in (state.alerts or []) if a.get('risk_level') in ['high', 'critical', '高风险', '严重']]
        active_alerts_label.text = f'预警: {len(active_alerts)} 条'

    ui.timer(5.0, update_sidebar_status)


def navigate(page: str):
    """Navigate to different page by clearing and recreating content"""
    global content_container

    content_container.clear()

    with content_container:
        if page == 'Dashboard':
            astock_dashboard.create_astock_dashboard(astock_service, astock_state_manager)
        elif page == 'Watchlist':
            watchlist.create_watchlist(astock_service, astock_state_manager)
        elif page == 'Alerts':
            alerts.create_alerts(astock_service, astock_state_manager)
        elif page == 'Settings':
            astock_settings.create_astock_settings(astock_service, astock_state_manager)


def create_astock_header(state_manager: AStockStateManager):
    """Create header component for A-Stock application"""

    with ui.row().classes('w-full bg-gray-900 p-4 items-center'):
        # Logo and title
        with ui.row().classes('items-center gap-2'):
            ui.label('📈').classes('text-2xl')
            ui.label('A股智能监控').classes('text-xl font-bold text-white')

        # Separator
        ui.separator().classes('mx-4 h-8')

        # Trading status indicator
        trading_status_header = ui.row().classes('gap-2 items-center')

        def update_header_status():
            state = state_manager.get_state()
            trading_status_header.clear()

            with trading_status_header:
                if state.is_trading_hours:
                    ui.badge('交易中').classes('bg-green-600')
                elif state.is_trading_day:
                    ui.badge('盘中休市').classes('bg-yellow-600')
                else:
                    ui.badge('休市').classes('bg-gray-600')

                # Monitor running status
                if state.is_running:
                    ui.badge('监控运行').classes('bg-blue-600')
                else:
                    ui.badge('监控停止').classes('bg-gray-600')

                # Error indicator
                if state.error:
                    ui.badge('异常').classes('bg-red-600')

        ui.timer(3.0, update_header_status)
        update_header_status()

        # Spacer
        ui.space()

        # Quick action buttons
        with ui.row().classes('gap-2'):
            refresh_btn = ui.button('刷新', icon='refresh', on_click=lambda: quick_refresh()).props('flat')
            refresh_btn.classes('text-gray-300')

        # Time display
        from datetime import datetime
        time_label = ui.label('').classes('text-gray-400')

        def update_time():
            time_label.text = datetime.now().strftime('%H:%M:%S')

        ui.timer(1.0, update_time)
        update_time()

    async def quick_refresh():
        """Quick refresh from header"""
        try:
            await astock_service.trigger_manual_refresh()
            ui.notify('数据已刷新', type='positive')
        except Exception as e:
            ui.notify(f'刷新失败: {e}', type='negative')