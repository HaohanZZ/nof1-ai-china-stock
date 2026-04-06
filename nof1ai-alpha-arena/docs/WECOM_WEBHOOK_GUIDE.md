# 企业微信Webhook配置指南

## 概述

本指南帮助您配置企业微信Webhook，实现A股监控预警的消息推送。

## 前置条件

1. 拥有企业微信管理员权限
2. 已创建企业微信群聊
3. 已安装企业微信客户端（手机/电脑）

## 步骤一：创建群机器人

### 1. 打开群设置

1. 在企业微信中打开目标群聊
2. 点击右上角 `...` 打开群设置
3. 选择 `群机器人` → `添加机器人`

### 2. 创建新机器人

1. 点击 `新建机器人`
2. 输入机器人名称，如：`A股监控助手`
3. 点击 `添加`

### 3. 获取Webhook地址

创建成功后，复制Webhook地址，格式如下：

```
https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
```

⚠️ **注意**: 请妥善保管Webhook地址，不要泄露给他人。

## 步骤二：配置系统

### 方法一：配置文件方式

编辑 `.env` 文件：

```env
# 预警推送Webhook（必填）
WECOM_ALERT_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here

# 报告推送Webhook（可选，不填则使用预警Webhook）
WECOM_REPORT_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here

# 备用Webhook（可选）
WECOM_BACKUP_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key_here

# 通知时段（默认9点到21点）
NOTIFICATION_HOURS=9-21
```

### 方法二：GUI界面配置

1. 打开应用设置页面
2. 找到 `企业微信配置` 部分
3. 填入Webhook地址
4. 点击 `测试连接` 验证

## 步骤三：验证配置

### 命令行测试

```bash
# 发送测试消息
curl -X POST "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=your_key" \
  -H "Content-Type: application/json" \
  -d '{
    "msgtype": "text",
    "text": {"content": "测试消息：配置成功！"}
  }'
```

### GUI测试

在设置页面点击 `测试Webhook` 按钮，系统会发送测试消息：

```
【测试消息】企业微信推送测试成功
时间：2026-04-06 22:00:00
```

## 消息格式示例

### 预警消息

```markdown
【风险预警】贵州茅台 (600519)

⚠️ 预警类型: 跌停预警
📊 风险等级: 高风险
📉 当前价格: 1450.00 (-8.5%)

详情:
- 距离跌停仅差1.5%
- 成交量异常放大3.2倍
- MACD出现死叉信号

建议: 密切关注，考虑止损

⏰ 2026-04-06 14:35:00
```

### 日报摘要

```markdown
【日报摘要】2026-04-06

📈 市场概况
- 上证指数: 3150.23 (+0.85%)
- 深证成指: 10250.67 (+1.23%)

📊 自选股表现
- 上涨: 6只
- 下跌: 4只
- 涨停: 1只

⚠️ 今日预警: 3条
- 高风险: 1条
- 中风险: 2条

📌 重点关注
- 600519 贵州茅台: 跌停预警

⏰ 报告时间: 15:30
```

## 高级配置

### 多Webhook配置

支持配置多个Webhook实现不同功能：

```env
# 预警专用（高优先级，实时推送）
WECOM_ALERT_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=alert_key

# 报告专用（低优先级，定时发送）
WECOM_REPORT_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=report_key

# 备用Webhook（主Webhook失败时使用）
WECOM_BACKUP_WEBHOOK=https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=backup_key
```

### 静默时段

```env
# 仅在9:00-21:00推送消息
NOTIFICATION_HOURS=9-21
```

静默时段的消息会被队列保存，在下一允许时段统一发送。

### 消息批量

对于中等优先级的预警，系统会自动批量发送（每5分钟一条汇总消息）。

## 故障排查

### 问题1: 消息发送失败

检查项：
1. Webhook地址是否正确
2. 网络是否可访问 `qyapi.weixin.qq.com`
3. 机器人是否被移除或禁用

### 问题2: 消息格式异常

检查项：
1. 消息内容是否超过4096字节
2. Markdown格式是否正确
3. 特殊字符是否转义

### 问题3: 频繁推送被限制

企业微信限制：
- 每分钟最多20条消息
- 每小时最多200条消息

解决方案：调整预警阈值，减少低优先级推送。

## 安全建议

1. **不要分享Webhook地址**
2. **定期更换机器人Key**
3. **使用专用群聊**
4. **设置消息审批流程**（企业版）

## 附录

### Webhook API文档

- 官方文档: https://developer.work.weixin.qq.com/document/path/91770
- 支持消息类型: text, markdown, image, news, file

### 消息格式规范

企业微信Markdown支持的格式：

```markdown
# 标题
**加粗**
*斜体*
> 引用
`代码`
- 列表项
[链接](url)
<font color="warning">红色</font>
<font color="info">绿色</font>
```