<template>
  <div class="image-module">
    <!-- 左栏：图片列表 -->
    <div class="image-list">
      <div class="list-items-wrapper"
        @dragover.prevent="onDragOver"
        @dragleave.prevent="onDragLeave"
        @drop.prevent="onDrop"
        @wheel="onTableScroll">
        <div v-if="isDragOver" class="drag-overlay">
          <div class="drag-hint">释放以上传图片</div>
        </div>
        <el-table ref="tableRef"
          :data="displayImages"
          size="small"
          style="width: 100%"
          highlight-current-row
          @selection-change="onSelectionChange"
          @current-change="onRowChange"
          @row-contextmenu="showContextMenu"
          empty-text="暂无图片">
          <el-table-column type="selection" width="36" class-name="selection-col" />
          <el-table-column>
            <template #header>
              <div class="table-header-wrap">
                <span>图片列表</span>
                <span class="count">{{ images.length }} 张</span>
                <el-button size="small" class="sort-btn" @click.stop="sortMode = sortMode === 'time' ? 'name' : 'time'">
                  {{ sortMode === 'time' ? '时间 ↓' : '名称 ↑' }}
                </el-button>
                <el-button size="small" class="upload-btn" @click.stop="uploadImages">上传</el-button>
              </div>
            </template>
            <template #default="{ row }">
              <el-tooltip :content="row.name" placement="top" :show-after="300">
                <div class="item-name">{{ row.name }}</div>
              </el-tooltip>
              <div class="item-meta">{{ row.width }}×{{ row.height }} · {{ row.time }}</div>
            </template>
          </el-table-column>
        </el-table>
      </div>

        <!-- 批量操作栏 -->
        <transition name="batch-slide">
          <div v-if="batchVisible" class="batch-bar">
            <div class="batch-label">已选 {{ selectedIds.size }} 张</div>
            <div class="batch-buttons">
              <el-button size="small" @click="batchDownload">下载</el-button>
              <el-button size="small" @click="batchSendToDevice">发送到设备</el-button>
              <el-button size="small" type="danger" @click="batchDelete">删除</el-button>
            </div>
          </div>
        </transition>
      </div>

    <!-- 中栏：图片预览 -->
    <div class="image-preview">
      <div v-if="!selectedImage" class="preview-placeholder">
        <div class="preview-icon">🖼️</div>
        <div class="preview-name">选择一张图片</div>
      </div>
      <div v-else ref="previewContainerRef" class="preview-container" @wheel.prevent="onWheel">
        <img ref="previewImgRef" :src="selectedImage.dataUrl"
          :style="imgStyle"
          @mousedown="onMouseDown"
          @mousemove="onMouseMove"
          @mouseup="onMouseUp"
          @mouseleave="onMouseLeave"
          @dblclick="resetView"
          draggable="false"
        />
        <canvas v-if="isPreviewActive && selectedImage"
          v-show="!showOriginal"
          ref="binaryPreviewCanvasRef"
          class="binary-preview"
          :style="imgStyle" />
        <canvas v-show="magnifierEnabled && mouseOnImage"
          ref="magnifierCanvasRef"
          :width="MAGNIFIER_SIZE"
          :height="MAGNIFIER_SIZE + 24"
          style="position: fixed; pointer-events: none; z-index: 1000;
            border: 2px solid rgba(255,255,255,0.8);
            border-radius: 4px; box-shadow: 0 2px 12px rgba(0,0,0,0.3);" />
        <canvas v-if="(activeFn === 'crop' || activeFn === 'ocr') && selectedImage"
          ref="cropCanvasRef"
          class="crop-overlay"
          @mousedown="onCropMouseDown"
          @mousemove="onCropMouseMove"
          @mouseup="onCropMouseUp"
          @mouseleave="onCropMouseLeave"
        />
        <canvas v-if="activeFn === 'ocr' && ocrHasBounds"
          ref="ocrResultCanvasRef"
          class="crop-overlay"
          style="pointer-events: none;" />
        <div class="info-bar" v-if="selectedImage">
          <label class="magnifier-toggle">
            <el-checkbox v-model="magnifierEnabled" size="small" /> 放大镜
          </label>
          <button v-if="isPreviewActive"
            class="zoom-btn original-toggle"
            title="按住查看原图"
            @mousedown="onShowOriginalDown"
            @mouseup="showOriginal = false"
            @mouseleave="showOriginal = false">原图</button>
          <span class="size-info">
            原图 {{ selectedImage.width }}×{{ selectedImage.height }}
            <span v-if="zoomLevel !== 1" class="scaled-size">
              缩放 {{ Math.round(selectedImage.width * zoomLevel) }}×{{ Math.round(selectedImage.height * zoomLevel) }}
            </span>
          </span>
          <span class="zoom-controls">
            <button class="zoom-btn" @click="zoomOut" :disabled="zoomLevel <= MIN_ZOOM">−</button>
            <span class="zoom-label">{{ Math.round(zoomLevel * 100) }}%</span>
            <button class="zoom-btn" @click="zoomIn" :disabled="zoomLevel >= MAX_ZOOM">+</button>
            <button class="zoom-btn fit-btn" @click="resetView" title="适应窗口">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/>
              </svg>
            </button>
          </span>
        </div>
      </div>
    </div>

    <!-- 右栏：功能栏（可折叠） -->
    <div class="function-panel">
      <!-- 固定切换条 -->
      <div class="toggle-bar" @click="panelCollapsed = !panelCollapsed" title="切换功能面板">
        <span>{{ panelCollapsed ? '▶' : '◀' }}</span>
      </div>
      <!-- 内容面板 -->
      <div :class="['content-panel', { collapsed: panelCollapsed }]">
        <div class="panel-body">
          <div class="panel-header">功能</div>
          <div class="function-buttons">
            <button v-for="fn in functions" :key="fn.key"
              :class="['fn-btn', { active: activeFn === fn.key }]"
              @click="activeFn = fn.key">
              {{ fn.icon }} {{ fn.label }}
            </button>
          </div>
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
              <div class="param-row" style="padding: 4px 0;">
                <el-checkbox v-model="params.crop.appendCoords" size="small">
                  文件名拼接坐标
                </el-checkbox>
              </div>
            </template>

            <!-- OCR 识别 -->
            <template v-if="activeFn === 'ocr'">
              <div class="param-row" style="padding: 4px 0;">
                <el-checkbox v-model="params.ocr.regionEnabled" size="small">
                  限定识别区域
                </el-checkbox>
              </div>
              <template v-if="params.ocr.regionEnabled">
                <div class="param-row">
                  <div class="param-group half">
                    <label class="param-label">X</label>
                    <el-input-number v-model="params.ocr.x" size="small" :min="0" controls-position="right" />
                  </div>
                  <div class="param-group half">
                    <label class="param-label">Y</label>
                    <el-input-number v-model="params.ocr.y" size="small" :min="0" controls-position="right" />
                  </div>
                </div>
                <div class="param-row">
                  <div class="param-group half">
                    <label class="param-label">宽度</label>
                    <el-input-number v-model="params.ocr.width" size="small" :min="1" controls-position="right" />
                  </div>
                  <div class="param-group half">
                    <label class="param-label">高度</label>
                    <el-input-number v-model="params.ocr.height" size="small" :min="1" controls-position="right" />
                  </div>
                </div>
              </template>
              <!-- OCR 结果 -->
              <div v-if="ocrResults.length > 0" class="recognize-results">
                <div class="results-header">OCR 结果</div>
                <div v-for="dr in ocrResults" :key="dr.device_id" class="device-result">
                  <div class="device-label">{{ dr.device_id.slice(0, 8) }}</div>
                  <div v-if="dr.error" class="result-error">{{ dr.error }}</div>
                  <div v-else-if="dr.texts.length === 0" class="result-empty">未识别到文字</div>
                  <div v-else>
                    <div v-for="(t, i) in dr.texts" :key="i" class="match-item">
                      <span class="match-idx">{{ i + 1 }}</span>
                      <span class="match-coords" style="flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ t.text }}</span>
                      <span class="match-sim">{{ t.confidence ?? '' }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </template>

            <!-- 灰度化 -->
            <template v-if="activeFn === 'grayscale'">
              <div class="param-group">
                <label class="param-label">点击「执行」直接灰度化当前图片</label>
              </div>
            </template>

            <!-- 阈值化 images.threshold(img, threshold, maxVal[, type]) -->
            <template v-if="activeFn === 'threshold'">
              <div class="param-group">
                <label class="param-label">类型</label>
                <el-select v-model="params.threshold.type" size="small">
                  <el-option label="Binary" value="binary" />
                  <el-option label="Binary Inv" value="binary_inv" />
                  <el-option label="Trunc" value="trunc" />
                  <el-option label="ToZero" value="tozero" />
                  <el-option label="ToZero Inv" value="tozero_inv" />
                  <el-option label="Otsu" value="otsu" />
                  <el-option label="Triangle" value="triangle" />
                </el-select>
              </div>
              <div class="param-group">
                <label class="param-label">阈值 {{ params.threshold.threshold_value }}</label>
                <el-slider v-model="params.threshold.threshold_value" :min="0" :max="255" size="small" />
              </div>
              <div class="param-group">
                <label class="param-label">最大值 {{ params.threshold.max_value }}</label>
                <el-slider v-model="params.threshold.max_value" :min="0" :max="255" size="small" />
              </div>
            </template>

            <!-- 自适应阈值化 images.adaptiveThreshold(img, maxValue, adaptiveMethod, thresholdType, blockSize, C) -->
            <template v-if="activeFn === 'adaptive'">
              <div class="param-group">
                <label class="param-label">自适应方法</label>
                <el-select v-model="params.adaptive.adaptive_method" size="small">
                  <el-option label="均值 (MEAN_C)" value="mean_c" />
                  <el-option label="高斯 (GAUSSIAN_C)" value="gaussian_c" />
                </el-select>
              </div>
              <div class="param-group">
                <label class="param-label">阈值类型</label>
                <el-select v-model="params.adaptive.threshold_type" size="small">
                  <el-option label="Binary" value="binary" />
                  <el-option label="Binary Inv" value="binary_inv" />
                </el-select>
              </div>
              <div class="param-group">
                <label class="param-label">最大值 {{ params.adaptive.max_value }}</label>
                <el-slider v-model="params.adaptive.max_value" :min="0" :max="255" size="small" />
              </div>
              <div class="param-row">
                <div class="param-group half">
                  <label class="param-label">块大小</label>
                  <el-input-number v-model="params.adaptive.block_size" size="small" :min="3" :max="101" :step="2" controls-position="right" />
                </div>
                <div class="param-group half">
                  <label class="param-label">C 常数</label>
                  <el-input-number v-model="params.adaptive.c_constant" size="small" controls-position="right" />
                </div>
              </div>
            </template>

            <!-- 二值化 images.inRange(img, lowerBound, upperBound) -->
            <template v-if="activeFn === 'binary'">
              <div class="param-group">
                <label class="param-label">颜色下界</label>
                <div class="color-input-row">
                  <el-color-picker v-model="params.binary.lower" size="small" />
                  <el-button size="small" @click="startPickColor('lower')">吸取下界</el-button>
                </div>
              </div>
              <div class="param-group">
                <label class="param-label">颜色上界</label>
                <div class="color-input-row">
                  <el-color-picker v-model="params.binary.upper" size="small" />
                  <el-button size="small" @click="startPickColor('upper')">吸取上界</el-button>
                </div>
              </div>
              <div v-if="params.binary.pickTarget" class="param-group">
                <label class="param-label">点击图片吸取{{ params.binary.pickTarget === 'lower' ? '下界' : '上界' }}颜色...</label>
              </div>
              <div class="param-group">
                <label class="param-label">说明：颜色范围内变白，范围外变黑</label>
              </div>
            </template>

            <!-- 色差二值化 images.interval(img, color, interval) -->
            <template v-if="activeFn === 'interval'">
              <div class="param-group">
                <label class="param-label">中心颜色</label>
                <div class="color-input-row">
                  <el-color-picker v-model="params.interval.color" size="small" />
                  <el-button size="small" @click="startPickColor('color')">吸取中心色</el-button>
                </div>
              </div>
              <div class="param-row">
                <div class="param-group" style="flex: 1;">
                  <label class="param-label">容差 {{ params.interval.interval_value }}</label>
                  <el-slider v-model="params.interval.interval_value" :min="0" :max="255" size="small" />
                </div>
                <div class="param-group" style="width: 110px;">
                  <label class="param-label">精确值</label>
                  <el-input-number v-model="params.interval.interval_value" :min="0" :max="255" :precision="0" size="small" controls-position="right" />
                </div>
              </div>
              <div v-if="params.interval.pickTarget" class="param-group">
                <label class="param-label">点击图片吸取中心色...</label>
              </div>
              <div class="param-group">
                <label class="param-label">说明：以中心颜色 ± 容差的范围变白，其余变黑</label>
              </div>
            </template>

            <!-- 识图 images.findImage(img, template[, options]) -->
            <template v-if="activeFn === 'recognize'">
              <div class="param-group">
                <label class="param-label">相似度 {{ params.recognize.threshold.toFixed(2) }}</label>
                <el-slider v-model="params.recognize.threshold" :min="0" :max="1" :step="0.05" size="small" />
              </div>
              <div class="param-group">
                <label class="param-label">缩放入参</label>
                <el-radio-group v-model="params.recognize.scaleTarget" size="small"
                  :disabled="params.recognize.scale === 100">
                  <el-radio value="template">模板图</el-radio>
                  <el-radio value="screen">屏幕截图</el-radio>
                </el-radio-group>
              </div>
              <div class="param-group">
                <label class="param-label">缩放比例 {{ params.recognize.scale }}%</label>
                <el-slider v-model="params.recognize.scale" :min="1" :max="100" :step="1" size="small" />
              </div>
              <div class="param-group">
                <el-collapse accordion v-model="recognizeRegionOpen">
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
                </el-collapse>
              </div>
              <!-- 识图结果 -->
              <div v-if="recognizeResults.length > 0" class="recognize-results">
                <div class="results-header">识图结果</div>
                <div v-for="dr in recognizeResults" :key="dr.device_id" class="device-result">
                  <div class="device-label">{{ dr.device_id.slice(0, 8) }}</div>
                  <div v-if="dr.error" class="result-error">{{ dr.error }}</div>
                  <div v-else-if="dr.matches.length === 0" class="result-empty">未找到匹配</div>
                  <div v-else>
                    <div v-for="(m, i) in dr.matches" :key="i"
                      class="match-item">
                      <span class="match-idx">{{ i + 1 }}</span>
                      <span class="match-coords">({{ m.x }}, {{ m.y }})</span>
                      <span class="match-sim">{{ m.similarity.toFixed(4) }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </template>
            <!-- 取色 -->
            <template v-if="activeFn === 'color-picker'">
              <div v-if="!selectedImage" class="param-group">
                <label class="param-label">请先选择一张图片</label>
              </div>
              <div v-else class="color-picker-panel">
                <div class="color-picker-toolbar" style="display: flex; gap: 6px;">
                  <el-button size="small" @click="clearSamples">清空全部</el-button>
                  <el-button size="small" @click="copyAllSamples">复制全部</el-button>
                </div>
                <div class="color-picker-list" ref="sampleListRef"
                  style="margin-top: 8px; max-height: 300px; overflow-y: auto; user-select: text; font-size: 11px; font-family: Consolas, monospace;">
                  <div v-for="s in samples" :key="s.id" class="sample-item"
                    style="display: flex; align-items: center; gap: 6px; padding: 2px 0;">
                    <span class="sample-swatch"
                      :style="{ display: 'inline-block', width: '12px', height: '12px', background: s.hex, border: '1px solid rgba(0,0,0,0.15)', borderRadius: '2px', userSelect: 'none' }"></span>
                    <span>({{ s.x }}, {{ s.y }})&nbsp;&nbsp;{{ s.hex }}&nbsp;&nbsp;{{ s.intValue }}</span>
                  </div>
                  <div v-if="samples.length === 0" class="sample-empty">
                    <label class="param-label" style="margin-top: 16px;">点击图片完成取色</label>
                  </div>
                </div>
              </div>
            </template>
          </div>
          <div v-if="activeFn !== 'color-picker'" class="exec-area">
            <div v-if="activeFn !== 'screenshot'" class="param-group">
              <label class="param-label">文件名</label>
              <el-input v-model="currentFilename" size="small" :placeholder="currentFilenamePlaceholder" />
            </div>
            <el-button type="primary" size="small" class="exec-btn" @click="executeByFunction">▶ 执行</el-button>
          </div>
        </div>
      </div>
    </div>
    <!-- 右键菜单 -->
    <teleport to="body">
      <div v-if="contextMenu.visible" class="context-menu"
        :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
        @click.stop @contextmenu.prevent>
        <div class="context-menu-item" @click="ctxDownload">
          <el-icon><Download /></el-icon>
          <span>下载</span>
        </div>
        <div class="context-menu-item" @click="ctxSendToDevice">
          <el-icon><Promotion /></el-icon>
          <span>发送到设备</span>
        </div>
        <div class="context-menu-item" @click="ctxRename">
          <el-icon><Edit /></el-icon>
          <span>重命名</span>
        </div>
        <div class="context-menu-divider" />
        <div class="context-menu-item danger" @click="ctxDelete">
          <el-icon><Delete /></el-icon>
          <span>删除</span>
        </div>
      </div>
    </teleport>
    <!-- 遮罩层：点击关闭菜单 -->
    <div v-if="contextMenu.visible" class="context-menu-mask" @click="closeContextMenu" />
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount, nextTick, h } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useDevices } from '@/composables/useDevices'
import { parseHex, applyInRangeToPixelData, intervalToRange, type RGB } from '@/utils/imageRange'
import { applyThresholdToPixelData, applyAdaptiveThresholdToPixelData, computeAdaptiveMeans, toGray,
  type ThresholdType, type AdaptiveMethod, type AdaptiveThresholdType } from '@/utils/imageThreshold'
