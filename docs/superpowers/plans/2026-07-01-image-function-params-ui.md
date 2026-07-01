# 图像功能按钮参数 UI 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** ImageModule 的参数区根据选中的功能按钮动态渲染对应的参数控件（仅 UI，无后端调用）。

**架构：** 只改一个文件 `frontend/src/components/ImageModule.vue`。params 对象从扁平结构重构为按功能分组的结构，模板中用 v-if 切换参数控件组。执行按钮保持无 handler。

**技术栈：** Vue 3 + Element Plus + TypeScript

---

## 涉及文件

| 文件 | 改动类型 |
|------|---------|
| `frontend/src/components/ImageModule.vue` | 修改 |

## 先决条件

从 `feature/image-module` 创建新分支：

```bash
git checkout feature/image-module
git checkout -b feat/image-function-params-ui
```

---

### 任务 1：重构 params 数据对象

**文件：** 修改 `frontend/src/components/ImageModule.vue:206-210`

将原来的扁平 params 替换为按功能分组的结构。

- [ ] **步骤 1：替换 params 定义**

当前位置（line 206-210）：
```ts
const params = reactive({
  method: 'full',
  quality: '100',
  filename: '',
})
```

替换为：
```ts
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
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 重构 params 为按功能分组结构"
```

---

### 任务 2：参数区模板——截图/裁剪/灰度化

**文件：** 修改 `frontend/src/components/ImageModule.vue:118-141`

将参数区（`.params-area` 和 `.exec-area`）的硬编码内容替换为动态渲染。

当前模板（lines 118-141）：
```html
<div class="params-area">
  <div class="param-group">
    <label class="param-label">截图方式</label>
    <el-select v-model="params.method" size="small" placeholder="全屏截图">
      <el-option label="全屏截图" value="full" />
      <el-option label="区域截图" value="region" />
    </el-select>
  </div>
  <div class="param-group">
    <label class="param-label">图片质量</label>
    <el-select v-model="params.quality" size="small" placeholder="高 (100%)">
      <el-option label="高 (100%)" value="100" />
      <el-option label="中 (80%)" value="80" />
      <el-option label="低 (50%)" value="50" />
    </el-select>
  </div>
</div>
<div class="exec-area">
  <div class="param-group">
    <label class="param-label">文件名</label>
    <el-input v-model="params.filename" size="small" placeholder="screenshot_01" />
  </div>
  <el-button type="primary" size="small" class="exec-btn">▶ 执行</el-button>
</div>
```

替换为：

