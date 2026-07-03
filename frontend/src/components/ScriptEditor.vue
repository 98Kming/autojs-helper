<template>
  <div class="script-editor">
    <div class="editor-header">
      <span class="file-name">{{ isTemp ? '临时脚本' : fileName }}</span>
      <span class="save-status" :class="saveStatusClass">
        {{ saveStatusText }}
      </span>
    </div>

    <div class="editor-body">
      <textarea
        ref="textareaRef"
        class="code-textarea"
        :value="content"
        @input="onInput"
        @keydown="onKeydown"
        placeholder="// 在此输入 AutoJS 代码..."
        spellcheck="false"
      ></textarea>
    </div>

    <div class="editor-footer">
      <el-select
        v-model="selectedDeviceIds"
        multiple
        placeholder="选择设备"
        class="device-select"
        :collapse-tags="true"
        collapse-tags-tooltip
      >
        <el-option
          v-for="d in onlineDevices"
          :key="d.id"
          :label="`${d.name} (${d.ip})`"
          :value="d.id"
        />
      </el-select>

      <el-button
        type="primary"
        :disabled="selectedDeviceIds.length === 0 || !content"
        @click="doExec"
      >
        ▶ 执行
      </el-button>

      <el-button
        v-if="!isTemp"
        :disabled="!isDirty"
        @click="doSave"
      >
        💾 保存
      </el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import type { DeviceInfo } from '@/types/device'

const props = defineProps<{
  fileName: string | null
  content: string
  isTemp: boolean
  isDirty: boolean
  tempCacheStatus?: 'saved' | 'saving' | 'error'
  onlineDevices: DeviceInfo[]
}>()

const emit = defineEmits<{
  save: []
  execute: [deviceIds: string[], code: string]
  'update:content': [value: string]
}>()

const textareaRef = ref<HTMLTextAreaElement | null>(null)
const selectedDeviceIds = ref<string[]>([])

const saveStatusText = computed(() => {
  if (props.isTemp) {
    return props.tempCacheStatus === 'saving' ? '⏳ 缓存中...'
      : props.tempCacheStatus === 'error' ? '❌ 缓存失败'
      : props.isDirty ? '⚠️ 未保存' : '💾 已缓存'
  }
  return props.isDirty ? '⚠️ 未保存' : '💾 已保存'
})

const saveStatusClass = computed(() => {
  if (props.isTemp && props.tempCacheStatus === 'error') return 'error'
  if (props.isDirty) return 'dirty'
  return ''
})

// 自动全选在线设备
watch(() => props.onlineDevices, (devices) => {
  if (devices.length > 0 && selectedDeviceIds.value.length === 0) {
    selectedDeviceIds.value = devices.map(d => d.id)
  }
}, { immediate: true })

function onInput(e: Event) {
  const target = e.target as HTMLTextAreaElement
  emit('update:content', target.value)
}

function onKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key === 's') {
    e.preventDefault()
    doSave()
  }
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault()
    doExec()
  }
}

function doSave() {
  if (!props.isTemp) emit('save')
}

function doExec() {
  if (selectedDeviceIds.value.length === 0 || !props.content) return
  emit('execute', selectedDeviceIds.value, props.content)
}

// 当切换到新脚本时聚焦编辑器
watch(() => props.fileName, () => {
  nextTick(() => textareaRef.value?.focus())
})
</script>

<style scoped>
.script-editor {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.editor-header {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  border-bottom: 1px solid var(--el-border-color-light);
  gap: 8px;
  flex-shrink: 0;
}

.file-name {
  font-weight: 600;
  font-size: 13px;
}

.save-status {
  font-size: 12px;
  color: var(--el-text-color-disabled);
}

.save-status.dirty {
  color: var(--el-color-warning);
}

.save-status.error {
  color: var(--el-color-danger);
}

.editor-body {
  flex: 1;
  position: relative;
}

.code-textarea {
  width: 100%;
  height: 100%;
  border: none;
  outline: none;
  resize: none;
  padding: 12px;
  font-family: 'Cascadia Code', 'Fira Code', 'JetBrains Mono', 'Consolas', monospace;
  font-size: 13px;
  line-height: 1.6;
  tab-size: 2;
  background: var(--el-bg-color);
  color: var(--el-text-color-primary);
}

.code-textarea::placeholder {
  color: var(--el-text-color-disabled);
}

.editor-footer {
  display: flex;
  align-items: center;
  padding: 8px 12px;
  border-top: 1px solid var(--el-border-color-light);
  gap: 8px;
  flex-shrink: 0;
}

.device-select {
  flex: 1;
  min-width: 0;
}
</style>