import { Download, Edit, Delete, Promotion } from '@element-plus/icons-vue'
const { selectedIds: deviceSelectedIds } = useDevices()

// 实时预览类功能（画布 overlay + 原图切换按钮 + 空格快捷键共用同一判定）
const isPreviewFn = (fn: string) => fn === 'binary' || fn === 'interval' || fn === 'threshold' || fn === 'adaptive'

interface ImageItem {
  id: string
  name: string
  time: string
  width: number
  height: number
  dataUrl: string
}

const panelCollapsed = ref(false)
const sortMode = ref<'time' | 'name'>('time')

const displayImages = computed(() => {
  const sorted = [...images]
  if (sortMode.value === 'name') {
    sorted.sort((a, b) => a.name.localeCompare(b.name))
  }
  return sorted
})
// ---- 批量操作状态 ----
const selectedIds = reactive(new Set<string>())
const tableRef = ref()
const onSelectionChange = (rows: ImageItem[]) => {
  selectedIds.clear()
  rows.forEach(r => selectedIds.add(r.id))
}
const onRowChange = (row: ImageItem | null) => {
  if (row) selectedId.value = row.id
}

const batchVisible = computed(() => selectedIds.size > 0)

const selectedId = ref('1')
const activeFn = ref('screenshot')
const isPreviewActive = computed(() => isPreviewFn(activeFn.value))

const images = reactive<ImageItem[]>([
  { id: '1', name: 'screenshot_01.png', time: '今天 14:30', width: 1920, height: 1080, dataUrl: '' },
  { id: '2', name: 'screenshot_02.png', time: '今天 14:28', width: 1920, height: 1080, dataUrl: '' },
  { id: '3', name: 'screenshot_03.png', time: '昨天 09:15', width: 1280, height: 720, dataUrl: '' },
])

