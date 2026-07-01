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

不显示参数区。仅"执行"按钮可用。

### 裁剪

```
[x: ┌──────┐]  [y: ┌──────┐]
[width: ┌────┐]  [height:┌────┐]
[文件名: ┌──────────┐]
```

- x, y, width, height: el-input-number，精度 0，min 0
- filename: el-input，placeholder "crop_01"

### 灰度化

```
[方法: ┌──────────────▼┐]
       │ BGR→GRAY     │
       │ 亮度法       │
       │ 平均法       │
       │ 去饱和度     │
       └──────────────┘
[文件名: ┌──────────┐]
```

- method: el-select
- filename: el-input

### 阈值化

```
[类型: ┌──────▼┐]  [方法: ┌───▼┐]
       │ binary │         │fixed│
       │ bin_inv│         │otsu │
       │ trunc  │         │tri  │
       │ tozero │         └─────┘
       │ tz_inv │
       └────────┘
[阈值: ─────●─────── 128]  (仅 fixed 时显示)
[最大值: ─────●────── 255]
[文件名: ┌──────────┐]
```

- type: el-select
- method: el-select
- threshold_value: el-slider (0-255)，v-if="method==='fixed'"
- max_value: el-slider (0-255)
- filename: el-input

### 二值化

```
[方法: ┌──────────────▼┐]
       │ 固定阈值      │
       │ Otsu          │
       │ 自适应均值    │
       │ 自适应高斯    │
       └──────────────┘
[阈值: ────●──────── 128]     (fixed/otsu 时显示)
[块大小: ┌──┐] [C常数: ┌─┐]  (adaptive 时显示)
[反色: □]                     (复选框)
[文件名: ┌──────────┐]
```

- method: el-select
- threshold: el-slider (0-255)，v-if="method==='fixed' || method==='otsu'"
- block_size: el-input-number (奇数)，v-if 方法以 adaptive 开头
- c_constant: el-input-number，v-if 方法以 adaptive 开头
- invert: el-checkbox
- filename: el-input

### 识图（找图）

```
[模板来源: ┌──────▼┐]
           │ 本地图片│
           │ 上传    │
           └────────┘
[模板图片: ┌──────────▼┐]     (来源=本地时显示)
           │ img_01    │
           │ img_02    │
           └───────────┘
[相似度: ────●──── 0.80]
[最多匹配: ┌─┐]
[匹配算法: ┌──────────▼┐]
           │ CCOEFF_NORMED│
           │ CCORR_NORMED │
           │ SQDIFF_NORMED│
           └──────────────┘
[限定区域: □]                 (展开后显示 x/y/w/h)
[文件名: ┌──────────┐]
```

- template_source: el-radio-group (local/upload)
- template_id: el-select，选项来自图片列表（v-if local）
- threshold: el-slider (0.0-1.0, step 0.05)
- max_count: el-input-number (min 1)
- match_method: el-select
- region 折叠面板: el-collapse，内含 x/y/w/h el-input-number
- filename: el-input

## 组件状态

```ts
// 当前激活功能（已有）
const activeFn = ref<string>('screenshot')

// 各功能参数（已有 params 对象替换为分组的）
const params = reactive({
  crop: { x: 0, y: 0, width: 100, height: 100, filename: '' },
  grayscale: { method: 'bgr2gray', filename: '' },
  threshold: { type: 'binary', method: 'fixed', threshold_value: 128, max_value: 255, filename: '' },
  binary: { method: 'adaptive_mean', threshold: 128, block_size: 11, c_constant: 2, invert: false, filename: '' },
  recognize: {
    template_source: 'local', template_id: '',
    threshold: 0.8, max_count: 1, match_method: 'ccoeff_normed',
    regionEnabled: false, region_x: 0, region_y: 0, region_w: 100, region_h: 100,
    filename: ''
  },
})

// 各功能的参数字段列表，用于动态渲染
const functionParams = {
  screenshot: [],
  crop: ['x', 'y', 'width', 'height', 'filename'],
  grayscale: ['method', 'filename'],
  threshold: ['type', 'method', 'threshold_value', 'max_value', 'filename'],
  binary: ['method', 'threshold', 'block_size', 'c_constant', 'invert', 'filename'],
  recognize: ['template_source', 'template_id', 'threshold', 'max_count', 'match_method', 'region', 'filename'],
}
```

## 布局

参数区放在右侧功能面板，当前在 "适应窗口" 按钮下方、"执行"按钮上方。保持此整体布局不变，只替换内部的参数控件内容。

## 涉及文件

| 文件 | 改动 |
|------|------|
| `frontend/src/components/ImageModule.vue` | 重构 params 数据为分组结构，参数区模板改为动态渲染 |
