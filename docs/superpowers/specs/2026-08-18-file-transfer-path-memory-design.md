# 传输文件记住上次路径 设计文档

日期：2026-08-18

## 背景与目标

PC→设备任意文件传输功能（[2026-08-18-file-transfer-design.md](2026-08-18-file-transfer-design.md)）已上线。增强需求：记住上次使用的两个路径——设备端目标目录、PC 文件对话框起始目录，减少重复输入。

## 设计

### 1. 设备端目标目录（前端 localStorage）

- DeviceDetail.vue `handleUploadFiles`：prompt 的 `inputValue` 从 `localStorage.getItem('autojs-helper:upload-target-dir')` 读取，无则默认 `/sdcard/Download`
- 用户确认目录后 `localStorage.setItem` 写回（无论上传成败——用户输入即视为使用过）
- 纯前端，零后端改动

### 2. PC 文件对话框起始目录（后端持久化）

- `FileTransferAPI.__init__` 新增可选参数 `state_path`（默认 `~/.autojs-helper/file_transfer.json`），测试可注入临时路径
- 构造时加载 `{"last_pick_dir": "..."}`；目录已不存在（被删/改名）则视为空
- `_pick_files` 调 `create_file_dialog(..., directory=self._last_dir or None)`（pywebview 原生支持 directory）
- 用户选择文件后（非取消），取第一个文件的 `os.path.dirname` 更新 `_last_dir` 并写回 state 文件；写失败静默（不影响上传主流程）
- 跨会话保留，不依赖前端

### 3. 图片发送到设备目标目录（前端 localStorage）

- ImageModule.vue `sendImagesToDevices`：prompt 的 `inputValue` 从 `localStorage.getItem('autojs-helper:send-image-target-dir')` 读取，无则默认 `/sdcard/AutoJS6/images`
- `startsWith('/')` 校验通过后 `localStorage.setItem` 写回
- 与节 1 同款模式，key 区分用途（`send-image-target-dir` vs `upload-target-dir`）

## 测试

### 后端 `tests/test_file_api.py`

- 注入临时 state_path 且已有上次目录 → `create_file_dialog` 收到 `directory=上次目录`
- 无 state 文件 → `directory=None`
- 选择文件后 → state 文件写入新目录（断言 json 内容）
- state 中目录已不存在 → 视为空，directory=None
- 取消选择 → state 不变

### 前端 `DeviceDetail.test.ts`

- localStorage 已有值 → prompt 的 inputValue 用该值（断言 prompt 调用参数）
- 无值 → 默认 `/sdcard/Download`
- 确认目录后 → localStorage 写回（断言 setItem 调用）
- 非法目录不写回（负向断言）

### 前端 `ImageModule.test.ts`

- localStorage 已有值 → prompt 的 inputValue 用该值
- 无值 → 默认 `/sdcard/AutoJS6/images`
- 确认目录后 → localStorage 写回

## 不做的事（YAGNI）

- 不做 per-device 目标目录记忆（多设备各记各的）——单键全局即可，有需要再说
- 不做 ImageAPI.import_images 等文件对话框的起始目录记忆（仅 FileTransferAPI 的文件选择对话框记忆）
- 不做配置文件合并（state 文件独立，与 db 分离）