const functions = [
  { key: 'screenshot', label: '截图', icon: '📸' },
  { key: 'crop', label: '裁剪', icon: '✂️' },
  { key: 'grayscale', label: '灰度化', icon: '⚫' },
  { key: 'threshold', label: '阈值化', icon: '⬛' },
  { key: 'adaptive', label: '自适应阈值化', icon: '🔲' },
  { key: 'binary', label: '二值化', icon: '▣' },
  { key: 'interval', label: '色差二值化', icon: '🎯' },
  { key: 'recognize', label: '识图', icon: '👁️' },
  { key: 'ocr', label: 'OCR识别', icon: '🔤' },
  { key: 'color-picker', label: '取色', icon: '🎨' },
]

const params = reactive({
  crop: { x: 0, y: 0, width: 100, height: 100, filename: '', appendCoords: true },
  ocr: { x: 0, y: 0, width: 100, height: 100, regionEnabled: false },
  grayscale: { filename: '' },
  threshold: { type: 'binary' as ThresholdType, threshold_value: 128, max_value: 255, filename: '' },
  adaptive: { adaptive_method: 'mean_c' as AdaptiveMethod, threshold_type: 'binary' as AdaptiveThresholdType,
    max_value: 255, block_size: 11, c_constant: 2, filename: '' },
  binary: { lower: '#000000', upper: '#ffffff', pickTarget: null as 'lower' | 'upper' | null, filename: '' },
  interval: { color: '#888888', interval_value: 16, pickTarget: null as 'color' | null, filename: '' },
  recognize: {
    threshold: 0.9,
    regionEnabled: false, region_x: 0, region_y: 0, region_w: 100, region_h: 100,
    region_x2: 100, region_y2: 100,
    regionMode: 'xywh',
    scale: 100,
    scaleTarget: 'template',
    filename: ''
  },
  colorPicker: { filename: '' },
})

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
    if (p) {
      p.filename = val
      filenameCustomized.value = true
    }
  },
})

// 当前功能对应的文件名 placeholder（仅截图功能显示默认示例）
const currentFilenamePlaceholder = computed(() => {
  if (activeFn.value === 'screenshot') return ''
  const p = (params as any)[activeFn.value]
  return p?.filename || ''
})

// 根据当前功能和参数自动生成建议文件名
function updateSuggestedFilename() {
  if (filenameCustomized.value) return
  const fn = activeFn.value
  if (fn === 'crop' && selectedImage.value) {
    if (params.crop.width > 0 && params.crop.height > 0) {
      const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
      params.crop.filename = `${base}_crop.png`
    }
  } else if (fn === 'grayscale' && selectedImage.value) {
    const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
    params.grayscale.filename = `${base}_gray.png`
  } else if (fn === 'threshold' && selectedImage.value) {
    const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
    params.threshold.filename = `${base}_threshold.png`
  } else if (fn === 'adaptive' && selectedImage.value) {
    const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
    params.adaptive.filename = `${base}_adaptive.png`
  } else if (fn === 'binary' && selectedImage.value) {
    const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
    params.binary.filename = `${base}_binary.png`
  } else if (fn === 'interval' && selectedImage.value) {
    const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
    params.interval.filename = `${base}_interval.png`
  } else if (fn === 'color-picker' && selectedImage.value) {
    // 取色不需要生成文件名
  }
}

// ---- 图片预览状态 ----
const selectedImage = ref<ImageItem | null>(null)
const MIN_ZOOM = 0.2
const MAX_ZOOM = 10.0

const MAGNIFIER_SIZE = 190
const MAGNIFIER_ZOOM = 10
const MAGNIFIER_OFFSET = 20

const ZOOM_STEP = 1.15

const zoomLevel = ref(1)
const centerOffset = ref({ x: 0, y: 0 })
const panOffset = ref({ x: 0, y: 0 })
const magnifierEnabled = ref(true)
const showOriginal = ref(false)
const mouseOnImage = ref(false)
const cursorPixel = ref({ x: 0, y: 0 })
const cursorColor = ref('#000000')
const magnifierCanvasRef = ref<HTMLCanvasElement | null>(null)
const binaryPreviewCanvasRef = ref<HTMLCanvasElement | null>(null)
const lastMousePos = ref({ x: 0, y: 0 })
const isDragging = ref(false)
const dragStartPos = ref({ x: 0, y: 0 })
const dragStartPan = ref({ x: 0, y: 0 })

// ---- 裁剪覆盖层状态 ----
const cropCanvasRef = ref<HTMLCanvasElement | null>(null)
const isCropping = ref(false)
const cropStart = ref({ x: 0, y: 0 })

// 圈选目标参数：裁剪/OCR 共用同一套 overlay 交互
const regionParams = computed(() => activeFn.value === 'crop' ? params.crop : params.ocr)

// 文件名是否曾被用户手动编辑
const filenameCustomized = ref(false)

// 识图搜索区域折叠状态（空 = 折叠）
const recognizeRegionOpen = ref('')

function onRegionModeChange(val: string) {
  // 切换到 xyxy 时，用当前 x,y,w,h 初始化 x₂,y₂
  if (val === 'xyxy') {
    params.recognize.region_x2 = params.recognize.region_x + params.recognize.region_w
    params.recognize.region_y2 = params.recognize.region_y + params.recognize.region_h
  } else {
    // xyxy → xywh 时，从 x₂,y₂ 反推 w/h
    const w = params.recognize.region_x2 - params.recognize.region_x
    const h = params.recognize.region_y2 - params.recognize.region_y
    if (w > 0) params.recognize.region_w = w
    if (h > 0) params.recognize.region_h = h
  }
}

// 识图结果
interface DeviceMatchResult {
  device_id: string
  matches: { x: number; y: number; similarity: number }[]
  error?: string | null
}
const recognizeResults = ref<DeviceMatchResult[]>([])

// OCR 结果
interface DeviceOcrResult {
  device_id: string
  texts: Array<{
    text: string
    confidence: number | null
    bounds: { left: number; top: number; right: number; bottom: number } | null
  }>
  error: string | null
}

const ocrResults = ref<DeviceOcrResult[]>([])
const ocrResultCanvasRef = ref<HTMLCanvasElement | null>(null)
const ocrHasBounds = computed(() =>
  ocrResults.value.some(dr => dr.texts.some(t => t.bounds !== null))
)

interface ColorSample {
  id: number
  x: number
  y: number
  hex: string
  intValue: number
  rgb: [number, number, number]
}
const samples = reactive<ColorSample[]>([])
let sampleIdCounter = 1
const sampleListRef = ref<HTMLElement | null>(null)

// 读取源图某像素，越界返回 null；hex 统一小写，需要大写时由调用方转换
function readPixel(x: number, y: number): { r: number; g: number; b: number; hex: string } | null {
  if (!sourceCanvas) return null
  if (x < 0 || y < 0 || x >= sourceCanvas.width || y >= sourceCanvas.height) return null
  const ctx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
  const [r, g, b] = ctx.getImageData(x, y, 1, 1).data
  const hex = `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`.toLowerCase()
  return { r, g, b, hex }
}

function createSample() {
  if (!mouseOnImage.value || !sourceCanvas) return
  const { x, y } = cursorPixel.value
  const px = readPixel(x, y)
  if (!px) return
  samples.push({
    id: sampleIdCounter++, x, y,
    hex: px.hex.toUpperCase(),
    intValue: (px.r << 16) | (px.g << 8) | px.b,
    rgb: [px.r, px.g, px.b],
  })
}

// ---- 二值化/色差二值化吸取颜色 ----
function startPickColor(target: 'lower' | 'upper' | 'color') {
  if (!selectedImage.value) { ElMessage.warning('请先选择一张图片'); return }
  if (activeFn.value === 'binary') {
    if (target === 'color') return
    params.binary.pickTarget = target
  } else if (activeFn.value === 'interval') {
    params.interval.pickTarget = 'color'
  }
}

function pickColorToParams() {
  if (!mouseOnImage.value || !sourceCanvas) return
  const px = readPixel(cursorPixel.value.x, cursorPixel.value.y)
  if (!px) return
  let targetLabel = ''
  if (activeFn.value === 'binary') {
    const t = params.binary.pickTarget
    if (t === 'lower') params.binary.lower = px.hex
    else if (t === 'upper') params.binary.upper = px.hex
    params.binary.pickTarget = null
    targetLabel = t === 'lower' ? '下界' : '上界'
  } else if (activeFn.value === 'interval') {
    params.interval.color = px.hex
    params.interval.pickTarget = null
    targetLabel = '中心色'
  }
  ElMessage.success(`已吸取${targetLabel}颜色: ${px.hex}`)
}

function clearSamples() {
  samples.length = 0
}
async function copyAllSamples() {
  const text = samples.map(s => `(${s.x}, ${s.y})  ${s.hex}  ${s.intValue}`).join('\n')
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制全部取色记录')
  } catch {
    ElMessage.error('复制失败')
  }
}

let sourceCanvas: HTMLCanvasElement | null = null

const previewContainerRef = ref<HTMLElement | null>(null)
const previewImgRef = ref<HTMLElement | null>(null)

// 自适应缩放值
const fitZoomValue = computed(() => {
  if (!previewContainerRef.value || !selectedImage.value) return 0
  const rect = previewContainerRef.value.getBoundingClientRect()
  return Math.min(rect.width / selectedImage.value.width, rect.height / selectedImage.value.height) * 0.9
})

// 图片变换样式（transform-origin: 0 0）
const imgStyle = computed(() => ({
  transform: `translate(${centerOffset.value.x + panOffset.value.x}px, ${centerOffset.value.y + panOffset.value.y}px) scale(${zoomLevel.value})`,
  cursor: isDragging.value ? 'grabbing' : 'grab',
}))

// ---- 生成占位图 ----
function generatePlaceholder(name: string, w: number, h: number): string {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')!
  // 背景
  ctx.fillStyle = '#f0f0f0'
  ctx.fillRect(0, 0, w, h)
  // 边框
  ctx.strokeStyle = '#ddd'
  ctx.lineWidth = 2
  ctx.strokeRect(1, 1, w - 2, h - 2)
  // 文字 — 手动分行（Canvas fillText 不支持 \n）
  const fontSize = Math.min(w, h) * 0.07
  ctx.font = `bold ${fontSize}px sans-serif`
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = '#999'
  const lines = [name, `${w}×${h}`]
  const lineHeight = fontSize * 1.4
  lines.forEach((line, i) => {
    ctx.fillText(line, w / 2, h / 2 - lineHeight / 2 + i * lineHeight)
  })
  return canvas.toDataURL()
}

