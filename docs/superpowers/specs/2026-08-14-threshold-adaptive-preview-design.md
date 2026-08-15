# 阈值化/自适应阈值化实时预览设计

## 概述

将实时预览（overlay canvas 逐像素）扩展到「阈值化」（threshold）和「自适应阈值化」（adaptive）两个功能：参数变化实时显示结果，「按住看原图」按钮与空格快捷键同步生效，与二值化/色差二值化体验一致。预览与后端 cv2 执行结果保持一致（项目现有承诺）。

已确认的需求决策：

| 决策点 | 选择 |
|---|---|
| 阈值化类型 | 全部 7 种（binary/binary_inv/trunc/tozero/tozero_inv/otsu/triangle），Otsu/Triangle 前端实现自动阈值算法 |
| 自适应方法 | MEAN_C 积分图、GAUSSIAN_C 可分离高斯卷积，均精确复现 cv2 |
| 交互扩展 | 「原图」按钮 + 空格快捷键扩展到 4 个功能（binary/interval/threshold/adaptive） |
| 性能策略 | 邻域统计图缓存（仅随 method/block 变化），参数拖动只做 O(w×h) 比较 |

## 像素算法规范（与 cv2 语义一致）

### 灰度转换

```
gray = Math.round(0.299 * r + 0.587 * g + 0.114 * b)   // BT.601，与 cv2.cvtColor BGR2GRAY 同权重；round 匹配 saturate_cast
```

### cv2.threshold 7 类型（thresh 阈值、maxval 最大值，比较用严格大于 src > thresh）

| type | 输出 |
|---|---|
| binary | src > thresh ? maxval : 0 |
| binary_inv | src > thresh ? 0 : maxval |
| trunc | min(src, thresh)（maxval 忽略） |
| tozero | src > thresh ? src : 0（maxval 忽略） |
| tozero_inv | src > thresh ? 0 : src（maxval 忽略） |
| otsu | 自动阈值（Otsu 法）+ binary 语义 |
| triangle | 自动阈值（三角法）+ binary 语义 |

### Otsu 自动阈值（最大类间方差法）

1. 计算 256 级灰度直方图
2. 遍历阈值 t（0-255），计算类间方差 σ² = ω0·ω1·(μ0-μ1)²（ω 为类占比、μ 为类均值）
3. 取最大 σ² 对应的 t（平局取最小值——与 OpenCV 遍历方向一致）
4. 输出按 binary 语义：src > t ? maxval : 0

### Triangle 自动阈值（三角法，照 OpenCV thresh.cpp `getThreshVal_Triangle_8u` 逐行复现）

1. 计算 256 级灰度直方图，找最大 bin 位置 max_ind
2. 左端点 left_bound：从左往右第一个非零 bin 的位置，然后 **left_bound--（向外扩展一个空 bin，clamp ≥ 0）**；连线经过 (left_bound, 0)
3. 右端点 right_bound：从右往左（i 从 255 到 1，**不含 index 0**）第一个非零 bin 的位置，然后 **right_bound++（clamp ≤ 255）**
4. 若 `max_ind - left_bound < right_bound - max_ind`（峰离左端更近）→ **翻转直方图（镜像）**，此时 left_bound 成为新的右端
5. 遍历 `i` 从 `left_bound+1` 到 `max_ind`（**不含左端点**），找最大未归一化叉积 `a*i + b*hist[i]`，其中 **a = hist[max_ind]（峰值高度，不是峰值索引）**、**b = left_bound - max_ind**；**dist 初始为 0，叉积 ≤ 0 的 bin 不入选**
6. **thresh--（结果减 1）**；若发生了直方图翻转，**结果需映射回原坐标 `N-1-thresh`**；**不做 0-255 裁剪**（退化情形 cv2 可返回 -1/256，如全平直方图返回 256，此时 binary 语义下全黑，与 cv2 一致）
7. 输出按 binary 语义：src > t ? maxval : 0

（与 OpenCV 实测对照：200 个随机直方图 + 10 个退化用例全部一致。注意该算法与直觉的"垂直距离最大"不同——叉积系数是峰值高度、负叉积被排除、端点外扩一个空 bin、结果减 1，缺一不可。）

### cv2.adaptiveThreshold

