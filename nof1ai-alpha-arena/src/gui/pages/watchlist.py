"""
Watchlist Management Page - Manage A-Stock watchlist with add/remove functionality
"""

import asyncio
from nicegui import ui
from src.gui.services.astock_service import AStockBotService
from src.gui.services.astock_state_manager import AStockStateManager


def create_watchlist(astock_service: AStockBotService, state_manager: AStockStateManager):
    """Create watchlist management page"""

    ui.label('自选股管理').classes('text-3xl font-bold mb-4 text-white')

    # Search and Add Section
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('添加股票').classes('text-xl font-bold text-white mb-4')

        with ui.row().classes('gap-4 items-center w-full'):
            # Stock code input
            stock_code_input = ui.input(
                label='股票代码',
                placeholder='例如: 600519, 000001',
            ).classes('w-64')

            # Stock name display (for validation)
            stock_name_label = ui.label('').classes('text-gray-400')

            # Search button
            search_btn = ui.button('查询', on_click=lambda: search_stock()).classes('bg-blue-600')

            # Add button
            add_btn = ui.button('添加', on_click=lambda: add_stock()).classes('bg-green-600')
            add_btn.props('disable')

        # Search result display
        search_result_container = ui.column().classes('w-full gap-2 mt-4')

    # Current Watchlist Section
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('当前监控列表').classes('text-xl font-bold text-white mb-4')

        watchlist_container = ui.column().classes('w-full gap-2')

    # Batch Operations Section
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('批量操作').classes('text-xl font-bold text-white mb-4')

        with ui.row().classes('gap-4 items-center'):
            # Batch add input
            batch_input = ui.textarea(
                label='批量添加股票代码',
                placeholder='输入多个股票代码，用空格或逗号分隔\n例如: 600519 000001 000002',
            ).classes('w-64')

            batch_add_btn = ui.button('批量添加', on_click=lambda: batch_add()).classes('bg-green-600')

            # Clear all button
            clear_all_btn = ui.button('清空列表', on_click=lambda: clear_watchlist()).classes('bg-red-600')

    # Quick Add Section (Common stocks)
    with ui.card().classes('w-full p-4'):
        ui.label('热门股票快速添加').classes('text-xl font-bold text-white mb-4')

        quick_stocks = [
            ('600519', '贵州茅台'),
            ('000001', '平安银行'),
            ('000858', '五粮液'),
            ('601318', '中国平安'),
            ('600036', '招商银行'),
            ('000333', '美的集团'),
            ('600276', '恒瑞医药'),
            ('002415', '海康威视'),
        ]

        with ui.grid(columns=4).classes('w-full gap-2'):
            for code, name in quick_stocks:
                with ui.row().classes('items-center gap-2'):
                    ui.label(f'{code}').classes('text-blue-400 font-bold')
                    ui.label(f'{name}').classes('text-gray-300')
                    quick_add_btn = ui.button('+', on_click=lambda c=code: quick_add_stock(c)).classes('bg-green-600 text-xs px-2')

    # Helper functions

    async def search_stock():
        """Search for stock information"""
        code = stock_code_input.value.strip()
        if not code:
            ui.notify('请输入股票代码', type='warning')
            return

        search_result_container.clear()

        try:
            from src.backend.astock.data_source import get_data_source
            data_source = get_data_source()

            # Fetch quote
            quote = await data_source.get_realtime_quote(code)

            if quote and 'error' not in quote:
                # Detect stock type
                from src.backend.astock.market_rules import detect_stock_type, StockType
                stock_type = detect_stock_type(code, quote.get('name'))
                stock_type_display = {
                    'main': '主板',
                    'gem': '创业板',
                    'star': '科创板',
                    'bse': '北交所',
                    'st': 'ST股',
                    'new': '新股',
                }.get(stock_type.value if hasattr(stock_type, 'value') else stock_type, '未知')

                with search_result_container:
                    with ui.card().classes('bg-gray-700 p-4'):
                        ui.label(f'{quote.get("name", "N/A")} ({code})').classes('text-xl font-bold text-white')
                        ui.label(f'股票类型: {stock_type_display}').classes('text-gray-300')

                        with ui.row().classes('gap-4 mt-2'):
                            price = quote.get('price', 0)
                            change_pct = quote.get('change_pct', 0)
                            limit_up = quote.get('limit_up_price', 0)
                            limit_down = quote.get('limit_down_price', 0)

                            # Price display (A股涨跌颜色)
                            price_color = 'text-green-400' if change_pct >= 0 else 'text-red-400'
                            ui.label(f'当前价: {price:.2f}').classes(price_color)
                            ui.label(f'涨跌幅: {change_pct:+.2f}%').classes(price_color)

                        with ui.row().classes('gap-4 mt-2'):
                            ui.label(f'涨停价: {limit_up:.2f}').classes('text-green-400')
                            ui.label(f'跌停价: {limit_down:.2f}').classes('text-red-400')

                        # Check if already in watchlist
                        state = state_manager.get_state()
                        if code in state.watchlist:
                            ui.label('已在监控列表中').classes('text-yellow-400 mt-2')
                        else:
                            add_btn.props(remove='disable')
                            ui.button('添加到监控', on_click=lambda: add_stock_with_info(code, quote.get('name'))).classes('bg-green-600 mt-2')

                stock_name_label.text = quote.get('name', 'N/A')
                add_btn.props(remove='disable')

            else:
                with search_result_container:
                    ui.label('未找到股票信息或股票代码无效').classes('text-red-400')
                stock_name_label.text = ''
                add_btn.props('disable')

        except Exception as e:
            search_result_container.clear()
            with search_result_container:
                ui.label(f'查询失败: {str(e)}').classes('text-red-400')
            stock_name_label.text = ''

    def add_stock():
        """Add stock to watchlist"""
        code = stock_code_input.value.strip()
        if code:
            add_stock_with_info(code, stock_name_label.text)

    def add_stock_with_info(code: str, name: str = ''):
        """Add stock with optional name"""
        state = state_manager.get_state()
        if code in state.watchlist:
            ui.notify(f'{code} 已在监控列表中', type='warning')
            return

        astock_service.add_to_watchlist(code)
        ui.notify(f'已添加 {code} ({name}) 到监控列表', type='positive')
        update_watchlist_display()
        stock_code_input.value = ''
        stock_name_label.text = ''
        search_result_container.clear()
        add_btn.props('disable')

    def batch_add():
        """Batch add stocks from textarea"""
        codes_text = batch_input.value.strip()
        if not codes_text:
            ui.notify('请输入股票代码', type='warning')
            return

        # Parse codes (split by space or comma)
        codes = [c.strip() for c in codes_text.replace(',', ' ').split() if c.strip()]

        # Filter valid codes (6-digit numbers)
        valid_codes = []
        for code in codes:
            if len(code) == 6 and code.isdigit():
                valid_codes.append(code)

        if not valid_codes:
            ui.notify('未找到有效的6位股票代码', type='warning')
            return

        state = state_manager.get_state()
        added_count = 0
        for code in valid_codes:
            if code not in state.watchlist:
                astock_service.add_to_watchlist(code)
                added_count += 1

        ui.notify(f'已添加 {added_count} 个股票', type='positive')
        batch_input.value = ''
        update_watchlist_display()

    def quick_add_stock(code: str):
        """Quick add from predefined stocks"""
        state = state_manager.get_state()
        if code in state.watchlist:
            ui.notify(f'{code} 已在监控列表中', type='warning')
            return

        astock_service.add_to_watchlist(code)
        ui.notify(f'已添加 {code}', type='positive')
        update_watchlist_display()

    def remove_stock(code: str):
        """Remove stock from watchlist"""
        astock_service.remove_from_watchlist(code)
        ui.notify(f'已移除 {code}', type='info')
        update_watchlist_display()

    def clear_watchlist():
        """Clear all stocks from watchlist"""
        astock_service.set_watchlist([])
        ui.notify('已清空监控列表', type='info')
        update_watchlist_display()

    def update_watchlist_display():
        """Update the watchlist display"""
        watchlist_container.clear()
        state = state_manager.get_state()

        if not state.watchlist:
            with watchlist_container:
                ui.label('监控列表为空').classes('text-gray-400 text-center py-4')
            return

        with watchlist_container:
            # Header row
            with ui.row().classes('w-full gap-2 items-center bg-gray-700 p-2 rounded'):
                ui.label('代码').classes('w-24 text-white font-bold')
                ui.label('名称').classes('w-32 text-white font-bold')
                ui.label('类型').classes('w-20 text-white font-bold')
                ui.label('当前价').classes('w-24 text-white font-bold')
                ui.label('涨跌幅').classes('w-24 text-white font-bold')
                ui.label('涨跌停').classes('w-32 text-white font-bold')
                ui.label('操作').classes('flex-grow text-white font-bold')

            # Stock rows
            for code in state.watchlist:
                quote = state.quotes.get(code, {})
                with ui.row().classes('w-full gap-2 items-center bg-gray-800 p-2 rounded hover:bg-gray-700'):
                    ui.label(code).classes('w-24 text-blue-400 font-bold')

                    name = quote.get('name', '加载中...')
                    ui.label(name).classes('w-32 text-gray-300')

                    # Stock type
                    from src.backend.astock.market_rules import detect_stock_type
                    stock_type = detect_stock_type(code, name)
                    stock_type_display = {
                        'main': '主板',
                        'gem': '创业板',
                        'star': '科创板',
                        'bse': '北交所',
                        'st': 'ST',
                    }.get(str(stock_type).lower() if hasattr(stock_type, '__str__') else stock_type, '未知')
                    type_color = 'text-yellow-400' if stock_type_display in ['ST', '创业板', '科创板'] else 'text-gray-300'
                    ui.label(stock_type_display).classes(f'w-20 {type_color}')

                    # Price (A股涨跌颜色: 涨=绿, 跌=红)
                    price = quote.get('price', 0)
                    change_pct = quote.get('change_pct', 0)
                    price_color = 'text-green-400' if change_pct >= 0 else 'text-red-400'
                    ui.label(f'{price:.2f}' if price else '-').classes(f'w-24 {price_color}')
                    ui.label(f'{change_pct:+.2f}%' if change_pct else '-').classes(f'w-24 {price_color}')

                    # Limit status
                    limit_up = quote.get('limit_up_price', 0)
                    limit_down = quote.get('limit_down_price', 0)
                    is_limit_up = quote.get('is_limit_up', False)
                    is_limit_down = quote.get('is_limit_down', False)

                    if is_limit_up:
                        ui.label('涨停').classes('w-32 text-green-400 font-bold')
                    elif is_limit_down:
                        ui.label('跌停').classes('w-32 text-red-400 font-bold')
                    elif limit_up and limit_down:
                        ui.label(f'{limit_down:.2f}-{limit_up:.2f}').classes('w-32 text-gray-400')
                    else:
                        ui.label('-').classes('w-32 text-gray-400')

                    # Remove button
                    ui.button('移除', on_click=lambda c=code: remove_stock(c)).classes('bg-red-600 text-xs px-2')

    # Initial display
    update_watchlist_display()

    # Auto-refresh watchlist display
    ui.timer(5.0, update_watchlist_display)