function buildSourceCanvas(img: ImageItem) {
  const image = new Image()
  image.onload = () => {
    sourceCanvas = document.createElement('canvas')
    sourceCanvas.width = image.width
    sourceCanvas.height = image.height
    const ctx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
    ctx.drawImage(image, 0, 0)
    if (isPreviewFn(activeFn.value)) {
      adaptiveStatsCache = null  // 源图变化，统计缓存失效
      applyPreview()
    }
  }
  image.src = img.dataUrl
}

// ---- 缩放计算 ----
function calcCenterOffset(zoom: number): { x: number; y: number } {
  if (!previewContainerRef.value || !selectedImage.value) return { x: 0, y: 0 }
  const rect = previewContainerRef.value.getBoundingClientRect()
  return {
    x: (rect.width - selectedImage.value.width * zoom) / 2,
    y: (rect.height - selectedImage.value.height * zoom) / 2,
  }
}

function resetView() {
  const fit = fitZoomValue.value
  if (fit > 0) {
    zoomLevel.value = fit
    panOffset.value = { x: 0, y: 0 }
    centerOffset.value = calcCenterOffset(fit)
  }
}

// ---- 放大镜 ----
function tryShowMagnifier(clientX: number, clientY: number) {
  if (!magnifierEnabled.value || !selectedImage.value || !sourceCanvas) {
    mouseOnImage.value = false
    return
  }
  const rect = previewContainerRef.value!.getBoundingClientRect()
  const mx = clientX - rect.left
  const my = clientY - rect.top
  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  const px = Math.round((mx - tx) / zoomLevel.value)
  const py = Math.round((my - ty) / zoomLevel.value)

  if (px >= 0 && px < selectedImage.value.width && py >= 0 && py < selectedImage.value.height) {
    cursorPixel.value = { x: px, y: py }
    mouseOnImage.value = true

    const srcCtx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
    const [r, g, b] = srcCtx.getImageData(px, py, 1, 1).data
    cursorColor.value = `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`.toUpperCase()

    const canvas = magnifierCanvasRef.value!
    canvas.style.left = `${clientX + MAGNIFIER_OFFSET}px`
    canvas.style.top = `${clientY + MAGNIFIER_OFFSET}px`

    drawMagnifier(px, py)
  } else {
    mouseOnImage.value = false
  }
}

// ---- 事件处理 ----
function onWheel(e: WheelEvent) {
  if (!selectedImage.value) return
  const factor = e.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP
  const newZoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoomLevel.value * factor))
  if (newZoom === zoomLevel.value) return

  const rect = previewContainerRef.value!.getBoundingClientRect()
  const mx = e.clientX - rect.left
  const my = e.clientY - rect.top

  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  const pixelX = (mx - tx) / zoomLevel.value
  const pixelY = (my - ty) / zoomLevel.value

  zoomLevel.value = newZoom
  centerOffset.value = calcCenterOffset(newZoom)

  const newTx = centerOffset.value.x + panOffset.value.x
  const newTy = centerOffset.value.y + panOffset.value.y
  panOffset.value = {
    x: panOffset.value.x + (mx - pixelX * newZoom - newTx),
    y: panOffset.value.y + (my - pixelY * newZoom - newTy),
  }
}

function onMouseDown(e: MouseEvent) {
  if (e.button !== 0) return
  // 取色模式不启动拖拽
  if (activeFn.value === 'color-picker') return
  // 二值化/色差二值化吸取模式不启动拖拽
  if ((activeFn.value === 'binary' && params.binary.pickTarget)
    || (activeFn.value === 'interval' && params.interval.pickTarget)) return
  isDragging.value = true
  dragStartPos.value = { x: e.clientX, y: e.clientY }
  dragStartPan.value = { ...panOffset.value }
}

function onMouseMove(e: MouseEvent) {
  // 记录光标位置
  lastMousePos.value = { x: e.clientX, y: e.clientY }

  // 拖拽逻辑
  if (isDragging.value) {
    panOffset.value = {
      x: dragStartPan.value.x + (e.clientX - dragStartPos.value.x),
      y: dragStartPan.value.y + (e.clientY - dragStartPos.value.y),
    }
    return
  }

  // 放大镜追踪
  tryShowMagnifier(e.clientX, e.clientY)
}

function onMouseUp() {
  isDragging.value = false
  // 取色模式：鼠标抬起时采样
  if (activeFn.value === 'color-picker' && mouseOnImage.value) {
    createSample()
  } else if (mouseOnImage.value && (
    (activeFn.value === 'binary' && params.binary.pickTarget)
    || (activeFn.value === 'interval' && params.interval.pickTarget))) {
    pickColorToParams()
  }
}

function zoomIn() {
  const newZoom = Math.min(MAX_ZOOM, zoomLevel.value + 0.15)
  applyZoomFromCenter(newZoom)
}

function zoomOut() {
  const newZoom = Math.max(MIN_ZOOM, zoomLevel.value - 0.15)
  applyZoomFromCenter(newZoom)
}

function applyZoomFromCenter(newZoom: number) {
  if (!selectedImage.value || newZoom === zoomLevel.value) return
  const container = previewContainerRef.value!
  const mx = container.clientWidth / 2
  const my = container.clientHeight / 2

  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  const pixelX = (mx - tx) / zoomLevel.value
  const pixelY = (my - ty) / zoomLevel.value

  zoomLevel.value = newZoom
  centerOffset.value = calcCenterOffset(newZoom)

  const newTx = centerOffset.value.x + panOffset.value.x
  const newTy = centerOffset.value.y + panOffset.value.y
  panOffset.value = {
    x: panOffset.value.x + (mx - pixelX * newZoom - newTx),
    y: panOffset.value.y + (my - pixelY * newZoom - newTy),
  }
}

function drawMagnifier(px: number, py: number) {
  const canvas = magnifierCanvasRef.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')!
  const halfSource = Math.floor(MAGNIFIER_SIZE / (2 * MAGNIFIER_ZOOM))

  ctx.clearRect(0, 0, canvas.width, canvas.height)

  // 1. 绘制放大像素
  const srcX = px - halfSource
  const srcY = py - halfSource
  ctx.imageSmoothingEnabled = false
  ctx.drawImage(
    sourceCanvas!,
    srcX, srcY, halfSource * 2 + 1, halfSource * 2 + 1,
    0, 0, MAGNIFIER_SIZE, MAGNIFIER_SIZE
  )

  // 2. 像素网格
  ctx.strokeStyle = 'rgba(128, 128, 128, 0.3)'
  ctx.lineWidth = 1
  for (let i = 0; i <= MAGNIFIER_SIZE; i += MAGNIFIER_ZOOM) {
    ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, MAGNIFIER_SIZE); ctx.stroke()
    ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(MAGNIFIER_SIZE, i); ctx.stroke()
  }

  // 3. 红色十字准星
  const cx = MAGNIFIER_SIZE / 2
  const cy = MAGNIFIER_SIZE / 2
  ctx.strokeStyle = 'rgba(255, 50, 50, 0.8)'
  ctx.lineWidth = 2
  ctx.beginPath(); ctx.moveTo(cx, 0); ctx.lineTo(cx, MAGNIFIER_SIZE); ctx.stroke()
  ctx.beginPath(); ctx.moveTo(0, cy); ctx.lineTo(MAGNIFIER_SIZE, cy); ctx.stroke()

  // 4. 内发光白边
  ctx.strokeStyle = 'rgba(255,255,255,0.5)'
  ctx.lineWidth = 1
  ctx.strokeRect(0, 0, MAGNIFIER_SIZE, MAGNIFIER_SIZE)

  // 5. 底部信息栏
  const infoY = MAGNIFIER_SIZE
  ctx.fillStyle = 'rgba(0,0,0,0.8)'
  ctx.fillRect(0, infoY, MAGNIFIER_SIZE, 24)

  ctx.font = '10px Consolas, monospace'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = 'white'
  ctx.fillText(`(${px}, ${py})`, 4, infoY + 12)

  // 色块
  ctx.fillStyle = cursorColor.value
  ctx.fillRect(MAGNIFIER_SIZE - 62, infoY + 4, 16, 16)
  ctx.strokeStyle = 'rgba(255,255,255,0.5)'
  ctx.lineWidth = 1
  ctx.strokeRect(MAGNIFIER_SIZE - 62, infoY + 4, 16, 16)

  ctx.fillStyle = 'white'
  ctx.fillText(cursorColor.value, MAGNIFIER_SIZE - 42, infoY + 12)
}

function onMouseLeave() {
  isDragging.value = false
  mouseOnImage.value = false
}

// ---- Watchers ----
watch(magnifierEnabled, (enabled) => {
  if (enabled) {
    tryShowMagnifier(lastMousePos.value.x, lastMousePos.value.y)
  } else {
    mouseOnImage.value = false
  }
})

watch(selectedId, async (id) => {
  const img = images.find(i => i.id === id)
  if (img) {
    await selectAndShowImage(img)
  } else {
    selectedImage.value = null
  }
  // 切换选中图片 → 清空识图/OCR 结果
  recognizeResults.value = []
  ocrResults.value = []
})

// 裁剪参数变更 → 重绘裁剪框 + 更新文件名
watch(() => [params.crop.x, params.crop.y, params.crop.width, params.crop.height], () => {
  if (activeFn.value === 'crop') {
    updateSuggestedFilename()
    nextTick(() => drawCropOverlay())
  }
})

// OCR 参数变更 → 重绘圈选框（regionEnabled 切换时也要重绘/清空）
watch(() => [params.ocr.x, params.ocr.y, params.ocr.width, params.ocr.height, params.ocr.regionEnabled], () => {
  if (activeFn.value === 'ocr') {
    nextTick(() => drawCropOverlay())
  }
})