```
// 邻域统计（block×block）：
MEAN_C:    mean = boxFilter(src, block)            // replicate 扩展 + 完整 block² 窗口 + 积分图 O(w×h)
GAUSSIAN_C: mean = 可分离高斯卷积，核按 OpenCV getGaussianKernel：
            ksize 3/5/7 用固定二项式核表、9 用 [4,13,30,51,60,51,30,13,4]/256、
            ksize > 9 用 sigma = block*0.15 + 0.35（与 ((block-1)*0.5-1)*0.3+0.8 代数恒等）
            边界同样 replicate 扩展

// 比较（严格大于，与 cv2 一致）：
binary:     src > mean - c ? maxval : 0
binary_inv: src > mean - c ? 0 : maxval
```

取整精度声明：cv2 8U 高斯取整为半入/逐项截断/定点每趟舍入（无统一规则，小图上有非确定性 bug），无法逐位复刻；TS 用精确浮点 + 最近取整，均值图与 cv2 存在 ±1 差异，对二值输出影响可忽略（实测 848 组对拍仅 2 组渐变图 block≥11 边界差 1 像素；MEAN_C 二值输出逐像素一致）。

积分图缓存要点：邻域统计结果只依赖 method + block，C/maxval/type 变化时复用，仅重跑 O(w×h) 比较。

## 前端架构

### utils 层（frontend/src/utils/imageRange.ts 扩展，或新增同目录文件）

纯函数，无 DOM 依赖，可单测：

- `applyThresholdToPixelData(data, type, thresh, maxval)` — 7 种类型变换，就地修改 ImageData.data（RGB 同值 + alpha 255）
- `computeOtsuThreshold(grayHist: number[]): number` — Otsu 阈值
- `computeTriangleThreshold(grayHist: number[]): number` — 三角法阈值
- `computeGrayHistogram(data): number[]` — 由 RGBA 像素数据转灰度直方图（供 otsu/triangle 复用）
- `applyAdaptiveThresholdToPixelData(data, method, type, maxval, block, c)` — 自适应阈值；内部用积分图（MEAN_C）或可分离卷积（GAUSSIAN_C）

### ImageModule.vue 集成

- `applyBinaryPreview` 重构为 `applyPreview`：按 activeFn 分发——binary/interval 走现有 `applyInRangeToPixelData`，threshold 走 `applyThresholdToPixelData`，adaptive 走 `applyAdaptiveThresholdToPixelData`
- overlay canvas 的 v-if 条件：`(activeFn === 'binary' || activeFn === 'interval' || activeFn === 'threshold' || activeFn === 'adaptive') && selectedImage`
- 「原图」按钮 v-if 与空格快捷键 `onKeyDown` 的 activeFn 条件同步扩展为 4 个功能
- 参数 watch：threshold（type/threshold_value/max_value）与 adaptive（method/type/max_value/block/c）变化触发 `applyPreview`
- 自适应缓存：`adaptiveStatsCache = { method, block, grayData 或积分图/卷积结果 }`——method/block 未变时跳过统计重算
- 切换功能时 `clearBinaryPreview` 逻辑不变（四个功能共用同一 canvas）

### 性能

- 常规阈值化：O(w×h) 逐像素，与现有 binary 预览同级
- 自适应 MEAN_C：积分图 O(w×h) + 查询 O(w×h)
- 自适应 GAUSSIAN_C：可分离卷积 O(block×w×h)，仅 method/block 变化时重算（block 拖动为 input-number 低频操作）

## 测试

### 纯函数单测（新文件 frontend/src/utils/imageRange.test.ts 或同目录）

1. 7 种类型变换：构造 3×3 灰度矩阵手算期望输出（含 thresh 边界值 =thresh 与 >thresh）
2. Otsu：双峰直方图（如 50/200 两簇）→ 阈值落在两簇之间；平局取最小
3. Triangle：单峰右偏直方图 → 阈值接近峰值右侧
4. 自适应 MEAN_C：3×3 输入、block=3 → 手算 box 均值与比较结果
5. 自适应 GAUSSIAN_C：3×3、block=3 → 手算 3×3 高斯核卷积结果（核按 sigma 公式计算）
6. 灰度转换：已知 RGB → BT.601 round 结果

### 组件测试（ImageModule.test.ts 扩展）

1. 进入阈值化 → `.binary-preview` 存在（jsdom 无 getImageData，像素正确性由纯函数单测覆盖，组件测试只断言 canvas 存在性与显隐）
2. 进入自适应阈值化 → `.binary-preview` 存在
3. threshold/adaptive 下「原图」按钮存在、空格快捷键生效（复用现有用例模式）
4. 离开 4 个功能 → canvas/按钮消失

## 非目标（YAGNI）

- 不做阈值/自适应预览的降采样
- 不做高斯卷积结果的进一步缓存（block 低频变化已足够）
- 不改后端 threshold_image / adaptive_threshold 语义
- 不为 preview 引入 Web Worker
