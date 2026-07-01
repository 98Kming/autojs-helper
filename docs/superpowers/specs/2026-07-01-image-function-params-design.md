# 图像功能按钮参数 — UI 设计

## 概述

仅前端改动。ImageModule 参数区根据选中的功能按钮动态渲染对应参数控件。

## 范围

- 只改一个文件：`frontend/src/components/ImageModule.vue`
- 不涉及后端、不新增 API、不修改类型声明、不修改 autojs-server.js
- "执行"按钮保持无 handler（纯 UI），后续实现

## 参数联动

切换功能时，参数区动态渲染对应的控件组：

### 截图（无参数）

显示提示文字。仅"执行"按钮可用。

```
[点击「执行」直接全屏截图]
```

- 无参数控件
- filename placeholder: screenshot_01

### 裁剪

```
[x: ┌──────┐]  [y: ┌──────┐]
[width: ┌────┐]  [height:┌────┐]
```

- x, y: el-input-number，min 0，无上限
- width, height: el-input-number，min 1，无上限
- filename placeholder: crop_01

### 灰度化

显示提示文字，无参数选择。

```
[点击「执行」直接灰度化当前图片]
```

- 无参数控件（后端固定 BGR→GRAY 转换）
- filename placeholder: grayscale_01

### 阈值化

对应 OpenCV `threshold(img, threshold, maxVal[, type])`。

```
[类型: ┌────────────▼┐]
       │ Binary      │
       │ Binary Inv  │
       │ Trunc       │
       │ ToZero      │
       │ ToZero Inv  │
       │ Otsu        │
       │ Triangle    │
       └─────────────┘
[阈值: ─────●─────── 128]
[最大值: ─────●────── 255]
```

- type: el-select
- threshold_value: el-slider (0-255)，始终显示（Otsu/Triangle 下后端忽略该值）
- max_value: el-slider (0-255)
- filename placeholder: threshold_01

### 二值化

对应 OpenCV `adaptiveThreshold(img, maxValue, adaptiveMethod, thresholdType, blockSize, C)`。

```
[自适应方法: ┌──────────▼┐]
             │ MEAN_C    │
             │ GAUSSIAN_C│
             └───────────┘
[阈值类型: ┌─────────▼┐]
           │ Binary    │
           │ Binary Inv│
           └──────────┘
[最大值: ─────●────── 255]
[块大小: ┌──┐] [C常数: ┌─┐]
```

- adaptive_method: el-select（mean_c / gaussian_c）
- threshold_type: el-select（binary / binary_inv）
- max_value: el-slider (0-255)
- block_size: el-input-number，min 3，step 2
- c_constant: el-input-number
- filename placeholder: binary_01

### 识图（找图）

对应 `images.findImage(img, template[, options])`。

```
[相似度: ────●──── 0.90]
[▸ 限定搜索区域]            (折叠面板，展开后显示 x/y/w/h)
```

- threshold: el-slider (0.0-1.0, step 0.05)
- 限定搜索区域: el-collapse accordion，内含 x/y/w/h el-input-number
- filename placeholder: match_01

## 组件状态

```ts
// 当前激活功能（已有）
const activeFn = ref<string>('screenshot')

// 各功能参数（从扁平结构重构为按功能分组的）
const params = reactive({
  crop: { x: 0, y: 0, width: 100, height: 100, filename: '' },
  grayscale: { filename: '' },
  threshold: { type: 'binary', threshold_value: 128, max_value: 255, filename: '' },
  binary: { adaptive_method: 'mean_c', threshold_type: 'binary', max_value: 255, block_size: 11, c_constant: 2, filename: '' },
  recognize: {
    threshold: 0.9,
    regionEnabled: false, region_x: 0, region_y: 0, region_w: 100, region_h: 100,
    filename: ''
  },
})

// exec-area 的文件名输入框，按当前功能切换绑定
const currentFilename = computed({
  get: () => {
    if (activeFn.value === 'screenshot') return ''
    return (params as any)[activeFn.value]?.filename ?? ''
  },
  set: (val) => {
    if (activeFn.value === 'screenshot') return
    const p = (params as any)[activeFn.value]
    if (p) p.filename = val
  },
})
currentFilenamePlaceholder  // 根据 activeFn 返回对应 placeholder
```

各功能对应的 filename placeholder：

| 功能 | placeholder |
|------|-------------|
| screenshot | screenshot_01 |
| crop | crop_01 |
| grayscale | grayscale_01 |
| threshold | threshold_01 |
| binary | binary_01 |
| recognize | match_01 |

## 布局

参数区放在右侧功能面板，"适应窗口"按钮下方、"执行"按钮上方。保持此整体布局不变，只替换内部的参数控件内容。

## 涉及文件

| 文件 | 改动 |
|------|------|
| `frontend/src/components/ImageModule.vue` | 重构 params 数据为分组结构，参数区模板改为动态渲染 |