// 切换功能 → 重置 → 生成建议文件名 → 重绘
watch(activeFn, (fn) => {
  // 离开二值化/色差二值化 → 退出吸取模式
  params.binary.pickTarget = null
  params.interval.pickTarget = null
  showOriginal.value = false
  filenameCustomized.value = false
  updateSuggestedFilename()
  // 离开识图 → 清空结果
  if (fn !== 'recognize') {
    recognizeResults.value = []
  }
  // 离开 OCR → 清空结果
  if (fn !== 'ocr') {
    ocrResults.value = []
  }
  if (fn === 'crop' || fn === 'ocr') {
    nextTick(() => drawCropOverlay())
    if (fn === 'ocr') {
      nextTick(() => drawOcrResultOverlay())
    }
  } else if (fn === 'color-picker') {
    // 取色不需要执行操作
  }
  if (isPreviewFn(fn)) {
    nextTick(() => applyPreview())
  } else {
    clearBinaryPreview()
    adaptiveStatsCache = null
  }
})

// 预览功能参数变更 → 重算实时预览
watch(() => [params.binary.lower, params.binary.upper,
             params.interval.color, params.interval.interval_value,
             params.threshold.type, params.threshold.threshold_value, params.threshold.max_value,
             params.adaptive.adaptive_method, params.adaptive.threshold_type,
             params.adaptive.max_value, params.adaptive.block_size, params.adaptive.c_constant], () => {
  if (isPreviewFn(activeFn.value)) {
    applyPreview()
  }
})

// 切换选中图片 → 更新灰度化/阈值化/二值化/识图的建议文件名
watch(selectedImage, () => {
  if (!filenameCustomized.value && activeFn.value !== 'screenshot') {
    updateSuggestedFilename()
  }
})

// 缩放/平移 → 重绘裁剪框
watch([zoomLevel, panOffset], () => {
  if (activeFn.value === 'crop' || activeFn.value === 'ocr') {
    drawCropOverlay()
  }
  if (activeFn.value === 'ocr') {
    drawOcrResultOverlay()
  }
})

// ---- 批量操作 ----
async function batchDelete() {
  const ids = [...selectedIds]
  if (ids.length === 0) return

  try {
    await ElMessageBox.confirm(
      `确定删除选中的 ${ids.length} 张图片？此操作不可恢复。`,
      '确认删除',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return // 用户取消
  }

  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.delete_images(ids)
      if (result.failed.length > 0) {
        ElMessage.warning(`删除 ${result.deleted.length} 张成功，${result.failed.length} 张失败`)
      } else {
        ElMessage.success(`已删除 ${result.deleted.length} 张图片`)
      }
      const deletedSet = new Set(result.deleted)
      for (let i = images.length - 1; i >= 0; i--) {
        if (deletedSet.has(images[i].id)) {
          images.splice(i, 1)
        }
      }
    } catch (e) {
      ElMessage.error('删除失败: ' + String(e))
    }
  } else {
    const deleteSet = new Set(ids)
    for (let i = images.length - 1; i >= 0; i--) {
      if (deleteSet.has(images[i].id)) {
        images.splice(i, 1)
      }
    }
    ElMessage.success(`已删除 ${ids.length} 张图片（本地模式）`)
  }

  selectedIds.clear()
  if (selectedImage.value && ids.includes(selectedImage.value.id)) {
    selectedImage.value = null
  }
}

async function batchDownload() {
  const ids = [...selectedIds]
  if (ids.length === 0) return

  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.download_images(ids)
      if (result.cancelled) return
      if (result.success) {
        ElMessage.success(`已下载 ${result.count} 张图片`)
      } else {
        ElMessage.error(result.reason || '下载失败')
      }
    } catch (e) {
      ElMessage.error('下载失败: ' + String(e))
    }
  } else {
    ElMessage.info('下载功能需要 pywebview 环境')
  }
}

// ---- 发送到设备 ----
const SEND_TARGET_DIR_KEY = 'send-image-target-dir'
const SEND_OVERWRITE_KEY = 'image-send-overwrite'
// 弹窗内受控状态（VNode 绑定，无法用 v-model）
const sendDirInput = ref('')
const sendOverwriteInput = ref(false)

async function sendImagesToDevices(ids: string[]) {
  if (ids.length === 0) return
  const deviceIds = [...deviceSelectedIds.value]
  if (deviceIds.length === 0) {
    ElMessage.warning('请先在设备面板中勾选设备')
    return
  }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('发送功能需要 pywebview 环境'); return }

  try {
    const [dir, overwrite] = await Promise.all([
      api.get_remembered_path(SEND_TARGET_DIR_KEY),
      api.get_remembered_path(SEND_OVERWRITE_KEY),
    ])
    sendDirInput.value = dir?.value || '/sdcard/AutoJS6/images'
    sendOverwriteInput.value = overwrite?.value === '1'
  } catch {
    // 读取失败用默认目录与默认不覆盖
    sendDirInput.value = '/sdcard/AutoJS6/images'
    sendOverwriteInput.value = false
  }
  try {
    await ElMessageBox.confirm(
      h('div', { class: 'send-dialog' }, [
        h('input', {
          value: sendDirInput.value,
          onInput: (e: Event) => { sendDirInput.value = (e.target as HTMLInputElement).value },
        }),
        h('label', { style: 'display:flex;align-items:center;margin-top:8px;' }, [
          h('input', {
            type: 'checkbox',
            checked: sendOverwriteInput.value,
            onChange: (e: Event) => { sendOverwriteInput.value = (e.target as HTMLInputElement).checked },
          }),
          h('span', { style: 'margin-left:6px;' }, '覆盖同名文件'),
        ]),
      ]),
      '发送到设备',
      { confirmButtonText: '发送', cancelButtonText: '取消' },
    )
  } catch {
    return // 用户取消，不写回记忆
  }
  const targetDir = sendDirInput.value
  if (!targetDir.startsWith('/')) {
    ElMessage.warning('目录必须是绝对路径（以 / 开头）')
    return
  }
  // 记住本次目录与覆盖选择，下次发送时作为弹窗默认值
  try {
    await api.set_remembered_path(SEND_TARGET_DIR_KEY, targetDir)
  } catch { /* 记忆失败不阻塞发送 */ }
  try {
    await api.set_remembered_path(SEND_OVERWRITE_KEY, sendOverwriteInput.value ? '1' : '0')
  } catch { /* 记忆失败不阻塞发送 */ }

  const total = ids.length * deviceIds.length
  let successCount = 0
  try {
    for (const imgId of ids) {
      const results = await Promise.all(deviceIds.map(device_id =>
        api.send_image_to_device(device_id, imgId, targetDir, sendOverwriteInput.value)
      ))
      for (const r of results) {
        if (r.success) {
          successCount++
        } else {
          ElMessage.error(`设备 ${r.device_id.slice(0, 8)} 发送 ${imgId} 失败: ${r.error || '未知错误'}`)
        }
      }
    }
  } catch (e) {
    ElMessage.error('发送失败: ' + String(e))
    return
  }
  if (successCount > 0) {
    ElMessage.success(`已发送 ${successCount}/${total} 份到设备`)
  }
}

async function batchSendToDevice() {
  await sendImagesToDevices([...selectedIds])
}

async function ctxSendToDevice() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()
  await sendImagesToDevices([row.id])
}

// ---- 上传功能 ----
async function uploadImages() {
  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('上传功能需要 pywebview 环境')
    return
  }
  try {
    const result = await api.import_images()
    if (result.cancelled) return
    if (result.imported && result.imported.length > 0) {
      ElMessage.success(`已导入 ${result.imported.length} 张图片`)
    }
    if (result.failed && result.failed.length > 0) {
      ElMessage.warning(`${result.failed.length} 张导入失败`)
    }
    await refreshImageList()
    if (images.length > 0) selectedId.value = images[0].id
  } catch (e) {
    ElMessage.error('上传失败: ' + String(e))
  }
}

async function saveBase64Image(filename: string, dataBase64: string) {
  const api = window.pywebview?.api
  if (!api) return false
  try {
    const result = await api.save_image(filename, dataBase64)
    return result.success
  } catch {
    return false
  }
}

async function refreshImageList() {
  const api = window.pywebview?.api
  if (!api) return
  try {
    const list = await api.list_images()
    if (list) {
      images.length = 0
      images.push(...list)
      selectedIds.clear()
    }
  } catch (e) {
    console.error('刷新图片列表失败:', e)
  }
}

async function loadImageDataUrl(img: ImageItem) {
  if (img.dataUrl) return
  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.get_image_data(img.id)
      if (result.success && result.dataUrl) {
        img.dataUrl = result.dataUrl
        return
      }
    } catch (e) {
      console.error('加载图片数据失败:', img.id, e)
    }
  }
  img.dataUrl = generatePlaceholder(img.name, img.width, img.height)
}

async function selectAndShowImage(img: ImageItem) {
  if (!img.dataUrl) {
    await loadImageDataUrl(img)
  }
  selectedImage.value = img
  buildSourceCanvas(img)
  await nextTick()
  resetView()
}

const isDragOver = ref(false)

function onDragOver(e: DragEvent) {
  if (e.dataTransfer?.types.includes('Files')) {
    isDragOver.value = true
  }
}
function onDragLeave(e: DragEvent) {
  const wrapper = e.currentTarget as HTMLElement
  if (wrapper.contains(e.relatedTarget as Node)) return
  isDragOver.value = false
}
async function onDrop(e: DragEvent) {
  isDragOver.value = false
  const files = e.dataTransfer?.files
  if (!files || files.length === 0) return
  const imageFiles = Array.from(files).filter(f =>
    /\.(png|jpg|jpeg|bmp|gif|webp)$/i.test(f.name)
  )
  if (imageFiles.length === 0) return

  let successCount = 0
  for (const file of imageFiles) {
    const dataBase64 = await fileToBase64(file)
    if (dataBase64 && await saveBase64Image(file.name, dataBase64)) {
      successCount++
    }
  }
  if (successCount > 0) {
    ElMessage.success(`已导入 ${successCount} 张图片`)
  } else {
    ElMessage.warning('没有图片被导入')
  }
  await refreshImageList()
  if (images.length > 0) selectedId.value = images[0].id
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = reader.result as string
      resolve(result.split(',')[1] || '')
    }
    reader.onerror = () => resolve('')
    reader.readAsDataURL(file)
  })
}

