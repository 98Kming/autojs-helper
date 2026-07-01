# 设备连接模块 UI 设计

> 日期：2026-06-29 · 状态：已确认

## 概述

设备连接面板，支持多设备同时连接、状态展示、批量操作、断线自动重连、状态轮询。以左侧面板形式嵌入主窗口。

## 布局

- **位置**：主窗口左栏，固定宽度 220px（可收缩至 40px）
- **结构**：顶部标题栏 → 设备列表（不分组） → 底部批量操作栏

## 设备条目

每个设备条目包含：

| 元素 | 说明 |
|------|------|
| ☐ 勾选框 | 常驻显示，用于批量选择 |
| 设备名称 + IP | 名称加粗，IP 灰色小字 |
| 状态点 | ● 绿=在线，● 红=离线，⟳ 橙=重连中 |
| 左侧色条 | 绿色=在线，红色=离线，橙色=重连中 |

- hover 设备条目 → 以 el-popover 弹出详情卡片
- 选中设备（勾选框）→ 条目加蓝色 outline

## 设备状态

| 状态 | 颜色 | 说明 |
|------|------|------|
| 在线 | 绿色 ● | WebSocket 已连接，显示延迟 ms |
| 离线 | 红色 ● | 主动断开或从未连接 |
| 重连中 | 橙色 ⟳ | 意外断线后自动重连，显示重试次数 |

## 交互

### Hover — 详情卡片

- 使用 el-popover，hover 200ms 后显示
- 位置：右侧展开（placement: right-start）
- 内容：名称、IP:端口、延迟/重连进度、分辨率、AutoJS 版本
- 操作按钮：断开/重连/取消重连、移除
- 收缩态下（40px）hover 状态点同样弹出详情卡片

### 断线自动重连

- 已连接设备意外断线 → 自动进入重连状态（橙色）
- 显示重试进度（当前次数/最大次数）
- 用户可手动取消重连
- 重连成功后恢复在线状态；达上限后转为离线

### 批量操作

- 勾选 ≥1 台设备后底部弹出操作栏
- 显示已选数量，拆分为在线/离线计数
- **连接**：发起 WebSocket 连接，并发限制 5
- **断开**：断开选中设备
- **删除**：从列表移除选中设备

### 添加设备

- 头部「＋」按钮打开添加设备对话框
- 添加成功后自动发起连接
- 支持 syncAddDevice 后端同步（pywebview 环境）和本地 addDevice 降级

### 状态轮询

- onMounted 时等待 pywebview bridge 注入（支持 pywebviewready 事件 + 3s 超时）
- 加载设备列表后每 3 秒轮询后端状态
- 对比 status/latency/reconnectRetry 变化后增量更新前端
- onUnmounted 时停止轮询

## 详情卡片

卡片以 el-popover 弹出，不含独立路由：

```
┌──────────────────────────────────┐
│  设备名称             在线       │
├──────────────────────────────────┤
│  IP          192.168.1.1:9319    │
│  延迟        12ms               │
│  分辨率      1080×1920          │
│  AutoJS      v2.0.1             │
├──────────────────────────────────┤
│  [断开] [重连] [取消重连] [移除] │
└──────────────────────────────────┘
```

- 使用 Element Plus 的 el-popover 组件
- 不跟随鼠标位置，固定在条目右侧展开
- popper-class 设置 padding: 0，内边距由组件自己控制

## 组件结构

| 组件 | 职责 |
|------|------|
| `DevicePanel.vue` | 容器：管理收缩展开、添加设备对话框、加载/轮询生命周期 |
| `DeviceItem.vue` | 设备条目：el-popover + 勾选框 + 状态色条 + 名称/IP |
| `DeviceDetail.vue` | 详情卡片内容：信息展示 + 操作按钮 |
| `BatchActions.vue` | 批量操作栏：连接/断开/删除按钮，在线/离线计数 |

## 组件状态

```ts
/** 设备连接状态 */
type DeviceStatus = 'online' | 'offline' | 'reconnecting'

interface DeviceInfo {
  id: string
  name: string
  ip: string
  port: number
  status: DeviceStatus
  latency: number | null
  resolution: string | null
  autojsVersion: string | null
  onlineDuration: number | null
  reconnectRetry: number
  reconnectMax: number
  autoReconnect: boolean
}
```

## 设计文件

- 视觉稿：`.superpowers/brainstorm/154-1782719817/content/connection-final.html`