```html
<div class="params-area">
  <!-- 截图：无参数 -->
  <template v-if="activeFn === 'screenshot'">
    <div class="param-group">
      <label class="param-label">点击「执行」直接全屏截图</label>
    </div>
  </template>

  <!-- 裁剪 -->
  <template v-if="activeFn === 'crop'">
    <div class="param-row">
      <div class="param-group half">
        <label class="param-label">X</label>
        <el-input-number v-model="params.crop.x" size="small" :min="0" controls-position="right" />
      </div>
      <div class="param-group half">
        <label class="param-label">Y</label>
        <el-input-number v-model="params.crop.y" size="small" :min="0" controls-position="right" />
      </div>
    </div>
    <div class="param-row">
      <div class="param-group half">
        <label class="param-label">宽度</label>
        <el-input-number v-model="params.crop.width" size="small" :min="1" controls-position="right" />
      </div>
      <div class="param-group half">
        <label class="param-label">高度</label>
        <el-input-number v-model="params.crop.height" size="small" :min="1" controls-position="right" />
      </div>
    </div>
  </template>

  <!-- 灰度化 -->
  <template v-if="activeFn === 'grayscale'">
    <div class="param-group">
      <label class="param-label">方法</label>
      <el-select v-model="params.grayscale.method" size="small">
        <el-option label="BGR→GRAY" value="bgr2gray" />
        <el-option label="亮度法" value="luminosity" />
        <el-option label="平均法" value="average" />
        <el-option label="去饱和度" value="desaturation" />
      </el-select>
    </div>
  </template>

  <!-- 阈值化 -->
  <template v-if="activeFn === 'threshold'">
    <div class="param-group">
      <label class="param-label">类型</label>
      <el-select v-model="params.threshold.type" size="small">
        <el-option label="Binary" value="binary" />
        <el-option label="Binary Inv" value="binary_inv" />
        <el-option label="Trunc" value="trunc" />
        <el-option label="ToZero" value="tozero" />
        <el-option label="ToZero Inv" value="tozero_inv" />
      </el-select>
    </div>
    <div class="param-group">
      <label class="param-label">方法</label>
      <el-select v-model="params.threshold.method" size="small">
        <el-option label="固定阈值" value="fixed" />
        <el-option label="Otsu" value="otsu" />
        <el-option label="Triangle" value="triangle" />
      </el-select>
    </div>
    <div class="param-group" v-if="params.threshold.method === 'fixed'">
      <label class="param-label">阈值 {{ params.threshold.threshold_value }}</label>
      <el-slider v-model="params.threshold.threshold_value" :min="0" :max="255" size="small" />
    </div>
    <div class="param-group">
      <label class="param-label">最大值 {{ params.threshold.max_value }}</label>
      <el-slider v-model="params.threshold.max_value" :min="0" :max="255" size="small" />
    </div>
  </template>

  <!-- 二值化 -->
  <template v-if="activeFn === 'binary'">
    <div class="param-group">
      <label class="param-label">方法</label>
      <el-select v-model="params.binary.method" size="small">
        <el-option label="固定阈值" value="fixed" />
        <el-option label="Otsu" value="otsu" />
        <el-option label="自适应均值" value="adaptive_mean" />
        <el-option label="自适应高斯" value="adaptive_gaussian" />
      </el-select>
    </div>
    <div class="param-group" v-if="params.binary.method === 'fixed' || params.binary.method === 'otsu'">
      <label class="param-label">阈值 {{ params.binary.threshold }}</label>
      <el-slider v-model="params.binary.threshold" :min="0" :max="255" size="small" />
    </div>
    <template v-if="params.binary.method === 'adaptive_mean' || params.binary.method === 'adaptive_gaussian'">
      <div class="param-row">
        <div class="param-group half">
          <label class="param-label">块大小</label>
          <el-input-number v-model="params.binary.block_size" size="small" :min="3" :step="2" controls-position="right" />
        </div>
        <div class="param-group half">
          <label class="param-label">C 常数</label>
          <el-input-number v-model="params.binary.c_constant" size="small" controls-position="right" />
        </div>
      </div>
    </template>
    <div class="param-group">
      <el-checkbox v-model="params.binary.invert" size="small">反色</el-checkbox>
    </div>
  </template>

  <!-- 识图（找图） -->
  <template v-if="activeFn === 'recognize'">
    <div class="param-group">
      <label class="param-label">模板来源</label>
      <el-radio-group v-model="params.recognize.template_source" size="small">
        <el-radio-button value="local">本地图片</el-radio-button>
        <el-radio-button value="upload">上传</el-radio-button>
      </el-radio-group>
    </div>
    <div class="param-group" v-if="params.recognize.template_source === 'local'">
      <label class="param-label">模板图片</label>
      <el-select v-model="params.recognize.template_id" size="small" placeholder="选择模板图片">
        <el-option v-for="img in images" :key="img.id" :label="img.name" :value="img.id" />
      </el-select>
    </div>
    <div class="param-group">
      <label class="param-label">相似度 {{ params.recognize.threshold.toFixed(2) }}</label>
      <el-slider v-model="params.recognize.threshold" :min="0" :max="1" :step="0.05" size="small" />
    </div>
    <div class="param-group">
      <label class="param-label">最多匹配</label>
      <el-input-number v-model="params.recognize.max_count" size="small" :min="1" controls-position="right" />
    </div>
    <div class="param-group">
      <label class="param-label">匹配算法</label>
      <el-select v-model="params.recognize.match_method" size="small">
        <el-option label="CCOEFF_NORMED" value="ccoeff_normed" />
        <el-option label="CCORR_NORMED" value="ccorr_normed" />
        <el-option label="SQDIFF_NORMED" value="sqdiff_normed" />
      </el-select>
    </div>
    <div class="param-group">
      <el-collapse accordion>
        <el-collapse-item title="限定搜索区域">
          <div class="param-row">
            <div class="param-group half">
              <label class="param-label">X</label>
              <el-input-number v-model="params.recognize.region_x" size="small" :min="0" controls-position="right" />
            </div>
            <div class="param-group half">
              <label class="param-label">Y</label>
              <el-input-number v-model="params.recognize.region_y" size="small" :min="0" controls-position="right" />
            </div>
          </div>
          <div class="param-row">
            <div class="param-group half">
              <label class="param-label">宽度</label>
              <el-input-number v-model="params.recognize.region_w" size="small" :min="1" controls-position="right" />
            </div>
            <div class="param-group half">
              <label class="param-label">高度</label>
              <el-input-number v-model="params.recognize.region_h" size="small" :min="1" controls-position="right" />
            </div>
          </div>
        </el-collapse-item>
      </el-collapse>
    </div>
  </template>
</div>

<div class="exec-area">
  <div class="param-group">
    <label class="param-label">文件名</label>
    <el-input v-model="currentFilename" size="small" :placeholder="currentFilenamePlaceholder" />
  </div>
  <el-button type="primary" size="small" class="exec-btn">▶ 执行</el-button>
</div>
```