// ---- 图像处理功能路由 ----

async function executeByFunction() {
  switch (activeFn.value) {
    case 'screenshot': return executeScreenshot()
    case 'crop': return executeCrop()
    case 'grayscale': return executeGrayscale()
    case 'threshold': return executeThreshold()
    case 'adaptive': return executeAdaptiveThreshold()
    case 'binary': return executeInRange()
    case 'interval': return executeInterval()
    case 'recognize': return executeFindImage()
    case 'ocr': return executeOcr()
    case 'color-picker': return // 取色不需要执行
  }
}

function getCurrentImageId(): string | null {
  return selectedImage.value?.id || null
}

async function executeCrop() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.crop
  if (p.width <= 0 || p.height <= 0) { ElMessage.warning('请设置有效的裁剪区域'); return }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    let fn = p.filename || undefined
    if (p.appendCoords && p.filename) {
      const x2 = p.x + p.width
      const y2 = p.y + p.height
      const base = p.filename.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
      fn = `${base}_${p.x}_${p.y}_${x2}_${y2}.png`
    }
    const result = await api.crop_image(imgId, p.x, p.y, p.width, p.height, fn)
    if (result.success) {
      ElMessage.success('裁剪成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '裁剪失败')
    }
  } catch (e) { ElMessage.error('裁剪失败: ' + String(e)) }
}

async function executeGrayscale() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    const fn = params.grayscale.filename || undefined
    const result = await api.grayscale_image(imgId, fn)
    if (result.success) {
      ElMessage.success('灰度化成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '灰度化失败')
    }
  } catch (e) { ElMessage.error('灰度化失败: ' + String(e)) }
}

async function executeThreshold() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.threshold
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    const fn = p.filename || undefined
    const result = await api.threshold_image(imgId, p.type, p.threshold_value, p.max_value, fn)
    if (result.success) {
      ElMessage.success('阈值化成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '阈值化失败')
    }
  } catch (e) { ElMessage.error('阈值化失败: ' + String(e)) }
}

async function executeAdaptiveThreshold() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.adaptive
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    const fn = p.filename || undefined
    const result = await api.adaptive_threshold(imgId, p.adaptive_method, p.threshold_type, p.max_value, p.block_size, p.c_constant, fn)
    if (result.success) {
      ElMessage.success('自适应阈值化成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '自适应阈值化失败')
    }
  } catch (e) { ElMessage.error('自适应阈值化失败: ' + String(e)) }
}

async function executeInRange() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.binary
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    const fn = p.filename || undefined
    const result = await api.in_range_image(imgId, p.lower, p.upper, fn)
    if (result.success) {
      ElMessage.success('二值化成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '二值化失败')
    }
  } catch (e) { ElMessage.error('二值化失败: ' + String(e)) }
}

async function executeInterval() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.interval
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    const fn = p.filename || undefined
    const result = await api.interval_image(imgId, p.color, p.interval_value, fn)
    if (result.success) {
      ElMessage.success('色差二值化成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '色差二值化失败')
    }
  } catch (e) { ElMessage.error('色差二值化失败: ' + String(e)) }
}

async function executeFindImage() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片作为模板'); return }
  const ids = [...deviceSelectedIds.value]
  if (ids.length === 0) { ElMessage.warning('请先在设备面板中勾选设备'); return }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('识图功能需要 pywebview 环境'); return }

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

  try {
    const results = await Promise.all(ids.map(device_id =>
      api.find_image_on_device(device_id, imgId, p.threshold, region, p.scale / 100, p.scaleTarget as 'template' | 'screen')
    ))
    recognizeResults.value = results.map(r => ({
      device_id: r.device_id,
      matches: (r.success && r.matches) ? r.matches : [],
      error: r.success ? null : (r.error || '未知错误'),
    }))
  } catch (e) { ElMessage.error('识图失败: ' + String(e)) }
}

async function executeOcr() {
  const ids = [...deviceSelectedIds.value]
  if (ids.length === 0) { ElMessage.warning('请先在设备面板中勾选设备'); return }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('OCR 功能需要 pywebview 环境'); return }

  // 对当前选中的图片识别（不截取实时屏幕）
  const cur = selectedImage.value
  if (!cur || !cur.dataUrl) {
    ElMessage.warning('请先选择一张图片')
    return
  }
  const b64 = cur.dataUrl.includes(',') ? cur.dataUrl.split(',')[1] : cur.dataUrl

  const p = params.ocr
  let region = null
  if (p.regionEnabled) {
    if (p.width <= 0 || p.height <= 0) {
      ElMessage.warning('请设置有效的识别区域')
      return
    }
    region = { x: p.x, y: p.y, w: p.width, h: p.height }
  }

  try {
    const results = await Promise.all(ids.map(device_id =>
      api.ocr_on_device(device_id, region, b64)
    ))
    ocrResults.value = results.map(r => ({
      device_id: r.device_id,
      texts: (r.success && r.texts) ? r.texts : [],
      error: r.success ? null : (r.error || '未知错误'),
    }))
    nextTick(() => drawOcrResultOverlay())
  } catch (e) { ElMessage.error('OCR 失败: ' + String(e)) }
}

// ---- 裁剪覆盖层 ----

function getImageCoords(clientX: number, clientY: number): { x: number; y: number } | null {
  const container = previewContainerRef.value
  if (!container || !selectedImage.value) return null
  const rect = container.getBoundingClientRect()
  const mx = clientX - rect.left
  const my = clientY - rect.top
  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  return {
    x: Math.round((mx - tx) / zoomLevel.value),
    y: Math.round((my - ty) / zoomLevel.value),
  }
}

function onCropMouseDown(e: MouseEvent) {
  if (e.button !== 0 || (activeFn.value !== 'crop' && activeFn.value !== 'ocr')) return
  // 放大镜追踪
  lastMousePos.value = { x: e.clientX, y: e.clientY }
  tryShowMagnifier(e.clientX, e.clientY)
  const coords = getImageCoords(e.clientX, e.clientY)
  if (!coords) return
  isCropping.value = true
  cropStart.value = coords
  const p = regionParams.value
  p.x = coords.x
  p.y = coords.y
  p.width = 0
  p.height = 0
}

function onCropMouseMove(e: MouseEvent) {
  // 放大镜追踪（不论是否正在裁剪）
  lastMousePos.value = { x: e.clientX, y: e.clientY }
  tryShowMagnifier(e.clientX, e.clientY)

  if (!isCropping.value || (activeFn.value !== 'crop' && activeFn.value !== 'ocr')) return
  const coords = getImageCoords(e.clientX, e.clientY)
  if (!coords) return
  const x = Math.min(cropStart.value.x, coords.x)
  const y = Math.min(cropStart.value.y, coords.y)
  const w = Math.abs(coords.x - cropStart.value.x)
  const h = Math.abs(coords.y - cropStart.value.y)
  const p = regionParams.value
  p.x = Math.max(0, x)
  p.y = Math.max(0, y)
  p.width = Math.min(w, (selectedImage.value?.width || 0) - p.x)
  p.height = Math.min(h, (selectedImage.value?.height || 0) - p.y)
  drawCropOverlay()
}

function onCropMouseUp() {
  isCropping.value = false
  // OCR 圈选完成 → 启用限定区域
  if (activeFn.value === 'ocr' && regionParams.value.width > 0) {
    params.ocr.regionEnabled = true
  }
}

function onCropMouseLeave() {
  isCropping.value = false
  mouseOnImage.value = false
}

// ---- 按住看原图 ----
function onShowOriginalDown() {
  showOriginal.value = true
  // 按住后拖出按钮再松手时 mouseup 不会落在按钮上：挂 window 一次性监听兜底
  const release = () => {
    showOriginal.value = false
    window.removeEventListener('mouseup', release)
  }
  window.addEventListener('mouseup', release)
}

function onKeyDown(e: KeyboardEvent) {
  if (e.code !== 'Space') return
  if (!isPreviewFn(activeFn.value)) return
  const t = e.target as HTMLElement | null
  if (t && (t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement
    || t instanceof HTMLSelectElement || t.isContentEditable)) return
  // 阻止默认行为：防页面滚动 / 防焦点在按钮上触发 click
  e.preventDefault()
  showOriginal.value = true
}

function onKeyUp(e: KeyboardEvent) {
  if (e.code !== 'Space') return
  showOriginal.value = false
}

function onBlurReset() {
  // 窗口失焦时 keyup 可能丢失，兜底重置避免状态卡住
  showOriginal.value = false
}

// ---- 二值化/色差二值化/阈值化/自适应阈值化实时预览 ----

// 自适应邻域统计缓存：只依赖 method+block，C/type/maxval 变化时复用
let adaptiveStatsCache: { method: AdaptiveMethod; block: number; means: Float32Array } | null = null

