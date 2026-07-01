# AutoJS 代码执行模块设计

## 1. 架构总览

```
前端 (Vue + Element Plus)         后端 (Python)               AutoJS 设备
┌──────────────────────┐    ┌────────────────────┐    ┌──────────────────┐
│ CodeModule.vue       │    │ ScriptAPI          │    │                  │
│  ├─ ScriptList       │───▶│  ├─ 脚本 CRUD       │───▶│  POST /exec      │
│  ├─ ScriptEditor     │    │  ├─ code_exec()     │    │  ← 返回执行结果   │
│  └─ OutputConsole    │    │  └─ code_exec_multi │    │                  │
│         │            │    │         │            │    │                  │
│  pywebview.api       │    │  DeviceConnection   │    │                  │
└──────────────────────┘    │  .exec_script()     │    └──────────────────┘
                            └────────────────────┘
```

脚本文件存储：`~/.autojs-helper/scripts/` 目录，每个脚本一个 `.js` 文件。

## 2. 后端 API

### 2.1 脚本管理

| API | 参数 | 返回 | 说明 |
|-----|------|------|------|
| `script_list()` | 无 | `[{name, mtime}]` | 列出所有 .js 文件，按 mtime 倒序 |
| `script_read(name)` | name: str | `{name, content}` | 读取文件内容 |
| `script_save(name, content)` | name, content | `{name}` | 写入/创建文件 |
| `script_rename(old_name, new_name)` | old, new | `{name}` | 重命名 |
| `script_delete(name)` | name | `{}` | 删除文件 |

- `script_list` 始终排除 "临时脚本"（临时脚本仅前端存在）
- 重名时自动追加 `(n)` 后缀

### 2.2 代码执行

| API | 参数 | 返回 | 说明 |
|-----|------|------|------|
| `code_exec(device_id, code)` | device_id, code | `{result, error}` | 单设备执行，通过 DeviceConnection.exec_script() |
| `code_exec_multi(device_ids, code)` | device_ids, code | 逐条返回 | 并行执行，每完成一个设备立即返回一条 |

- `code_exec_multi` 使用多线程并行，不等待全部完成再返回
- 返回格式：`{device_id, device_name, ip, result, error, elapsed_ms}`
- 超时默认 30s，可通过参数覆盖

## 3. 前端组件

### CodeModule.vue（入口）

WorkArea 中 "代码" tab 的入口组件。

```
┌──────────────────────────────────────────────────────┐
│ ┌──────────┐ ┌──────────────────────────────────────┐│
│ │ScriptList│ │  ScriptEditor                         ││
│ │ (240px)  │ │  ┌──────────────────────────────────┐││
│ │          │ │  │  // 编辑区                        │││
│ │          │ │  │  console.log("hello");           │││
│ │          │ │  └──────────────────────────────────┘││
│ │          │ │  [设备 ▾] [▶ 执行] [保存]             ││
│ ├──────────┤ ├──────────────────────────────────────┤│
│ │          │ │  OutputConsole                        ││
│ │          │ │  [合并/分设备 ▾] [清空]               ││
│ └──────────┘ │  ── 设备A ────────────────────────── ││
│              │  > Hello                             ││
│              │  ── 设备B ────────────────────────── ││
│              │  > Hello                             ││
│              └──────────────────────────────────────┘│
└──────────────────────────────────────────────────────┘
```

布局：上下 55%/45% 分割编辑器和控制台，左侧 240px 脚本列表。

### ScriptList.vue

**功能：**
- 顶部搜索框实时过滤脚本名
- "📄 临时脚本" 固定置顶，点击清空编辑器
- 已保存脚本列表，点击选中加载到编辑器
- 每项右键菜单：重命名、删除
- 底部 [+ 新建脚本] 按钮

**临时脚本规则：**
- 不在后端创建文件，仅前端维护
- 切换到已保存脚本时自动丢弃临时内容（无保存提示）
- 如果临时脚本正在编辑中切到已保存脚本 → 不提示直接丢弃

**重名处理：**
- 新建默认名 `新脚本.js`，重名 → `新脚本(1).js`
- `script_save` / `script_rename` 后端处理重名冲突

### ScriptEditor.vue

**功能：**
- `<textarea>` + highlight.js 语法高亮（JavaScript 模式）
- 顶部栏显示文件名 + 保存状态 `💾 已保存` / `⚠️ 未保存`
- 设备多选下拉（仅列出在线设备）
- [▶ 执行] 和 [💾 保存] 按钮
- 快捷键：Ctrl+S 保存，Ctrl+Enter 执行
- 临时脚本隐藏保存按钮和保存状态，保留设备选择和执行

**设备选择器：**
- 多选 el-select，显示已选数量 "已选 3 台"
- 选项显示设备名+IP，离线设备置灰不可选
- 全选/取消快捷操作

### OutputConsole.vue

**功能：**
- 工具栏：模式切换 [合并/分设备] + [清空] + 自动滚动开关
- 每次执行追加新输出到底部，auto-scroll 默认开启
- 成功/失败用颜色区分

**合并模式（默认）：**
```
── 设备A (192.168.1.2) ────────────────────────
> Hello from AutoJS
> 耗时: 230ms
── 设备B (192.168.1.3) ────────────────────────
> Hello from AutoJS
> 耗时: 310ms
```

**分设备模式：**
```
[设备A] [设备B] [设备C]  ← tab
────────────────────────
> Hello from AutoJS
> 耗时: 230ms
```

**执行进度：**
- 多设备执行时显示进度：`执行中... 3/3 ████████ 100%`
- 完成后显示 `完成` 保持 3s 后消失

## 4. 类型定义

```typescript
// frontend/src/types/script.ts
interface ScriptInfo {
  name: string
  mtime: string | null
}

interface ExecOutput {
  deviceId: string
  deviceName: string
  ip: string
  content: string
  isError: boolean
  elapsedMs: number
  timestamp: number
}

type ConsoleMode = 'merged' | 'split'
```

## 5. 涉及文件变更

| 文件 | 变更 |
|------|------|
| `app/api.py` -> `app/script_api.py` | 新增 ScriptAPI 类 |
| `main.py` | _RootAPI 新增 ScriptAPI 转发 |
| `frontend/src/pywebview.d.ts` | 新增 script 和 code_exec 类型声明 |
| `frontend/src/types/script.ts` | 新增类型定义 |
| `frontend/src/components/CodeModule.vue` | 新增 |
| `frontend/src/components/ScriptList.vue` | 新增 |
| `frontend/src/components/ScriptEditor.vue` | 新增 |
| `frontend/src/components/OutputConsole.vue` | 新增 |
| `frontend/src/components/WorkArea.vue` | 代码 tab 内容替换为 CodeModule |