- [ ] **步骤 1：替换 params-area 和 exec-area 模板**

使用上面的模板代码替换 lines 118-141。

- [ ] **步骤 2：添加辅助计算属性**

在 `params` 定义之后（line 210 之后）、`// ---- 图片预览状态 ----`（line 212）之前，添加：

```ts
// 当前功能对应的文件名（exec-area 双向绑定）
const currentFilename = computed({
  get: () => {
    if (activeFn.value === 'screenshot') return ''
    const p = (params as any)[activeFn.value]
    return p?.filename ?? ''
  },
  set: (val: string) => {
    if (activeFn.value === 'screenshot') return
    const p = (params as any)[activeFn.value]
    if (p) p.filename = val
  },
})

// 当前功能对应的文件名 placeholder
const currentFilenamePlaceholder = computed(() => {
  const map: Record<string, string> = {
    screenshot: 'screenshot_01',
    crop: 'crop_01',
    grayscale: 'grayscale_01',
    threshold: 'threshold_01',
    binary: 'binary_01',
    recognize: 'match_01',
  }
  return map[activeFn.value] ?? ''
})
```

需要从 vue 额外 import `computed`（line 149 已有 `computed` 在 import 中，确认一下）。

确认 line 149：
```ts
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
```
`computed` 已导入，无需修改 import。

- [ ] **步骤 3：添加 param-row CSS 样式**

在 style 块末尾（line 984 之前），添加：

```css
/* 参数行（双列布局） */
.param-row {
  display: flex; gap: 8px;
}
.param-group.half {
  flex: 1;
}
```

- [ ] **步骤 4：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 参数区根据功能按钮动态切换控件"
```

---

### 任务 3：验证

- [ ] **步骤 1：检查组播编译**

```bash
cd frontend && npx vue-tsc --noEmit 2>&1 | head -30
```

预期输出：无类型错误（或仅与 pywebview 相关的已知警告）。

- [ ] **步骤 2：检查构建**

```bash
npx vite build 2>&1 | tail -10
```

预期输出：构建成功，无错误。

- [ ] **步骤 3：手动验证**

检查以下功能切换时参数区是否正确渲染：
1. **截图** — 显示提示文字"点击「执行」直接全屏截图"
2. **裁剪** — 显示 X/Y/宽度/高度 四个数字输入框（双列布局）
3. **灰度化** — 显示方法下拉选择器
4. **阈值化** — 显示类型选择、方法选择、阈值滑块（仅 fixed 方法时显示）、最大值滑块
5. **二值化** — 显示方法选择、阈值滑块（fixed/otsu）、块大小/C常数（adaptive）、反色复选框
6. **识图** — 显示模板来源 radio、模板图片下拉、相似度滑块、最多匹配数字输入、匹配算法、限定区域折叠面板
7. **所有功能** — 执行区显示对应的文件名输入框和 placeholder
8. **截图** — 文件名输入框不可编辑（或显示为空）
