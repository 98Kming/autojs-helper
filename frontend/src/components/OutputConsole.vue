<template>
  <div class="output-console">
    <div class="console-toolbar">
      <span class="console-title">输出控制台</span>

      <el-select v-model="mode" size="small" style="width: 110px">
        <el-option label="合并" value="merged" />
        <el-option label="分设备" value="split" />
      </el-select>

      <el-button size="small" text @click="autoScroll = !autoScroll">
        <span :style="{ opacity: autoScroll ? 1 : 0.5 }">⬇ 自动滚动</span>
      </el-button>

      <el-button size="small" text @click="copyAll">📋 复制全部</el-button>
      <el-button size="small" text @click="doClear">清空</el-button>

      <span v-if="progress.visible" class="progress-text">
        执行中... {{ progress.done }}/{{ progress.total }}
      </span>
    </div>

    <div ref="outputRef" class="console-body">
      <!-- 合并模式 -->
      <template v-if="mode === 'merged'">
        <div v-for="(entry, i) in outputs" :key="i" class="output-entry">
          <div class="entry-header" :class="{ error: entry.isError }">
            ── {{ entry.deviceName }} ({{ entry.ip }}) ──
            <span class="entry-elapsed">{{ entry.elapsedMs }}ms</span>
          </div>
          <pre class="entry-content" :class="{ error: entry.isError }">{{ entry.content }}</pre>
        </div>
      </template>

      <!-- 分设备模式 -->
      <template v-else>
        <el-tabs v-model="activeDevice">
          <el-tab-pane
            v-for="group in groupedOutputs"
            :key="group.deviceId"
            :label="group.deviceName"
            :name="group.deviceId"
          >
            <div v-for="(entry, i) in group.entries" :key="i" class="output-entry">
              <pre class="entry-content" :class="{ error: entry.isError }">{{ entry.content }}</pre>
            </div>
            <div v-if="group.entries.length === 0" class="empty-hint">暂无输出</div>
          </el-tab-pane>
        </el-tabs>
      </template>

      <div v-if="outputs.length === 0" class="empty-hint">暂无输出，执行代码后将显示在这里</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import type { ExecOutput, ConsoleMode } from '@/types/script'

const props = defineProps<{
  outputs: ExecOutput[]
  progress: { visible: boolean; done: number; total: number }
}>()

const emit = defineEmits<{
  clear: []
}>()

const mode = ref<ConsoleMode>('merged')
const autoScroll = ref(true)
const outputRef = ref<HTMLElement | null>(null)
const activeDevice = ref<string>('')

const groupedOutputs = computed(() => {
  const map = new Map<string, { deviceId: string; deviceName: string; entries: ExecOutput[] }>()
  for (const entry of props.outputs) {
    if (!map.has(entry.deviceId)) {
      map.set(entry.deviceId, { deviceId: entry.deviceId, deviceName: entry.deviceName, entries: [] })
    }
    map.get(entry.deviceId)!.entries.push(entry)
  }
  return Array.from(map.values())
})

// 自动滚动到底部
watch(() => props.outputs.length, () => {
  if (autoScroll.value) {
    nextTick(() => {
      const el = outputRef.value
      if (el) el.scrollTop = el.scrollHeight
    })
  }
})

// 分设备模式下自动选中第一个有输出的设备
watch(groupedOutputs, (groups) => {
  if (groups.length > 0 && !activeDevice.value) {
    activeDevice.value = groups[0].deviceId
  }
}, { immediate: true })

async function copyAll() {
  const text = props.outputs
    .map(e => `── ${e.deviceName} (${e.ip}) ${e.elapsedMs}ms ──\n${e.content}`)
    .join('\n\n')
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制到剪贴板')
  } catch {
    // fallback: pywebview 环境 clipboard API 可能受限
    const ta = document.createElement('textarea')
    ta.value = text
    ta.style.position = 'fixed'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    document.execCommand('copy')
    document.body.removeChild(ta)
    ElMessage.success('已复制到剪贴板')
  }
}

function doClear() {
  emit('clear')
}
</script>

<style scoped>
.output-console {
  display: flex;
  flex-direction: column;
  height: 100%;
  border-top: 1px solid var(--el-border-color-light);
}

.console-toolbar {
  display: flex;
  align-items: center;
  padding: 4px 12px;
  border-bottom: 1px solid var(--el-border-color-light);
  gap: 8px;
  flex-shrink: 0;
  background: var(--el-fill-color-blank);
}

.console-title {
  font-weight: 600;
  font-size: 13px;
  margin-right: auto;
}

.progress-text {
  font-size: 12px;
  color: var(--el-color-primary);
}

.console-body {
  flex: 1;
  overflow-y: auto;
  padding: 8px 12px;
  font-family: 'Cascadia Code', 'Fira Code', monospace;
  font-size: 12px;
  line-height: 1.5;
  background: var(--el-bg-color);
  user-select: text !important;
  -webkit-user-select: text !important;
}

.output-entry {
  margin-bottom: 8px;
}

.entry-header {
  color: var(--el-text-color-secondary);
  font-size: 11px;
  margin-bottom: 2px;
}

.entry-header.error {
  color: var(--el-color-danger);
}

.entry-content {
  margin: 0;
  padding: 4px 8px;
  background: var(--el-fill-color-light);
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-all;
  user-select: text !important;
  -webkit-user-select: text !important;
}

.entry-content.error {
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
}

.entry-elapsed {
  float: right;
  color: var(--el-text-color-disabled);
}

.empty-hint {
  text-align: center;
  color: var(--el-text-color-disabled);
  padding: 24px;
  font-size: 12px;
}
</style>
