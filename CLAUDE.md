# autojs-helper 项目配置

## UI 设计
- UI 使用 Element Plus 设计风格（<https://element-plus.org/>）

## 测试规则
- 测试 API 必须从调用入口层（`_RootAPI`/`main.py`）打进去，不能跳过转发层直接测实现层（如 `ScriptAPI`）。转发层是参数透传和异常处理最容易遗漏的地方