function applyPreview() {
  if (!isPreviewFn(activeFn.value)) return
  if (!sourceCanvas) return
  const canvas = binaryPreviewCanvasRef.value
  if (!canvas) return
  const imgData = (() => {
    try {
      const srcCtx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
      return srcCtx.getImageData(0, 0, sourceCanvas.width, sourceCanvas.height)
    } catch (e) {
      // jsdom 测试环境不支持 getImageData，捕获并告警；生产环境正常
      console.warn('预览失败', e)
      return null
    }
  })()
  if (!imgData) return
  if (activeFn.value === 'binary' || activeFn.value === 'interval') {
    let lower: RGB | null = null
    let upper: RGB | null = null
    if (activeFn.value === 'binary') {
      lower = parseHex(params.binary.lower)
      upper = parseHex(params.binary.upper)
    } else {
      const c = parseHex(params.interval.color)
      if (c) {
        const range = intervalToRange(c, params.interval.interval_value)
        lower = range.lower
        upper = range.upper
      }
    }
    if (!lower || !upper) return
    applyInRangeToPixelData(imgData.data, lower, upper)
  } else if (activeFn.value === 'threshold') {
    const p = params.threshold
    applyThresholdToPixelData(imgData.data, p.type, p.threshold_value, p.max_value)
  } else {
    const p = params.adaptive
    const w = sourceCanvas.width
    const h = sourceCanvas.height
    try {
      if (!adaptiveStatsCache || adaptiveStatsCache.method !== p.adaptive_method
        || adaptiveStatsCache.block !== p.block_size) {
        // 重建邻域统计：灰度转换与比较循环分开，统计图只依赖 method+block
        const gray = toGray(imgData.data)
        const means = computeAdaptiveMeans(gray, w, h, p.adaptive_method, p.block_size)
        adaptiveStatsCache = { method: p.adaptive_method, block: p.block_size, means }
      }
      applyAdaptiveThresholdToPixelData(imgData.data, p.adaptive_method,
        p.threshold_type, p.max_value, p.block_size, p.c_constant, w, h,
        adaptiveStatsCache.means)
    } catch (e) {
      // block_size 偶数等非法参数会抛错：不画 canvas，保持上次内容
      console.warn('自适应阈值化预览失败', e)
      return
    }
  }
  canvas.width = sourceCanvas.width
  canvas.height = sourceCanvas.height
  canvas.getContext('2d')!.putImageData(imgData, 0, 0)
}

function clearBinaryPreview() {
  const canvas = binaryPreviewCanvasRef.value
  if (canvas) canvas.width = 0
}

function drawCropOverlay() {
  const canvas = cropCanvasRef.value
  if (!canvas || !selectedImage.value) return
  // OCR 模式未启用限定区域时不绘制选框（拖拽中除外，圈选过程需要实时反馈）
  if (activeFn.value === 'ocr' && !params.ocr.regionEnabled && !isCropping.value) {
    canvas.width = canvas.width
    return
  }
  const ctx = canvas.getContext('2d')!
  const container = previewContainerRef.value!
  canvas.width = container.clientWidth
  canvas.height = container.clientHeight

  const { x, y, width, height } = regionParams.value
  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  const sc = zoomLevel.value

  if (width <= 0 || height <= 0) return

  // 半透明遮罩
  ctx.fillStyle = 'rgba(0, 0, 0, 0.3)'
  ctx.fillRect(0, 0, canvas.width, canvas.height)

  // 清空选区
  ctx.clearRect(tx + x * sc, ty + y * sc, width * sc, height * sc)

  // 选区边框
  ctx.strokeStyle = '#409eff'
  ctx.lineWidth = 2
  ctx.strokeRect(tx + x * sc, ty + y * sc, width * sc, height * sc)
}

function drawOcrResultOverlay() {
  const canvas = ocrResultCanvasRef.value
  if (!canvas || !selectedImage.value) return
  const ctx = canvas.getContext('2d')!
  const container = previewContainerRef.value!
  canvas.width = container.clientWidth
  canvas.height = container.clientHeight

  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  const sc = zoomLevel.value

  ctx.font = '11px sans-serif'
  for (const dr of ocrResults.value) {
    for (const t of dr.texts) {
      const b = t.bounds
      if (!b) continue
      const bx = tx + b.left * sc
      const by = ty + b.top * sc
      const bw = (b.right - b.left) * sc
      const bh = (b.bottom - b.top) * sc
      ctx.fillStyle = 'rgba(64, 158, 255, 0.15)'
      ctx.fillRect(bx, by, bw, bh)
      ctx.strokeStyle = '#409eff'
      ctx.lineWidth = 1
      ctx.strokeRect(bx, by, bw, bh)
      ctx.fillStyle = 'rgba(64, 158, 255, 0.85)'
      ctx.fillText(t.text.slice(0, 20), bx, Math.max(0, by - 3))
    }
  }
}

// ---- 截图功能 ----

async function executeScreenshot() {
  const ids = [...deviceSelectedIds.value]
  if (ids.length === 0) {
    ElMessage.warning('请先在设备面板中勾选要截图的设备')
    return
  }

  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('截图功能需要 pywebview 环境')
    return
  }

  try {
    const results: {
      device_id: string; success: boolean; filename?: string | null; error?: string | null
    }[] = await api.screenshot_multi(ids)

    let successCount = 0
    for (const r of results) {
      if (r.success) {
        successCount++
      } else {
        ElMessage.error(`设备 ${r.device_id.slice(0, 8)} 截图失败: ${r.error || '未知错误'}`)
      }
    }

    if (successCount > 0) {
      ElMessage.success(`截图成功 ${successCount}/${results.length}`)
      await refreshImageList()
      if (images.length > 0) {
        selectedId.value = images[0].id
      }
    }
  } catch (e) {
    ElMessage.error('截图失败: ' + String(e))
  }
}

async function onPaste(e: ClipboardEvent) {
  const items = e.clipboardData?.items
  if (!items) return
  const extMap: Record<string, string> = {
    'image/png': '.png', 'image/jpeg': '.jpg', 'image/gif': '.gif',
    'image/bmp': '.bmp', 'image/webp': '.webp',
  }
  const saves: Promise<boolean>[] = []
  for (const item of items) {
    if (!item.type.startsWith('image/')) continue
    const file = item.getAsFile()
    if (!file) continue
    const ext = extMap[item.type] || '.png'
    const filename = `clipboard_${new Date().toISOString().replace(/[:.-]/g, '').slice(0, 15)}${ext}`
    saves.push(fileToBase64(file).then(async (b64) => {
      if (!b64) return false
      return saveBase64Image(filename, b64)
    }))
  }
  if (saves.length === 0) return
  const results = await Promise.all(saves)
  const pasted = results.filter(Boolean).length
  if (pasted > 0) {
    ElMessage.success(`已从剪贴板粘贴 ${pasted} 张图片`)
    await refreshImageList()
    if (images.length > 0) selectedId.value = images[0].id
  }
}

// ---- 生命周期 ----
let resizeObs: ResizeObserver | null = null

onMounted(async () => {
  // 等待 pywebview JS bridge 注入
  if (!window.pywebview?.api) {
    await Promise.race([
      new Promise<void>(resolve => {
        const handler = () => { window.removeEventListener('pywebviewready', handler); resolve() }
        window.addEventListener('pywebviewready', handler)
      }),
      new Promise(resolve => setTimeout(resolve, 3000)),
    ])
  }
  // 从后端加载真实数据
  await refreshImageList()
  // 若当前 selectedId 未匹配到图片（如初始 mock id '1' 不匹配后端数据），选中第一张
  if (images.length > 0 && !images.find(i => i.id === selectedId.value)) {
    selectedId.value = images[0].id
    // watch 会自动处理加载和显示
  } else if (images.length > 0) {
    // selectedId 已匹配，手动加载显示（watch 不会重复触发）
    const img = images.find(i => i.id === selectedId.value)!
    await selectAndShowImage(img)
  }
  // 监听预览容器尺寸变化
  const container = previewContainerRef.value
  if (container) {
    resizeObs = new ResizeObserver(() => {
      if (!selectedImage.value) return
      // 如果当前处于自适应状态（用户未手动缩放），重算 fitZoom
      if (zoomLevel.value === fitZoomValue.value || fitZoomValue.value === 0) {
        resetView()
      } else {
        centerOffset.value = calcCenterOffset(zoomLevel.value)
      }
    })
    resizeObs.observe(container)
  }
  // 注册粘贴监听
  document.addEventListener('paste', onPaste)
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', onBlurReset)
})

onBeforeUnmount(() => {
  resizeObs?.disconnect()
  resizeObs = null
  document.removeEventListener('paste', onPaste)
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onBlurReset)
})

// ---- 右键菜单 ----
interface ContextMenuState {
  visible: boolean
  x: number
  y: number
  row: ImageItem | null
}

const contextMenu = reactive<ContextMenuState>({
  visible: false,
  x: 0,
  y: 0,
  row: null,
})

function showContextMenu(row: ImageItem, column: any, event: MouseEvent) {
  event.preventDefault()
  const menuWidth = 160
  const menuHeight = 120
  let x = event.clientX
  let y = event.clientY
  if (x + menuWidth > window.innerWidth) x = window.innerWidth - menuWidth - 8
  if (y + menuHeight > window.innerHeight) y = window.innerHeight - menuHeight - 8

  contextMenu.x = x
  contextMenu.y = y
  contextMenu.row = row
  contextMenu.visible = true
}

function closeContextMenu() {
  contextMenu.visible = false
  contextMenu.row = null
}

async function ctxDownload() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()
  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.download_images([row.id])
      if (result.cancelled) return
      if (result.success) {
        ElMessage.success(`已下载 ${row.name}`)
      }
    } catch (e) {
      ElMessage.error('下载失败: ' + String(e))
    }
  }
}

async function ctxRename() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()

  const ext = row.name.replace(/.*\./, '')
  const stem = row.name.replace(/\.\w+$/, '')

  try {
    const { value: newStem } = await ElMessageBox.prompt(
      '输入新的文件名：',
      '重命名',
      {
        inputValue: stem,
        inputPlaceholder: `文件名（无需输入 .${ext}）`,
        confirmButtonText: '确认',
        cancelButtonText: '取消',
      }
    )
    const newName = newStem + '.' + ext
    if (newName && newName !== row.name) {
      const api = window.pywebview?.api
      if (api) {
        const result = await api.rename_image(row.id, newName)
        if (result.success) {
          ElMessage.success('重命名成功')
          await refreshImageList()
        } else {
          ElMessage.error(result.reason || '重命名失败')
        }
      }
    }
  } catch {
    // 用户取消
  }
}

async function ctxDelete() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()

  try {
    await ElMessageBox.confirm(
      `确定删除「${row.name}」？此操作不可恢复。`,
      '确认删除',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }

  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.delete_images([row.id])
      const deletedSet = new Set(result.deleted)
      for (let i = images.length - 1; i >= 0; i--) {
        if (deletedSet.has(images[i].id)) {
          images.splice(i, 1)
        }
      }
      if (result.failed.length > 0) {
        ElMessage.warning(`删除失败: ${result.failed[0].reason}`)
      } else {
        ElMessage.success(`已删除 ${row.name}`)
      }
    } catch (e) {
      ElMessage.error('删除失败: ' + String(e))
    }
  }

  // 如果删除的是当前预览的图片，清除选中
  if (selectedImage.value && row.id === selectedImage.value.id) {
    selectedImage.value = null
  }
}

