# 临时脚本持久化

## 问题

当前临时脚本的内容只存在前端内存 `editorContent` 中，切换到其他脚本或重启应用后内容丢失。

## 目标

临时脚本内容自动持久化到后端，并在界面上显示缓存状态。

## 方案

### 存储

利用已有的 `script_save` / `script_read` API，以 `__temp__.js` 为文件名存储。该文件不出现在脚本列表中。

### 前端改动

#### CodeModule.vue

- **加载**：选中临时脚本时调用 `api.script_read('__temp__.js')`，将返回内容设为 `editorContent` 和 `savedContent`。文件不存在时后端返回 `content: null`，前端用 `?? ''` 转为空内容。
- **自动保存**：监听编辑器内容变化，500ms 防抖后调用 `api.script_save('__temp__.js', editorContent, true)`，成功后更新 `savedContent`。
- **组件卸载保存**：`onBeforeUnmount` 检查内容是否已同步，未同步时直接 fire-and-forget 保存。
- **跨 tab 保持**：模块级 `useTempScript` composable 缓存编辑器内容，切 tab 回来不丢失。
- **状态追踪**：直接复用现有的 `isDirty`（`editorContent !== savedContent`）和 `savedContent` 机制。

#### ScriptEditor.vue

临时脚本也显示保存状态：
- 已同步 → 显示「已缓存」
- 未同步（防抖等待中）→ 显示「缓存中...」
- 保存失败 → 显示「缓存失败」

#### ScriptList.vue

过滤掉 `__temp__.js`，不在列表中展示。

### 后端改动

#### script_save 新增 overwrite 参数

`ScriptAPI.script_save()` 和 `_RootAPI.script_save()` 的转发层都增加了 `overwrite: bool = False` 参数：

- `overwrite=True`：直接覆盖同名文件，不走 `_unique_path()` 后缀逻辑
- `overwrite=False`（默认）：保持原有自动加后缀行为，不破坏普通脚本保存

临时脚本调用时传 `overwrite=True`，确保 `__temp__.js` 始终被覆盖而非生成 `__temp__(1).js`。

#### script_read 处理文件不存在

`_RootAPI.script_read()` 捕获 `FileNotFoundError`，返回 `{name, content: None}`。避免 pywebview 在控制台打印无意义的异常 traceback。

## 未做的事

- 不添加手动"保存"按钮（自动保存已覆盖）
- 不清理 `__temp__.js`（体积很小，保留无影响）
- 不做多版本/历史（单文件覆盖即可）
