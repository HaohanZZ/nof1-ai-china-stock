"""
A-Stock Dashboard Page - Main dashboard for A-Stock monitoring with Chinese conventions
"""

import plotly.graph_objects as go
from nicegui import ui
from src.gui.services.astock_service import AStockBotService
from src.gui.services.astock_state_manager import AStockStateManager


def create_astock_dashboard(astock_service: AStockBotService, state_manager: AStockStateManager):
    """Create A-Stock dashboard page with real-time metrics and Chinese conventions"""

    ui.label('A股监控面板').classes('text-3xl font-bold mb-4 text-white')

    # ===== TRADING STATUS INDICATOR (任务12.11) =====
    with ui.card().classes('w-full p-4 mb-4'):
        trading_status_container = ui.row().classes('gap-4 items-center')

    # ===== METRICS CARDS =====
    with ui.grid(columns=4).classes('w-full gap-4 mb-6'):
        # Card 1: Trading Phase
        with ui.card().classes('bg-gradient-to-br from-blue-900 to-blue-800 p-4'):
            phase_value = ui.label('盘中').classes('text-2xl font-bold text-white')
            ui.label('交易阶段').classes('text-sm text-gray-300 mt-2')

        # Card 2: Monitoring Count
        with ui.card().classes('bg-gradient-to-br from-purple-900 to-purple-800 p-4'):
            count_value = ui.label('0').classes('text-2xl font-bold text-white')
            ui.label('监控股票数').classes('text-sm text-gray-300 mt-2')

        # Card 3: Alert Count
        with ui.card().classes('bg-gradient-to-br from-orange-900 to-orange-800 p-4'):
            alert_value = ui.label('0').classes('text-2xl font-bold text-white')
            ui.label('活跃预警数').classes('text-sm text-gray-300 mt-2')

        # Card 4: Cycle Count
        with ui.card().classes('bg-gradient-to-br from-green-900 to-green-800 p-4'):
            cycle_value = ui.label('0').classes('text-2xl font-bold text-white')
            ui.label('监控周期数').classes('text-sm text-gray-300 mt-2')

    # ===== STOCK LIST WITH A-STOCK SPECIFIC DISPLAY (任务12.2, 12.5, 12.11) =====
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('监控股票行情').classes('text-xl font-bold text-white mb-4')

        stock_list_container = ui.column().classes('w-full gap-2')

    # ===== MARKET SUMMARY =====
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('市场概况').classes('text-xl font-bold text-white mb-4')

        market_summary_container = ui.grid(columns=4).classes('w-full gap-4')

    # ===== ACTIVITY FEED =====
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('监控日志').classes('text-xl font-bold text-white mb-2')

        activity_log = ui.log(max_lines=15).classes('w-full h-48 bg-gray-900 text-gray-300 p-4 rounded')
        activity_log.push('A股监控系统初始化...')

    # ===== REPORT SECTION (任务12.6) =====
    with ui.card().classes('w-full p-4 mb-6'):
        ui.label('报告生成').classes('text-xl font-bold text-white mb-4')

        with ui.row().classes('gap-4 items-center'):
            report_type_select = ui.select(
                label='报告类型',
                options=['日报', '周报', '单股分析'],
                value='日报'
            ).classes('w-32')

            generate_report_btn = ui.button('生成报告', on_click=lambda: generate_report()).classes('bg-blue-600')
            preview_report_btn = ui.button('预览报告', on_click=lambda: preview_report()).classes('bg-gray-600')
            send_report_btn = ui.button('发送报告', on_click=lambda: send_report()).classes('bg-green-600')
            send_report_btn.props('disable')

        report_preview_container = ui.column().classes('w-full mt-4')

    # ===== CONTROL PANEL =====
    with ui.card().classes('w-full p-4'):
        ui.label('监控控制').classes('text-xl font-bold text-white mb-4')

        with ui.row().classes('gap-4 items-center'):
            refresh_btn = ui.button('刷新数据', on_click=lambda: refresh_data()).classes('bg-blue-600')
            refresh_loading = ui.label('').classes('text-sm text-blue-400')

            start_btn = ui.button('启动监控', on_click=lambda: start_monitor()).classes('bg-green-600')
            stop_btn = ui.button('停止监控', on_click=lambda: stop_monitor()).classes('bg-red-600')
            stop_btn.props('disable')

            status_indicator = ui.label('已停止').classes('text-lg font-bold ml-4')

        # Last update timestamp
        with ui.row().classes('gap-4 items-center mt-4'):
            last_update_label = ui.label('最后更新: 未启动').classes('text-sm text-gray-400')
            cycle_duration_label = ui.label('').classes('text-xs text-gray-500')

    # ===== HELPER FUNCTIONS =====

    async def start_monitor():
        """Start the A-Stock monitor"""
        try:
            status_indicator.text = '启动中...'
            activity_log.push('正在启动监控引擎...')

            await astock_service.start()

            status_indicator.text = '运行中'
            status_indicator.classes(remove='text-gray-400', add='text-green-500')
            start_btn.props('disable')
            stop_btn.props(remove='disable')

            activity_log.push('监控引擎已启动!')
            ui.notify('监控已启动', type='positive')

        except Exception as e:
            status_indicator.text = '错误'
            status_indicator.classes(add='text-red-500')
            activity_log.push(f'启动失败: {str(e)}')
            ui.notify(f'启动失败: {str(e)}', type='negative')

    async def stop_monitor():
        """Stop the A-Stock monitor"""
        try:
            status_indicator.text = '停止中...'
            activity_log.push('正在停止监控引擎...')

            await astock_service.stop()

            status_indicator.text = '已停止'
            status_indicator.classes(remove='text-green-500', add='text-gray-400')
            start_btn.props(remove='disable')
            stop_btn.props('disable')

            activity_log.push('监控引擎已停止')
            ui.notify('监控已停止', type='info')

        except Exception as e:
            activity_log.push(f'停止失败: {str(e)}')
            ui.notify(f'停止失败: {str(e)}', type='negative')

    async def refresh_data():
        """Trigger manual refresh"""
        try:
            refresh_btn.enabled = False
            refresh_loading.text = '正在刷新...'
            activity_log.push('触发手动刷新...')

            result = await astock_service.trigger_manual_refresh()

            if result.get('status') == 'pending':
                refresh_loading.text = '刷新已在队列中'
            else:
                refresh_loading.text = '刷新完成'

            await update_dashboard()
            activity_log.push('数据刷新完成')
            ui.notify('数据已刷新', type='positive')

        except Exception as e:
            activity_log.push(f'刷新失败: {str(e)}')
            ui.notify(f'刷新失败: {str(e)}', type='negative')
            refresh_loading.text = '刷新失败'
        finally:
            refresh_btn.enabled = True
            # Clear loading message after 2 seconds
            import asyncio
            await asyncio.sleep(2.0)
            refresh_loading.text = ''

    async def generate_report():
        """Generate a monitoring report"""
        report_preview_container.clear()

        report_type_map = {'日报': 'daily', '周报': 'weekly', '单股分析': 'stock'}
        report_type = report_type_map.get(report_type_select.value, 'daily')

        try:
            report = await astock_service.generate_report(report_type)

            if report:
                with report_preview_container:
                    ui.label(f'{report_type_select.value}已生成').classes('text-green-400 mb-2')
                    ui.label(f'生成时间: {report.get("generated_at", "N/A")}').classes('text-gray-400')

                send_report_btn.props(remove='disable')
                ui.notify('报告已生成', type='positive')
            else:
                with report_preview_container:
                    ui.label('报告生成失败').classes('text-red-400')
                ui.notify('报告生成失败', type='negative')

        except Exception as e:
            with report_preview_container:
                ui.label(f'生成错误: {str(e)}').classes('text-red-400')
            ui.notify(f'生成失败: {str(e)}', type='negative')

    def preview_report():
        """Preview the generated report"""
        report_preview_container.clear()

        state = state_manager.get_state()
        watchlist = state.watchlist or []

        with report_preview_container:
            with ui.card().classes('bg-gray-800 p-4 w-full'):
                ui.label(f'{report_type_select.value}预览').classes('text-lg font-bold text-white mb-4')

                # Summary section
                ui.label('概要').classes('text-gray-400 mb-2')

                with ui.column().classes('gap-2'):
                    ui.label(f'监控股票数: {len(watchlist)}').classes('text-gray-300')

                    # Market summary
                    quotes = state.quotes
                    up_count = 0
                    down_count = 0
                    limit_up_count = 0
                    limit_down_count = 0

                    for code, quote in quotes.items():
                        change_pct = quote.get('change_pct', 0)
                        if change_pct > 0:
                            up_count += 1
                        elif change_pct < 0:
                            down_count += 1
                        if quote.get('is_limit_up'):
                            limit_up_count += 1
                        if quote.get('is_limit_down'):
                            limit_down_count += 1

                    ui.label(f'上涨股票: {up_count} (涨停: {limit_up_count})').classes('text-green-400')
                    ui.label(f'下跌股票: {down_count} (跌停: {limit_down_count})').classes('text-red-400')

                # Alerts section
                ui.separator().classes('my-4')
                ui.label('活跃预警').classes('text-gray-400 mb-2')

                alerts = state.alerts[-10:]  # Last 10 alerts
                if alerts:
                    for alert in alerts:
                        with ui.row().classes('gap-2'):
                            ui.label(alert.get('stock_code', 'N/A')).classes('text-blue-400')
                            ui.label(alert.get('alert_type', 'N/A')).classes('text-gray-300')
                            risk_level = alert.get('risk_level', 'unknown')
                            ui.label(f'[{risk_level}]').classes('text-orange-400')
                else:
                    ui.label('无活跃预警').classes('text-gray-400')

    async def send_report():
        """Send report via WeChat Work webhook"""
        report_type_map = {'日报': 'daily', '周报': 'weekly', '单股分析': 'stock'}
        report_type = report_type_map.get(report_type_select.value, 'daily')

        try:
            report = await astock_service.generate_report(report_type)

            if report:
                result = await astock_service.send_report(report)

                if result:
                    ui.notify('报告已发送到企业微信', type='positive')
                    activity_log.push('报告已发送')
                else:
                    ui.notify('报告发送失败', type='negative')
                    activity_log.push('报告发送失败')
            else:
                ui.notify('请先生成报告', type='warning')

        except Exception as e:
            ui.notify(f'发送失败: {str(e)}', type='negative')

    def update_trading_status():
        """Update trading status indicator (任务12.11)"""
        trading_status_container.clear()

        state = state_manager.get_state()

        # Trading phase display
        phase_display = {
            'closed': '休市',
            'call_auction': '集合竞价',
            'morning': '上午盘',
            'afternoon': '下午盘',
            'after_hours': '盘后',
        }

        phase = state.trading_phase or 'closed'
        phase_name = phase_display.get(phase, phase)

        # Trading status colors
        if state.is_trading_hours:
            status_color = 'text-green-400'
            status_bg = 'bg-green-900'
        elif state.is_trading_day:
            status_color = 'text-yellow-400'
            status_bg = 'bg-yellow-900'
        else:
            status_color = 'text-gray-400'
            status_bg = 'bg-gray-800'

        with trading_status_container:
            with ui.badge().classes(f'{status_bg} px-4 py-2'):
                ui.label(phase_name).classes(f'{status_color} font-bold')

            if state.is_trading_day:
                ui.label('交易日').classes('text-green-400')
            else:
                ui.label('非交易日').classes('text-gray-400')

            # Market time indicator
            from datetime import datetime
            current_time = datetime.now().strftime('%H:%M:%S')
            ui.label(f'当前时间: {current_time}').classes('text-gray-400')

    def update_stock_list():
        """Update stock list with A-stock specific styling (任务12.2, 12.5, 12.11)"""
        stock_list_container.clear()

        state = state_manager.get_state()
        watchlist = state.watchlist or []
        quotes = state.quotes

        if not watchlist:
            with stock_list_container:
                ui.label('监控列表为空，请在自选股管理页面添加股票').classes('text-gray-400 text-center py-4')
            return

        with stock_list_container:
            # Header row
            with ui.row().classes('w-full gap-2 items-center bg-gray-700 p-2 rounded'):
                ui.label('代码').classes('w-20 text-white font-bold')
                ui.label('名称').classes('w-24 text-white font-bold')
                ui.label('类型').classes('w-16 text-white font-bold')  # 任务12.11: 股票类型
                ui.label('当前价').classes('w-16 text-white font-bold')
                ui.label('涨跌幅').classes('w-16 text-white font-bold')
                ui.label('涨跌停').classes('w-24 text-white font-bold')  # 任务12.2: 涨跌停状态
                ui.label('板块').classes('w-24 text-white font-bold')  # 任务12.2: 板块信息
                ui.label('量比').classes('w-16 text-white font-bold')
                ui.label('换手率').classes('w-16 text-white font-bold')

            # Stock rows with A-stock colors (任务12.5: 涨跌颜色)
            for code in watchlist:
                quote = quotes.get(code, {})
                with ui.row().classes('w-full gap-2 items-center bg-gray-800 p-2 rounded hover:bg-gray-700'):
                    ui.label(code).classes('w-20 text-blue-400 font-bold')

                    name = quote.get('name', '加载中...')
                    ui.label(name).classes('w-24 text-gray-300')

                    # 任务12.11: 股票类型指示器
                    from src.backend.astock.market_rules import detect_stock_type
                    stock_type = detect_stock_type(code, name)
                    stock_type_display = {
                        'main': '主板',
                        'gem': '创业板',
                        'star': '科创板',
                        'bse': '北交所',
                        'st': 'ST',
                    }.get(str(stock_type).lower() if hasattr(stock_type, '__str__') else stock_type, '未知')
                    type_color = {
                        '主板': 'text-gray-300',
                        '创业板': 'text-purple-400',
                        '科创板': 'text-cyan-400',
                        '北交所': 'text-orange-400',
                        'ST': 'text-red-400',
                    }.get(stock_type_display, 'text-gray-300')
                    ui.label(stock_type_display).classes(f'w-16 {type_color}')

                    # 任务12.5: A股涨跌颜色 (涨=绿, 跌=红)
                    price = quote.get('price', 0)
                    change_pct = quote.get('change_pct', 0)
                    # A股: 涨=绿色, 跌=红色 (与加密货币相反)
                    price_color = 'text-green-400' if change_pct >= 0 else 'text-red-400'
                    ui.label(f'{price:.2f}' if price else '-').classes(f'w-16 {price_color}')
                    ui.label(f'{change_pct:+.2f}%' if change_pct else '-').classes(f'w-16 {price_color}')

                    # 任务12.2: 涨跌停状态
                    is_limit_up = quote.get('is_limit_up', False)
                    is_limit_down = quote.get('is_limit_down', False)

                    if is_limit_up:
                        with ui.badge().classes('bg-green-600'):
                            ui.label('涨停').classes('text-white')
                    elif is_limit_down:
                        with ui.badge().classes('bg-red-600'):
                            ui.label('跌停').classes('text-white')
                    elif quote.get('limit_up_price') and quote.get('limit_down_price'):
                        # Show limit price range
                        limit_up = quote.get('limit_up_price', 0)
                        limit_down = quote.get('limit_down_price', 0)
                        ui.label(f'{limit_down:.2f}-{limit_up:.2f}').classes('w-24 text-gray-400')
                    else:
                        ui.label('-').classes('w-24 text-gray-400')

                    # 任务12.2: 板块信息
                    sector = quote.get('sector', quote.get('industry', '-'))
                    ui.label(sector[:8] if len(sector) > 8 else sector).classes('w-24 text-gray-300')

                    # 量比 and 换手率
                    volume_ratio = quote.get('volume_ratio', 0)
                    turnover_rate = quote.get('turnover_rate', 0)
                    ui.label(f'{volume_ratio:.2f}' if volume_ratio else '-').classes('w-16 text-gray-300')
                    ui.label(f'{turnover_rate:.2f}%' if turnover_rate else '-').classes('w-16 text-gray-300')

    def update_market_summary():
        """Update market summary section"""
        market_summary_container.clear()

        state = state_manager.get_state()

        # Try to get index data
        try:
            from src.backend.astock.data_source import get_data_source
            data_source = get_data_source()

            indices = ['000001', '399001', '000300']  # 上证指数, 深证成指, 沪深300
            index_names = {'000001': '上证指数', '399001': '深证成指', '000300': '沪深300'}

            with market_summary_container:
                for index_code in indices:
                    # Use cached data if available
                    index_quote = state.quotes.get(index_code, {})

                    if index_quote and 'error' not in index_quote:
                        change_pct = index_quote.get('change_pct', 0)
                        price_color = 'text-green-400' if change_pct >= 0 else 'text-red-400'
                        bg_color = 'bg-green-900' if change_pct >= 0 else 'bg-red-900'

                        with ui.card().classes(f'{bg_color} p-4'):
                            ui.label(index_names.get(index_code, index_code)).classes('text-white font-bold')
                            ui.label(f'{index_quote.get("price", 0):.2f}').classes('text-xl text-white')
                            ui.label(f'{change_pct:+.2f}%').classes(price_color)
                    else:
                        with ui.card().classes('bg-gray-800 p-4'):
                            ui.label(index_names.get(index_code, index_code)).classes('text-white font-bold')
                            ui.label('--').classes('text-xl text-gray-400')
                            ui.label('--').classes('text-gray-400')

                # Market sentiment card
                with ui.card().classes('bg-gray-800 p-4'):
                    quotes = state.quotes
                    up = sum(1 for q in quotes.values() if q.get('change_pct', 0) > 0)
                    down = sum(1 for q in quotes.values() if q.get('change_pct', 0) < 0)
                    total = len(quotes)

                    ui.label('涨跌分布').classes('text-white font-bold')
                    if total > 0:
                        ui.label(f'{up}/{total} 上涨').classes('text-green-400')
                        ui.label(f'{down}/{total} 下跌').classes('text-red-400')
                    else:
                        ui.label('暂无数据').classes('text-gray-400')

        except Exception as e:
            with market_summary_container:
                ui.label('市场数据加载失败').classes('text-red-400')

    async def update_dashboard():
        """Update all dashboard components"""
        state = state_manager.get_state()

        # Update metrics
        count_value.text = str(len(state.watchlist or []))

        # Active alerts count (high/critical only)
        active_alerts = [a for a in (state.alerts or []) if a.get('risk_level') in ['high', 'critical', '高风险', '严重']]
        alert_value.text = str(len(active_alerts))

        cycle_value.text = str(state.cycle_count or 0)

        # Update trading status
        update_trading_status()

        # Update stock list
        update_stock_list()

        # Update market summary
        update_market_summary()

        # Update last update label
        if state.last_update:
            last_update_label.text = f'最后更新: {state.last_update}'
        else:
            last_update_label.text = '最后更新: 未启动'

        if state.last_cycle_duration:
            cycle_duration_label.text = f'周期耗时: {state.last_cycle_duration:.1f}s'

        # Update button states
        if state.is_running:
            status_indicator.text = '运行中'
            status_indicator.classes(remove='text-gray-400', add='text-green-500')
            start_btn.props('disable')
            stop_btn.props(remove='disable')
        else:
            status_indicator.text = '已停止'
            status_indicator.classes(remove='text-green-500', add='text-gray-400')
            start_btn.props(remove='disable')
            stop_btn.props('disable')

        # Update activity log
        events = astock_service.get_recent_events(limit=5)
        for event in events[-5:]:
            activity_log.push(f"[{event['time']}] {event['message']}")

        # Show errors if any
        if state.error:
            activity_log.push(f'错误: {state.error}')
            status_indicator.text = '错误'
            status_indicator.classes(add='text-red-500')

    # Auto-refresh timer
    ui.timer(3.0, update_dashboard)

    # Initial update
    update_trading_status()
    update_stock_list()
    update_market_summary()