// 滚动时关闭右键菜单
function onTableScroll() {
  if (contextMenu.visible) closeContextMenu()
}
</script>

<style scoped>
.image-module {
  height: 100%; display: flex; overflow: hidden;
}

/* 左栏：图片列表 */
.image-list {
  width: 240px; min-width: 240px;
  background: var(--el-fill-color-light); border-left: 1px solid var(--el-border-color);
  border-right: 1px solid var(--el-border-color-light);
  display: flex; flex-direction: column;
}
.image-list .el-table {
  --el-table-border-color: transparent;
  --el-table-bg-color: transparent;
  --el-table-tr-bg-color: transparent;
  /* 让表格在 flex 容器中收缩填充可用空间 */
  flex: 1;
  min-height: 0;
}
/* 内层容器 flex 布局：表头占自身高度，表体填充剩余空间 */
.image-list .el-table :deep(.el-table__inner-wrapper) {
  display: flex;
  flex-direction: column;
  height: 100%;
}
/* 表体取剩余高度，内容超出时由 el-scrollbar 内部处理溢出 */
.image-list .el-table :deep(.el-table__body-wrapper) {
  flex: 1;
  min-height: 0;
}
/* 强制显示纵向滚动条（Element Plus 通过 JS 设置 display:none 内联样式） */
.image-list .el-table :deep(.el-table__body-wrapper .el-scrollbar__bar.is-vertical) {
  display: block !important;
  opacity: 0.6;
}
.image-list .el-table .item-name {
  font-size: 12px; font-weight: 500;
  color: var(--el-text-color-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.image-list .el-table .item-meta {
  font-size: 10px;
  color: var(--el-text-color-disabled);
  margin-top: 2px;
}
.table-header-wrap {
  display: flex; align-items: center; gap: 8px; width: 100%;
}
.table-header-wrap .sort-btn { font-size: 11px; padding: 2px 6px; }
.table-header-wrap .upload-btn {
  margin-left: auto;
}

.panel-header {
  padding: 10px 12px; font-size: 13px; font-weight: 600;
  border-bottom: 1px solid var(--el-border-color-light);
  display: flex; justify-content: space-between; align-items: center;
}

/* 批量操作 */
.image-list .el-table .el-table__row.current-row .item-name {
  color: var(--el-color-primary);
}

.batch-bar {
  border-top: 1px solid var(--el-border-color-light);
  padding: 8px 10px;
  display: flex; flex-direction: column; gap: 4px;
  background: var(--el-bg-color);
}
.batch-label {
  color: var(--el-color-primary); font-size: var(--el-font-size-extra-small); font-weight: 600;
}
.batch-buttons { display: flex; flex-wrap: wrap; gap: 4px; }

.batch-slide-enter-active, .batch-slide-leave-active {
  transition: all 0.2s ease;
}
.batch-slide-enter-from, .batch-slide-leave-to {
  opacity: 0; transform: translateY(100%);
}

/* 中栏：图片预览 */
.image-preview {
  flex: 1; background: var(--el-bg-color-page);
  display: flex; align-items: center; justify-content: center;
  position: relative;
}

.preview-placeholder { text-align: center; }
.preview-icon { font-size: 48px; margin-bottom: 8px; }
.preview-name { font-size: 14px; color: var(--el-text-color-secondary); }

/* 预览容器（支持缩放拖拽） */
.preview-container {
  position: absolute;
  top: 0; left: 0;
  width: 100%; height: 100%;
  overflow: hidden;
}
.preview-container img {
  position: absolute;
  top: 0; left: 0;
  transform-origin: 0 0;
  display: block;
  user-select: none;
  -webkit-user-drag: none;
}

.info-bar {
  position: absolute; bottom: 0; left: 0; right: 0;
  background: var(--el-bg-color);
  border-top: 1px solid var(--el-border-color-light);
  padding: 2px 8px;
  font-size: 11px;
  z-index: 10;
  display: flex; align-items: center; justify-content: flex-end; gap: 12px;
}
.size-info { color: var(--el-text-color-secondary); white-space: nowrap; }
.scaled-size { margin-left: 4px; color: var(--el-color-primary); }
.zoom-controls { display: flex; align-items: center; gap: 4px; }
.zoom-btn {
  border: 1px solid var(--el-border-color-light);
  background: var(--el-fill-color);
  border-radius: 3px;
  padding: 0 6px; height: 18px; line-height: 18px;
  cursor: pointer; font-size: 12px; color: var(--el-text-color-primary);
  transition: all 0.15s;
}
.zoom-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.zoom-btn:hover:not(:disabled) { border-color: var(--el-color-primary); color: var(--el-color-primary); }
.zoom-label { min-width: 40px; text-align: center; font-size: 12px; font-weight: 600; color: var(--el-text-color-primary); }
.fit-btn { display: inline-flex; align-items: center; justify-content: center; }

.binary-preview {
  position: absolute; top: 0; left: 0;
  pointer-events: none; z-index: 4;
  /* 与 .preview-container img 一致：scale 以左上角为原点，否则缩放时与图片错位 */
  transform-origin: 0 0;
}

.crop-overlay {
  position: absolute; top: 0; left: 0;
  width: 100%; height: 100%;
  cursor: crosshair; z-index: 5;
}

/* 识图结果列表 */
.recognize-results {
  border-top: 1px solid var(--el-border-color-light);
  padding: 8px 4px; max-height: 200px; overflow-y: auto;
}
.results-header { font-size: 12px; font-weight: 600; color: var(--el-text-color-primary); margin-bottom: 4px; }
.device-result { margin-bottom: 6px; }
.device-label { font-size: 10px; color: var(--el-color-primary); margin-bottom: 2px; }
.match-item {
  display: flex; gap: 4px; font-size: 11px; padding: 2px 4px;
  border-radius: 3px; align-items: center;
}
.match-idx { color: var(--el-text-color-secondary); min-width: 14px; }
.match-coords { color: var(--el-text-color-primary); flex: 1; }
.match-sim { color: var(--el-color-warning); font-size: 10px; }
.result-error { font-size: 11px; color: var(--el-color-danger); }
.result-empty { font-size: 11px; color: var(--el-text-color-disabled); }

/* 右栏：功能面板 */
.function-panel {
  display: flex; background: var(--el-bg-color);
}

/* 固定切换条 */
.toggle-bar {
  width: 16px; min-width: 16px; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  background: var(--el-bg-color); border-left: 1px solid var(--el-border-color-light);
  color: var(--el-text-color-disabled); font-size: 10px;
  user-select: none; transition: color 0.15s, background 0.15s;
}
.toggle-bar:hover { background: var(--el-fill-color-light); color: var(--el-color-primary); }

/* 内容面板（滑动） */
.content-panel {
  width: 200px; min-width: 200px;
  overflow: hidden; transition: width 0.25s ease, min-width 0.25s ease;
  border-left: none;
}
.content-panel.collapsed { width: 0; min-width: 0; }

.panel-body { display: flex; flex-direction: column; height: 100%; width: 200px; }

/* 功能按钮 */
.function-buttons {
  padding: 8px; display: flex; flex-wrap: wrap; gap: 4px;
  border-bottom: 1px solid var(--el-border-color-light);
}

.fn-btn {
  font-size: 11px; padding: 4px 8px; border-radius: 4px;
  border: 1px solid var(--el-border-color-light);
  background: transparent; color: var(--el-text-color-regular);
  cursor: pointer; transition: all 0.15s; white-space: nowrap;
}
.fn-btn:hover { border-color: var(--el-color-primary); color: var(--el-color-primary); }
.fn-btn.active { background: var(--el-color-primary); color: #fff; border-color: var(--el-color-primary); }

/* 参数区 */
.params-area { flex: 1; padding: 10px; overflow: hidden; }
.param-group { margin-bottom: 10px; }
.param-group.half { flex: 1; }
.param-group .el-select,
.param-group .el-input-number { width: 100%; }
.param-label { display: block; font-size: 11px; color: var(--el-text-color-secondary); margin-bottom: 4px; }
.param-row { display: flex; gap: 8px; }
.color-input-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

/* 执行区 */
.exec-area {
  padding: 10px; border-top: 1px solid var(--el-border-color-light);
}
.exec-btn { width: 100%; margin-top: 6px; }

/* 上传功能 */
.list-items-wrapper {
  flex: 1; overflow: hidden;
  position: relative;
  display: flex; flex-direction: column;
}
.drag-overlay {
  position: absolute; inset: 0; z-index: 10;
  background: rgba(64, 158, 255, 0.06);
  border: 2px dashed var(--el-color-primary);
  border-radius: 8px; margin: 4px;
  display: flex; align-items: center; justify-content: center;
  pointer-events: none;
}
.drag-hint {
  font-size: 14px; color: var(--el-color-primary); font-weight: 600;
}

/* 右键菜单 */
.context-menu-mask {
  position: fixed;
  inset: 0;
  z-index: 999;
  background: transparent;
}
.context-menu {
  position: fixed;
  z-index: 1000;
  min-width: 140px;
  padding: 4px 0;
  background: var(--el-bg-color-overlay);
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  box-shadow: var(--el-box-shadow-light);
}
.context-menu-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 16px;
  font-size: var(--el-font-size-base);
  color: var(--el-text-color-primary);
  cursor: pointer;
  transition: background-color 0.15s;
  user-select: none;
}
.context-menu-item:hover {
  background-color: var(--el-fill-color-light);
}
.context-menu-item.danger {
  color: var(--el-color-danger);
}
.context-menu-item.danger:hover {
  background-color: var(--el-color-danger-light-9);
}
.context-menu-divider {
  height: 1px;
  margin: 4px 8px;
  background: var(--el-border-color-light);
}
</style>
