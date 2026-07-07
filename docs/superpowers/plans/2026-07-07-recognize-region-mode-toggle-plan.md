# 识图搜索区域新增"右下坐标"模式 — 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 subagent-driven-development（推荐）或 executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 在识图功能"限定搜索区域"中新增一个 checkbox，勾选后将宽度/高度输入切换为右下角坐标 (x₂, y₂) 输入，前端计算 w/h 后调用现有后端 API。

**架构：** 纯前端变更，仅修改 `ImageModule.vue`。在 `params.recognize` 中新增 `regionMode`、`region_x2`、`region_y2` 字段；模板中用 `v-if` 条件渲染两组输入框；`executeFindImage()` 中根据 mode 做坐标转换。

**技术栈：** Vue 3 + TypeScript + Element Plus

---

### 任务 1：添加数据字段与模板切换逻辑

**文件：**
- 修改：`frontend/src/components/ImageModule.vue:363-367`

- [ ] **步骤 1：在 params.recognize 中新增字段**

将：
```ts
recognize: {
  threshold: 0.9,
  regionEnabled: false, region_x: 0, region_y: 0, region_w: 100, region_h: 100,
  filename: ''
},
```

改为：
```ts
recognize: {
  threshold: 0.9,
  regionEnabled: false, region_x: 0, region_y: 0, region_w: 100, region_h: 100,
  region_x2: 100, region_y2: 100,
  regionMode: 'xywh',
  filename: ''
},
```

- [ ] **步骤 2：修改模板 — 添加 checkbox 和条件输入行**

在 `ImageModule.vue` 的折叠面板 `el-collapse-item`（标题"限定搜索区域"）内部，找到当前的 X/Y/宽度/高度 四行（约第 231-252 行），替换为：

```html
<el-collapse-item title="限定搜索区域" name="region">
  <div class="param-row" style="margin-bottom: 6px;">
    <el-checkbox v-model="params.recognize.regionMode"
      true-value="xyxy" false-value="xywh" size="small"
      @change="onRegionModeChange">
      使用右下坐标
    </el-checkbox>
  </div>
  <div class="param-row">
    <div class="param-group half">
      <label class="param-label">{{ params.recognize.regionMode === 'xyxy' ? 'X₁' : 'X' }}</label>
      <el-input-number v-model="params.recognize.region_x" size="small" :min="0" controls-position="right" />
    </div>
    <div class="param-group half">
      <label class="param-label">{{ params.recognize.regionMode === 'xyxy' ? 'Y₁' : 'Y' }}</label>
      <el-input-number v-model="params.recognize.region_y" size="small" :min="0" controls-position="right" />
    </div>
  </div>
  <!-- xywh 模式：宽度 + 高度 -->
  <div v-if="params.recognize.regionMode === 'xywh'" class="param-row">
    <div class="param-group half">
      <label class="param-label">宽度</label>
      <el-input-number v-model="params.recognize.region_w" size="small" :min="1" controls-position="right" />
    </div>
    <div class="param-group half">
      <label class="param-label">高度</label>
      <el-input-number v-model="params.recognize.region_h" size="small" :min="1" controls-position="right" />
    </div>
  </div>
  <!-- xyxy 模式：X₂ + Y₂ -->
  <div v-if="params.recognize.regionMode === 'xyxy'" class="param-row">
    <div class="param-group half">
      <label class="param-label">X₂</label>
      <el-input-number v-model="params.recognize.region_x2" size="small" :min="0" controls-position="right" />
    </div>
    <div class="param-group half">
      <label class="param-label">Y₂</label>
      <el-input-number v-model="params.recognize.region_y2" size="small" :min="0" controls-position="right" />
    </div>
  </div>
</el-collapse-item>
```

- [ ] **步骤 3：添加 onRegionModeChange 方法**

在 `<script>` 中，`recognizeRegionOpen` 定义之后（约第 448 行后），添加：
```ts
function onRegionModeChange(val: string) {
  // 切换到 xyxy 时，用当前 x,y,w,h 初始化 x₂,y₂
  if (val === 'xyxy') {
    params.recognize.region_x2 = params.recognize.region_x + params.recognize.region_w
    params.recognize.region_y2 = params.recognize.region_y + params.recognize.region_h
  }
}
```

- [ ] **步骤 4：修改 executeFindImage — 坐标转换**

找到 `executeFindImage()` 函数（约第 1068 行），找到构建 region 的代码段：
```ts
const p = params.recognize
const region = recognizeRegionOpen.value === 'region'
  ? { x: p.region_x, y: p.region_y, w: p.region_w, h: p.region_h }
  : null
```

替换为：
```ts
const p = params.recognize
let region = null
if (recognizeRegionOpen.value === 'region') {
  if (p.regionMode === 'xyxy') {
    const w = p.region_x2 - p.region_x
    const h = p.region_y2 - p.region_y
    if (w <= 0 || h <= 0) {
      ElMessage.warning('右下坐标必须大于左上坐标')
      return
    }
    region = { x: p.region_x, y: p.region_y, w, h }
  } else {
    region = { x: p.region_x, y: p.region_y, w: p.region_w, h: p.region_h }
  }
}
```

- [ ] **步骤 5：运行类型检查**

运行：
```bash
cd frontend && npx vue-tsc --noEmit
```
预期：无类型错误。

- [ ] **步骤 6：手工验证（开发环境）**

运行前端 dev server，打开识图功能，确认：
1. 未勾选 "使用右下坐标" → 显示 X/Y/宽度/高度，与之前一致
2. 勾选后 → 宽度/高度变为 X₂/Y₂，标签切换
3. 切换模式时 X₁/Y₁ 值保持不变
4. 勾选时 x₂/y₂ 自动根据 x₁ + w / y₁ + h 初始化
5. 执行时 xyxy 模式正确计算 w/h 传给后端

- [ ] **步骤 7：commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 识图搜索区域新增右下坐标模式"
```
