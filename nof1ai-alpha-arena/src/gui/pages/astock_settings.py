"""
A-Stock Settings Page - Configuration management for A-Stock monitoring
"""

import asyncio
import json
from pathlib import Path
from nicegui import ui
from src.gui.services.astock_service import AStockBotService
from src.gui.services.astock_state_manager import AStockStateManager
from src.backend.config_loader import CONFIG


def create_astock_settings(astock_service: AStockBotService, state_manager: AStockStateManager):
    """Create A-Stock settings page with tabs for configuration"""

    ui.label('A股监控设置').classes('text-3xl font-bold mb-4 text-white')

    # Configuration file path
    config_file = Path('data/astock_config.json')

    # Load configuration from file or use defaults
    def load_config():
        """Load configuration from file"""
        if config_file.exists():
            try:
                with open(config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                ui.notify(f'加载配置失败: {e}', type='warning')

        # Return defaults
        return {
            'monitoring': {
                'watchlist': CONFIG.get('astock_watchlist', '600519 000001').split() if CONFIG.get('astock_watchlist') else ['600519', '000001'],
                'interval': CONFIG.get('astock_interval', 300),
                'auto_start': CONFIG.get('astock_auto_start', False),
                'notification_hours': CONFIG.get('astock_notification_hours', '9:00-22:00'),
            },
            'webhook': {
                'wecom_webhook': CONFIG.get('wecom_webhook', ''),
                'wecom_webhook_backup': CONFIG.get('wecom_webhook_backup', ''),
                'alert_webhook': CONFIG.get('alert_webhook', ''),
                'report_webhook': CONFIG.get('report_webhook', ''),
                'quiet_hours': CONFIG.get('wecom_quiet_hours', '22:00-9:00'),
            },
            'alert_thresholds': {
                'abnormal_price_pct': CONFIG.get('alert_abnormal_price_pct', 5.0),
                'volume_surge_ratio': CONFIG.get('alert_volume_surge_ratio', 3.0),
                'risk_score_threshold': CONFIG.get('alert_risk_score_threshold', 60),
            },
            'reports': {
                'daily_report_time': CONFIG.get('daily_report_time', '15:30'),
                'weekly_report_day': CONFIG.get('weekly_report_day', 'Friday'),
                'auto_send_daily': CONFIG.get('auto_send_daily', False),
                'auto_send_weekly': CONFIG.get('auto_send_weekly', False),
            }
        }

    def save_config(config_data):
        """Save configuration to file"""
        try:
            config_file.parent.mkdir(parents=True, exist_ok=True)
            with open(config_file, 'w') as f:
                json.dump(config_data, f, indent=2)
            return True
        except Exception as e:
            ui.notify(f'保存配置失败: {e}', type='negative')
            return False

    # Load initial configuration
    config_data = load_config()

    # ===== TABBED INTERFACE =====
    with ui.card().classes('w-full p-4'):
        with ui.tabs().classes('w-full') as tabs:
            tab_monitoring = ui.tab('监控设置', icon='monitor')
            tab_webhook = ui.tab('企业微信', icon='send')
            tab_alerts = ui.tab('预警阈值', icon='warning')
            tab_reports = ui.tab('报告设置', icon='description')

        with ui.tab_panels(tabs, value=tab_monitoring).classes('w-full'):
            # ===== TAB 1: MONITORING SETTINGS =====
            with ui.tab_panel(tab_monitoring):
                ui.label('监控配置').classes('text-2xl font-bold mb-4 text-white')

                with ui.column().classes('gap-4 w-full max-w-2xl'):
                    # 任务12.8: 监控间隔配置
                    ui.label('监控间隔').classes('text-lg font-semibold text-white')
                    with ui.row().classes('items-center w-full gap-4'):
                        interval_slider = ui.slider(
                            min=60,
                            max=600,
                            value=config_data['monitoring']['interval'],
                            step=30
                        ).classes('flex-grow')
                        interval_label = ui.label(f'{config_data["monitoring"]["interval"]}秒').classes('text-white font-bold min-w-[80px]')
                        interval_slider.on('update:model-value', lambda e: interval_label.set_text(f'{e.args}秒'))
                    ui.label('监控刷新间隔 (60秒-10分钟)').classes('text-xs text-gray-400')

                    ui.separator()

                    # Auto start option
                    with ui.row().classes('items-center gap-4'):
                        auto_start_checkbox = ui.checkbox(
                            '开机自动启动监控',
                            value=config_data['monitoring']['auto_start']
                        )
                        ui.label('启动应用后自动开始监控').classes('text-sm text-gray-400')

                    ui.separator()

                    # Notification hours
                    ui.label('通知时段').classes('text-lg font-semibold text-white')
                    notification_hours_input = ui.input(
                        label='通知时段',
                        placeholder='例如: 9:00-22:00',
                        value=config_data['monitoring']['notification_hours']
                    ).classes('w-full')
                    ui.label('仅在指定时段发送推送通知').classes('text-xs text-gray-400')

                    ui.separator()

                    # Watchlist preview
                    ui.label('当前监控列表').classes('text-lg font-semibold text-white')
                    watchlist_preview = ui.column().classes('w-full gap-1')

                    def update_watchlist_preview():
                        watchlist_preview.clear()
                        state = state_manager.get_state()
                        watchlist = state.watchlist or config_data['monitoring']['watchlist']

                        with watchlist_preview:
                            if not watchlist:
                                ui.label('监控列表为空').classes('text-gray-400')
                            else:
                                for code in watchlist[:10]:  # Show first 10
                                    ui.label(code).classes('text-gray-300')
                                if len(watchlist) > 10:
                                    ui.label(f'... 共 {len(watchlist)} 个股票').classes('text-gray-400')

                    update_watchlist_preview()

                    ui.separator()

                    # Save button
                    async def save_monitoring_config():
                        try:
                            config_data['monitoring']['interval'] = int(interval_slider.value)
                            config_data['monitoring']['auto_start'] = auto_start_checkbox.value
                            config_data['monitoring']['notification_hours'] = notification_hours_input.value

                            if save_config(config_data):
                                # Update service config
                                astock_service.update_config({
                                    'interval': config_data['monitoring']['interval']
                                })
                                ui.notify('监控设置已保存', type='positive')
                            else:
                                ui.notify('保存失败', type='negative')
                        except Exception as e:
                            ui.notify(f'保存错误: {str(e)}', type='negative')

                    ui.button('保存监控设置', on_click=save_monitoring_config, icon='save').props('color=primary')

            # ===== TAB 2: WECHAT WORK WEBHOOK (任务12.7, 12.9) =====
            with ui.tab_panel(tab_webhook):
                ui.label('企业微信 Webhook 配置').classes('text-2xl font-bold mb-4 text-white')

                with ui.column().classes('gap-4 w-full max-w-2xl'):
                    # Connection status
                    ui.label('连接状态').classes('text-lg font-semibold text-white')
                    with ui.row().classes('gap-4 items-center'):
                        webhook_status = ui.label('未配置').classes('text-sm text-gray-400')
                        backup_status = ui.label('备用Webhook: 未配置').classes('text-sm text-gray-400')

                    ui.separator()

                    # 任务12.7: Webhook配置
                    ui.label('主 Webhook URL').classes('text-lg font-semibold text-white')
                    wecom_webhook_input = ui.input(
                        label='企业微信 Webhook',
                        placeholder='https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...',
                        value=config_data['webhook']['wecom_webhook'],
                        password=True,
                        password_toggle_button=True
                    ).classes('w-full')
                    ui.label('用于发送预警和报告的企业微信机器人Webhook').classes('text-xs text-gray-400')

                    ui.separator()

                    # Backup webhook
                    ui.label('备用 Webhook URL').classes('text-lg font-semibold text-white')
                    wecom_backup_input = ui.input(
                        label='备用 Webhook',
                        placeholder='https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...',
                        value=config_data['webhook']['wecom_webhook_backup'],
                        password=True,
                        password_toggle_button=True
                    ).classes('w-full')
                    ui.label('主Webhook失败时的备用推送通道').classes('text-xs text-gray-400')

                    ui.separator()

                    # Separate channels
                    ui.label('推送通道分离').classes('text-lg font-semibold text-white')
                    with ui.row().classes('gap-4 items-center'):
                        separate_channels_checkbox = ui.checkbox(
                            '使用不同通道发送预警和报告',
                            value=False
                        )

                    # Alert webhook (shown when checkbox enabled)
                    alert_webhook_input = ui.input(
                        label='预警专用 Webhook',
                        placeholder='预警消息发送到此通道',
                        value=config_data['webhook']['alert_webhook'],
                        password=True,
                        password_toggle_button=True
                    ).classes('w-full')
                    alert_webhook_input.visible = False

                    # Report webhook (shown when checkbox enabled)
                    report_webhook_input = ui.input(
                        label='报告专用 Webhook',
                        placeholder='日报/周报发送到此通道',
                        value=config_data['webhook']['report_webhook'],
                        password=True,
                        password_toggle_button=True
                    ).classes('w-full')
                    report_webhook_input.visible = False

                    def toggle_separate_channels(e):
                        alert_webhook_input.visible = e.value
                        report_webhook_input.visible = e.value

                    separate_channels_checkbox.on('update:model-value', toggle_separate_channels)

                    ui.separator()

                    # Quiet hours
                    ui.label('静默时段').classes('text-lg font-semibold text-white')
                    quiet_hours_input = ui.input(
                        label='静默时段',
                        placeholder='例如: 22:00-9:00',
                        value=config_data['webhook']['quiet_hours']
                    ).classes('w-full')
                    ui.label('静默时段内不发送通知 (仅记录)').classes('text-xs text-gray-400')

                    ui.separator()

                    # 任务12.9: Webhook测试按钮
                    async def test_wecom_webhook():
                        """Test WeChat Work webhook connection"""
                        webhook_url = wecom_webhook_input.value.strip()
                        if not webhook_url:
                            ui.notify('请输入Webhook URL', type='warning')
                            return

                        try:
                            ui.notify('正在测试连接...', type='info')
                            webhook_status.text = '测试中...'
                            webhook_status.classes(remove='text-gray-400', add='text-yellow-400')

                            result = await astock_service.test_wecom_webhook(webhook_url)

                            if result:
                                webhook_status.text = '连接成功'
                                webhook_status.classes(remove='text-yellow-400', add='text-green-400')
                                ui.notify('Webhook测试成功', type='positive')
                            else:
                                webhook_status.text = '连接失败'
                                webhook_status.classes(remove='text-yellow-400', add='text-red-400')
                                ui.notify('Webhook测试失败', type='negative')

                        except Exception as e:
                            webhook_status.text = '测试错误'
                            webhook_status.classes(add='text-red-400')
                            ui.notify(f'测试失败: {str(e)}', type='negative')

                    async def test_backup_webhook():
                        """Test backup webhook"""
                        webhook_url = wecom_backup_input.value.strip()
                        if not webhook_url:
                            ui.notify('请输入备用Webhook URL', type='warning')
                            return

                        try:
                            ui.notify('正在测试备用连接...', type='info')
                            backup_status.text = '备用Webhook: 测试中...'

                            result = await astock_service.test_wecom_webhook(webhook_url)

                            if result:
                                backup_status.text = '备用Webhook: 连接成功'
                                backup_status.classes(remove='text-gray-400', add='text-green-400')
                                ui.notify('备用Webhook测试成功', type='positive')
                            else:
                                backup_status.text = '备用Webhook: 连接失败'
                                backup_status.classes(add='text-red-400')
                                ui.notify('备用Webhook测试失败', type='negative')

                        except Exception as e:
                            backup_status.text = '备用Webhook: 测试错误'
                            backup_status.classes(add='text-red-400')
                            ui.notify(f'测试失败: {str(e)}', type='negative')

                    # Save webhook config
                    async def save_webhook_config():
                        try:
                            config_data['webhook']['wecom_webhook'] = wecom_webhook_input.value
                            config_data['webhook']['wecom_webhook_backup'] = wecom_backup_input.value
                            config_data['webhook']['alert_webhook'] = alert_webhook_input.value
                            config_data['webhook']['report_webhook'] = report_webhook_input.value
                            config_data['webhook']['quiet_hours'] = quiet_hours_input.value

                            if save_config(config_data):
                                astock_service.update_config({
                                    'wecom_webhook': wecom_webhook_input.value,
                                    'wecom_webhook_backup': wecom_backup_input.value,
                                })
                                ui.notify('Webhook配置已保存', type='positive')
                            else:
                                ui.notify('保存失败', type='negative')
                        except Exception as e:
                            ui.notify(f'保存错误: {str(e)}', type='negative')

                    with ui.row().classes('gap-2'):
                        ui.button('保存配置', on_click=save_webhook_config, icon='save').props('color=primary')
                        ui.button('测试主Webhook', on_click=test_wecom_webhook, icon='network_check').props('color=secondary')
                        ui.button('测试备用Webhook', on_click=test_backup_webhook, icon='network_check').props('color=secondary')

                    ui.separator()

                    # Info box
                    with ui.card().classes('bg-blue-900 p-4'):
                        ui.label('Webhook获取说明').classes('text-lg font-bold text-white mb-2')
                        ui.label('1. 在企业微信中创建群机器人').classes('text-sm text-gray-200')
                        ui.label('2. 获取Webhook URL (包含key参数)').classes('text-sm text-gray-200')
                        ui.label('3. 将URL粘贴到上方输入框').classes('text-sm text-gray-200')
                        ui.label('4. 点击测试按钮验证连接').classes('text-sm text-gray-200')

            # ===== TAB 3: ALERT THRESHOLDS =====
            with ui.tab_panel(tab_alerts):
                ui.label('预警阈值设置').classes('text-2xl font-bold mb-4 text-white')

                with ui.column().classes('gap-6 w-full max-w-2xl'):
                    # Abnormal price threshold
                    ui.label('异常波动阈值').classes('text-lg font-semibold text-white')
                    with ui.row().classes('items-center w-full gap-4'):
                        abnormal_price_slider = ui.slider(
                            min=1,
                            max=20,
                            value=config_data['alert_thresholds']['abnormal_price_pct'],
                            step=0.5
                        ).classes('flex-grow')
                        abnormal_price_label = ui.label(f'{config_data["alert_thresholds"]["abnormal_price_pct"]}%').classes('text-white font-bold min-w-[80px]')
                        abnormal_price_slider.on('update:model-value', lambda e: abnormal_price_label.set_text(f'{e.args}%'))
                    ui.label('价格波动超过此阈值触发预警').classes('text-xs text-gray-400')

                    ui.separator()

                    # Volume surge threshold
                    ui.label('量比异常阈值').classes('text-lg font-semibold text-white')
                    with ui.row().classes('items-center w-full gap-4'):
                        volume_surge_slider = ui.slider(
                            min=1,
                            max=10,
                            value=config_data['alert_thresholds']['volume_surge_ratio'],
                            step=0.5
                        ).classes('flex-grow')
                        volume_surge_label = ui.label(f'{config_data["alert_thresholds"]["volume_surge_ratio"]}倍').classes('text-white font-bold min-w-[80px]')
                        volume_surge_slider.on('update:model-value', lambda e: volume_surge_label.set_text(f'{e.args}倍'))
                    ui.label('成交量超过均值的倍数').classes('text-xs text-gray-400')

                    ui.separator()

                    # Risk score threshold
                    ui.label('综合风险评分阈值').classes('text-lg font-semibold text-white')
                    with ui.row().classes('items-center w-full gap-4'):
                        risk_score_slider = ui.slider(
                            min=0,
                            max=100,
                            value=config_data['alert_thresholds']['risk_score_threshold'],
                            step=5
                        ).classes('flex-grow')
                        risk_score_label = ui.label(f'{config_data["alert_thresholds"]["risk_score_threshold"]}').classes('text-white font-bold min-w-[80px]')
                        risk_score_slider.on('update:model-value', lambda e: risk_score_label.set_text(f'{e.args}'))
                    ui.label('风险评分超过此值触发高风险预警').classes('text-xs text-gray-400')

                    ui.separator()

                    # Alert type toggles
                    ui.label('预警类型开关').classes('text-lg font-semibold text-white')
                    with ui.column().classes('gap-2'):
                        alert_types = [
                            ('abnormal_price', '异常波动预警', True),
                            ('limit_down', '跌停预警', True),
                            ('volume_surge', '量价异常预警', True),
                            ('negative_news', '负面新闻预警', True),
                            ('indicator_reversal', '指标反转预警', True),
                            ('sector_weakness', '板块弱势预警', False),
                        ]

                        alert_type_checkboxes = {}
                        for type_id, label, default in alert_types:
                            alert_type_checkboxes[type_id] = ui.checkbox(label, value=default)

                    ui.separator()

                    # Save button
                    async def save_alert_config():
                        try:
                            config_data['alert_thresholds']['abnormal_price_pct'] = float(abnormal_price_slider.value)
                            config_data['alert_thresholds']['volume_surge_ratio'] = float(volume_surge_slider.value)
                            config_data['alert_thresholds']['risk_score_threshold'] = int(risk_score_slider.value)

                            if save_config(config_data):
                                ui.notify('预警阈值已保存', type='positive')
                            else:
                                ui.notify('保存失败', type='negative')
                        except Exception as e:
                            ui.notify(f'保存错误: {str(e)}', type='negative')

                    ui.button('保存预警设置', on_click=save_alert_config, icon='save').props('color=primary')

            # ===== TAB 4: REPORT SETTINGS =====
            with ui.tab_panel(tab_reports):
                ui.label('报告生成设置').classes('text-2xl font-bold mb-4 text-white')

                with ui.column().classes('gap-4 w-full max-w-2xl'):
                    # Daily report time
                    ui.label('日报生成时间').classes('text-lg font-semibold text-white')
                    daily_report_time_input = ui.input(
                        label='日报时间',
                        placeholder='例如: 15:30',
                        value=config_data['reports']['daily_report_time']
                    ).classes('w-32')
                    ui.label('收盘后自动生成日报的时间').classes('text-xs text-gray-400')

                    ui.separator()

                    # Weekly report day
                    ui.label('周报生成时间').classes('text-lg font-semibold text-white')
                    weekly_report_day_select = ui.select(
                        label='周报日',
                        options=['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'],
                        value=config_data['reports']['weekly_report_day']
                    ).classes('w-32')
                    weekly_report_time_input = ui.input(
                        label='周报时间',
                        placeholder='例如: 16:00',
                        value='16:00'
                    ).classes('w-32')
                    ui.label('每周生成周报的时间').classes('text-xs text-gray-400')

                    ui.separator()

                    # Auto send options
                    ui.label('自动发送设置').classes('text-lg font-semibold text-white')
                    with ui.column().classes('gap-2'):
                        auto_send_daily_checkbox = ui.checkbox(
                            '自动发送日报到企业微信',
                            value=config_data['reports']['auto_send_daily']
                        )
                        auto_send_weekly_checkbox = ui.checkbox(
                            '自动发送周报到企业微信',
                            value=config_data['reports']['auto_send_weekly']
                        )

                    ui.separator()

                    # Report content options
                    ui.label('报告内容选项').classes('text-lg font-semibold text-white')
                    with ui.column().classes('gap-2'):
                        report_content_checkboxes = {
                            'include_market_summary': ui.checkbox('包含市场概况', value=True),
                            'include_watchlist_status': ui.checkbox('包含监控股票状态', value=True),
                            'include_alerts': ui.checkbox('包含预警记录', value=True),
                            'include_recommendations': ui.checkbox('包含AI分析建议', value=True),
                            'include_comparison': ui.checkbox('包含周对比 (周报)', value=True),
                        }

                    ui.separator()

                    # Save button
                    async def save_report_config():
                        try:
                            config_data['reports']['daily_report_time'] = daily_report_time_input.value
                            config_data['reports']['weekly_report_day'] = weekly_report_day_select.value
                            config_data['reports']['auto_send_daily'] = auto_send_daily_checkbox.value
                            config_data['reports']['auto_send_weekly'] = auto_send_weekly_checkbox.value

                            if save_config(config_data):
                                ui.notify('报告设置已保存', type='positive')
                            else:
                                ui.notify('保存失败', type='negative')
                        except Exception as e:
                            ui.notify(f'保存错误: {str(e)}', type='negative')

                    ui.button('保存报告设置', on_click=save_report_config, icon='save').props('color=primary')

                    ui.separator()

                    # Manual report buttons
                    ui.label('手动生成报告').classes('text-lg font-semibold text-white mt-4')
                    with ui.row().classes('gap-2'):
                        async def generate_daily_report():
                            result = await astock_service.generate_report('daily')
                            if result:
                                ui.notify('日报已生成', type='positive')
                            else:
                                ui.notify('日报生成失败', type='negative')

                        async def generate_weekly_report():
                            result = await astock_service.generate_report('weekly')
                            if result:
                                ui.notify('周报已生成', type='positive')
                            else:
                                ui.notify('周报生成失败', type='negative')

                        ui.button('生成日报', on_click=generate_daily_report, icon='description').props('color=primary')
                        ui.button('生成周报', on_click=generate_weekly_report, icon='description').props('color=secondary')

    # Initial status update
    if config_data['webhook']['wecom_webhook']:
        webhook_status.text = '已配置'
        webhook_status.classes(remove='text-gray-400', add='text-green-400')

    if config_data['webhook']['wecom_webhook_backup']:
        backup_status.text = '备用Webhook: 已配置'
        backup_status.classes(remove='text-gray-400', add='text-green-400')