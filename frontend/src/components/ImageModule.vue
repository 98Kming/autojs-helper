<template>
  <div class="image-module">
    <!-- 左栏：图片列表 -->
    <div class="image-list">
      <div class="panel-header">
        图片列表
        <span class="count">3 张</span>
      </div>
      <div class="list-items">
        <div v-for="img in images" :key="img.id"
          :class="['list-item', { active: selectedId === img.id }]"
          @click="selectedId = img.id">
          <div class="item-name">📷 {{ img.name }}</div>
          <div class="item-meta">{{ img.resolution }} · {{ img.time }}</div>
        </div>
      </div>
    </div>

    <!-- 中栏：图片预览 -->
    <div class="image-preview">
      <div class="preview-placeholder">
        <div class="preview-icon">🖼️</div>
        <div class="preview-name">screenshot_01.png</div>
        <div class="preview-size">1920 × 1080</div>
      </div>
      <div class="zoom-controls">
        <span class="zoom-btn">−</span>
        <span class="zoom-label">100%</span>
        <span class="zoom-btn">+</span>
        <span class="zoom-btn">⊡</span>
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
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive } from 'vue'

const panelCollapsed = ref(false)
const selectedId = ref('1')
const activeFn = ref('screenshot')

const images = [
  { id: '1', name: 'screenshot_01.png', resolution: '1920×1080', time: '今天 14:30' },
  { id: '2', name: 'screenshot_02.png', resolution: '1920×1080', time: '今天 14:28' },
  { id: '3', name: 'screenshot_03.png', resolution: '1280×720', time: '昨天 09:15' },
]

const functions = [
  { key: 'screenshot', label: '截图', icon: '📸' },
  { key: 'crop', label: '裁剪', icon: '✂️' },
  { key: 'grayscale', label: '灰度化', icon: '⚫' },
  { key: 'threshold', label: '阈值化', icon: '⬛' },
  { key: 'binary', label: '二值化', icon: '▣' },
  { key: 'recognize', label: '识图', icon: '👁️' },
]

const params = reactive({
  method: 'full',
  quality: '100',
  filename: '',
})
</script>

<style scoped>
.image-module {
  height: 100%; display: flex; overflow: hidden;
}

/* 左栏：图片列表 */
.image-list {
  width: 180px; min-width: 180px;
  background: var(--el-fill-color-light); border-left: 1px solid var(--el-border-color);
  border-right: 1px solid var(--el-border-color-light);
  display: flex; flex-direction: column;
}

.panel-header {
  padding: 10px 12px; font-size: 13px; font-weight: 600;
  border-bottom: 1px solid var(--el-border-color-light);
  display: flex; justify-content: space-between; align-items: center;
}
.panel-header .count { font-size: 11px; color: var(--el-text-color-disabled); }

.list-items { flex: 1; overflow: auto; padding: 8px; }

.list-item {
  padding: 8px; border-radius: 6px; cursor: pointer;
  margin-bottom: 4px; transition: background 0.2s;
}
.list-item:hover { background: var(--el-fill-color-light); }
.list-item.active { background: var(--el-color-primary-light-9); }

.item-name { font-size: 12px; font-weight: 500; color: var(--el-text-color-primary); }
.item-meta { font-size: 10px; color: var(--el-text-color-disabled); margin-top: 2px; }

/* 中栏：图片预览 */
.image-preview {
  flex: 1; background: var(--el-bg-color-page);
  display: flex; align-items: center; justify-content: center;
  position: relative;
}

.preview-placeholder { text-align: center; }
.preview-icon { font-size: 48px; margin-bottom: 8px; }
.preview-name { font-size: 14px; color: var(--el-text-color-secondary); }
.preview-size { font-size: 12px; color: var(--el-text-color-disabled); margin-top: 4px; }

.zoom-controls {
  position: absolute; bottom: 12px; right: 12px;
  background: var(--el-bg-color); border-radius: 6px; padding: 4px 8px;
  display: flex; gap: 8px; align-items: center; font-size: 13px;
  color: var(--el-text-color-secondary);
  border: 1px solid var(--el-border-color-light);
}
.zoom-btn { cursor: pointer; line-height: 1; }
.zoom-btn:hover { color: var(--el-color-primary); }
.zoom-label { font-size: 12px; min-width: 36px; text-align: center; }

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
.params-area { flex: 1; padding: 10px; overflow: auto; }
.param-group { margin-bottom: 10px; }
.param-label { display: block; font-size: 11px; color: var(--el-text-color-secondary); margin-bottom: 4px; }

/* 执行区 */
.exec-area {
  padding: 10px; border-top: 1px solid var(--el-border-color-light);
}
.exec-btn { width: 100%; margin-top: 6px; }
</style>
