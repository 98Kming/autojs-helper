# 识图缩放参数设计

## 概述

为前端「识图」功能增加缩放参数：用户可选择**缩放模板图**或**缩放屏幕截图**，按固定比例（1%~100%，只缩不放）缩小后再匹配。解决模板与屏幕分辨率不匹配导致的匹配失败问题。

缩放逻辑统一在设备端 `handleFindImage` 实现（方案 A）：前端只加 UI，Python 各层纯透传。旧调用（不传 `scale`）行为与现在完全一致。

## 参数定义

| 参数 | 类型 | 范围 | 默认 | 说明 |
|---|---|---|---|---|
| `scale` | float | 0.01 ~ 1.0 | 1.0 | 缩放比例，1.0 表示不缩放 |
| `scaleTarget` | string | `"template"` / `"screen"` | `"template"` | 缩放对象：模板图 / 屏幕截图 |

- 前端 UI 显示百分比（1%~100%），传输时用小数
- 后端各层不校验范围，设备端解析时校验（`0 < scale <= 1` 才生效，否则按 1.0 忽略）
- MCP 入口（autojs_mcp.py）本次不加参数（YAGNI），设备端参数可选，未来需要时只需补透传

## 设备端 `/find-image` 端点（autojs-server.js）

`handleFindImage` 处理流程新增：

```
解析 params.scale（0 < scale <= 1 才生效，否则按 1.0）、params.scaleTarget（缺省 "template"）

scaleTarget == "template":
    template = images.scale(template, scale, scale)   // 模板缩小后匹配
    region 不变；匹配坐标直接返回

scaleTarget == "screen":
    screen  = images.scale(screen, scale, scale)      // 截屏缩小后匹配
    region 同步缩放: [x*scale, y*scale, w*scale, h*scale]
    匹配坐标还原: x/scale, y/scale                    // 映射回真实屏幕坐标
```

关键点：

1. **缩放截图时必须同步缩放 region**，否则搜索区域在缩小后的截图上错位
2. **缩放截图时必须还原匹配坐标**（除以 scale），否则返回的是缩小图坐标，点不中真实位置
3. 缩放模板时二者都无需处理
4. `images.scale(img, scale, scale)` 等比缩放，等比参数避免变形
5. 模板缩放后若仍大于屏幕，`matchTemplate` 报错由现有错误分支返回

## Python 链路（纯透传）

### app/connection.py — DeviceConnection.find_image()

```python
def find_image(self, template_base64: str, threshold: float = 0.7,
               region: dict | None = None, timeout: float = 30.0,
               scale: float = 1.0, scale_target: str = "template") -> dict:
```

body 增加 `scale`、`scaleTarget` 字段（照现有 `region` 可选字段模式）。

### app/script_api.py — ScriptAPI.find_image_on_device()

`find_image_on_device(device_id, img_id, threshold=0.7, region=None, image_api=None, scale=1.0, scale_target="template")`，透传给 `conn.find_image`。

### main.py — _RootAPI.find_image_on_device()

`find_image_on_device(device_id, img_id, threshold, region, scale, scale_target)` 透传给 ScriptAPI。**转发层回归重点**（项目测试规则）。

### pywebview.d.ts

`find_image_on_device` 签名增加 `scale?: number`、`scaleTarget?: "template" | "screen"`。

## 前端（ImageModule.vue）

### 参数模型

`params.recognize` 新增：

```js
scale: 100,          // 百分比显示，发送时 /100
scaleTarget: 'template',
```

### UI（识图参数区，相似度滑块下方）

```
缩放入参
  [模板图] [屏幕截图]   ← el-radio-group 绑定 scaleTarget
  缩放比例 100%         ← el-slider 1%~100%，step 5，绑定 scale
```

- `scale === 100`（不缩放）时禁用 radio-group（缩放对象无意义）
- 执行逻辑：`api.find_image_on_device(device_id, imgId, p.threshold, region, p.scale / 100, p.scaleTarget)`

## 测试

按项目测试规则从入口层打进去（本地 HTTP server 模拟设备端）：

1. **tests/test_api.py**（DeviceConnection 层）：`find_image` 成功时 body 包含 `scale`/`scaleTarget` 字段；缺省值 1.0 / "template"
2. **tests/test_script_api.py**：mock server 的 `/find-image` 路由断言收到 `scale`/`scaleTarget`；`find_image_on_device` 透传正确
3. **tests/test_root_api.py**：`_RootAPI.find_image_on_device` 将 scale/scale_target 正确透传到 ScriptAPI（转发层回归重点）

设备端 JS 坐标还原逻辑无自动化测试框架，靠真机验收。

## 验收清单

1. pytest 全绿
2. 前端构建通过（`dist` 产出正常）
3. 真机验收（经用户确认后执行）：
   - 部署新版 autojs-server.js 到设备
   - 不传缩放参数 → 与旧行为一致
   - 缩放模板图：模板缩小后能匹配到截图上的小图
   - 缩放屏幕截图：圈选区域 + 匹配坐标还原准确（点中真实位置）
