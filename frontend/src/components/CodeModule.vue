<template>
  <div class="code-module">
    <ScriptList
      :scripts="scripts"
      :current="currentScript"
      @select="onSelectScript"
      @create="onCreateScript"
      @rename="onRenameScript"
      @delete="onDeleteScript"
    />

    <div class="code-main">
      <div class="editor-pane">
        <ScriptEditor
          :file-name="currentScript"
          :content="editorContent"
          :is-temp="isTemp"
          :is-dirty="isDirty"
          :temp-cache-status="tempCacheStatus"
          :online-devices="onlineDevices"
          @update:content="onContentChange"
          @save="onSaveScript"
          @execute="onExecute"
        />
      </div>

      <div class="console-pane">
        <OutputConsole
          :outputs="outputs"
          :progress="execProgress"
          @clear="onClearOutput"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import ScriptList from './ScriptList.vue'
import ScriptEditor from './ScriptEditor.vue'
import OutputConsole from './OutputConsole.vue'
import { useTempScript } from '@/composables/useTempScript'
import type { ScriptInfo, ExecOutput } from '@/types/script'
import type { DeviceInfo } from '@/types/device'

const props = defineProps<{
  onlineDevices: DeviceInfo[]
}>()

// ---- 脚本管理 ----
const scripts = ref<ScriptInfo[]>([])
const currentScript = ref<string | null>(null)  // null = 临时脚本, name = 已保存脚本
const editorContent = ref('')
const savedContent = ref('')  // 用于比较是否修改

const isTemp = computed(() => currentScript.value === null)
const isDirty = computed(() => editorContent.value !== savedContent.value)

const { cachedContent } = useTempScript()

const TEMP_SCRIPT = '__temp__.js'
const tempCacheStatus = ref<'saved' | 'saving' | 'error'>('saved')
let tempSaveTimer: ReturnType<typeof setTimeout> | null = null
let isSaving = false

async function doTempSave() {
  const api = window.pywebview?.api
  if (!api) return
  if (isSaving) return  // 避免重复调用
  isSaving = true
  tempCacheStatus.value = 'saving'
  try {
    await api.script_save(TEMP_SCRIPT, editorContent.value, true)
    savedContent.value = editorContent.value
    cachedContent.value = editorContent.value
    tempCacheStatus.value = 'saved'
  } catch (e) {
    console.error('[CodeModule] 临时脚本缓存失败:', e)
    tempCacheStatus.value = 'error'
  } finally {
    isSaving = false
  }
}

function scheduleTempSave() {
  if (tempSaveTimer) clearTimeout(tempSaveTimer)
  tempSaveTimer = setTimeout(() => {
    doTempSave()
    tempSaveTimer = null
  }, 500)
}

async function loadTempScript() {
  const api = window.pywebview?.api
  currentScript.value = null
  // 模块级缓存跨组件生命周期保持内容，切 tab 后无需重新读取
  if (cachedContent.value !== null) {
    editorContent.value = cachedContent.value
    savedContent.value = cachedContent.value
    return
  }
  if (!api) {
    editorContent.value = ''
    savedContent.value = ''
    return
  }
  try {
    const data = await api.script_read(TEMP_SCRIPT) as { content: string | null }
    // await 期间用户可能切换到其他已保存脚本，不再覆盖
    if (currentScript.value !== null) return
    editorContent.value = data.content ?? ''
    savedContent.value = data.content ?? ''
    cachedContent.value = editorContent.value
  } catch {
    if (currentScript.value !== null) return
    editorContent.value = ''
    savedContent.value = ''
  }
}

onMounted(async () => {
  if (!window.pywebview?.api) {
    await Promise.race([
      new Promise<void>(resolve => {
        const handler = () => { window.removeEventListener('pywebviewready', handler); resolve() }
        window.addEventListener('pywebviewready', handler)
      }),
      new Promise(resolve => setTimeout(resolve, 3000)),
    ])
  }
  if (window.pywebview?.api) {
    await loadScripts()
    await loadTempScript()
  }
})

onBeforeUnmount(() => {
  if (tempSaveTimer) {
    clearTimeout(tempSaveTimer)
    tempSaveTimer = null
  }
  // doTempSave 在途时不需要重复保存
  if (isTemp.value && editorContent.value !== savedContent.value && !isSaving) {
    cachedContent.value = editorContent.value
    const api = window.pywebview?.api
    if (api) {
      api.script_save(TEMP_SCRIPT, editorContent.value, true).catch(() => {})
    }
  }
})

async function loadScripts() {
  const api = window.pywebview?.api
  if (!api) return
  try {
    scripts.value = await api.script_list() as ScriptInfo[]
  } catch (e) {
    console.error('[CodeModule] 加载脚本列表失败:', e)
  }
}

function onSelectScript(name: string) {
  if (name === '__temp__') {
    loadTempScript()
    return
  }
  loadScriptContent(name)
}

async function loadScriptContent(name: string) {
  const api = window.pywebview?.api
  if (!api) return
  try {
    const data = await api.script_read(name) as { name: string; content: string }
    currentScript.value = name
    editorContent.value = data.content
    savedContent.value = data.content
  } catch (e) {
    console.error('[CodeModule] 读取脚本失败:', e)
  }
}

async function onCreateScript() {
  const api = window.pywebview?.api
  if (!api) return
  try {
    const result = await api.script_save('新脚本.js', '') as { name: string }
    await loadScripts()
    loadScriptContent(result.name)
  } catch (e) {
    console.error('[CodeModule] 创建脚本失败:', e)
  }
}

function onContentChange(val: string) {
  editorContent.value = val
  if (isTemp.value) {
    scheduleTempSave()
  }
}

async function onSaveScript() {
  if (isTemp.value || !currentScript.value) return
  const api = window.pywebview?.api
  if (!api) return
  try {
    await api.script_save(currentScript.value, editorContent.value)
    savedContent.value = editorContent.value
    await loadScripts()
  } catch (e) {
    console.error('[CodeModule] 保存脚本失败:', e)
  }
}

async function onRenameScript(oldName: string, newName: string) {
  const api = window.pywebview?.api
  if (!api) return
  try {
    const result = await api.script_rename(oldName, newName) as { name: string }
    await loadScripts()
    if (currentScript.value === oldName) {
      loadScriptContent(result.name)
    }
  } catch (e) {
    console.error('[CodeModule] 重命名失败:', e)
  }
}

async function onDeleteScript(name: string) {
  const api = window.pywebview?.api
  if (!api) return
  try {
    await api.script_delete(name)
    await loadScripts()
    if (currentScript.value === name) {
      currentScript.value = null
      editorContent.value = ''
      savedContent.value = ''
    }
  } catch (e) {
    console.error('[CodeModule] 删除脚本失败:', e)
  }
}

// ---- 代码执行 ----
const outputs = ref<ExecOutput[]>([])
const execProgress = ref({ visible: false, done: 0, total: 0 })

async function onExecute(deviceIds: string[], code: string) {
  const api = window.pywebview?.api
  if (!api) return

  execProgress.value = { visible: true, done: 0, total: deviceIds.length }

  try {
    const results = await api.code_exec_multi(deviceIds, code) as {
      device_id: string; ip: string; result: string | null; error: string | null; elapsed_ms: number
    }[]

    for (const r of results) {
      const device = props.onlineDevices.find(d => d.id === r.device_id)
      outputs.value.push({
        deviceId: r.device_id,
        deviceName: device?.name || r.device_id,
        ip: r.ip,
        content: r.error || r.result || '(无返回)',
        isError: !!r.error,
        elapsedMs: r.elapsed_ms,
        timestamp: Date.now(),
      })
      execProgress.value.done++
    }
  } catch (e) {
    console.error('[CodeModule] 执行失败:', e)
    outputs.value.push({
      deviceId: 'system',
      deviceName: '系统',
      ip: '',
      content: `执行失败: ${e}`,
      isError: true,
      elapsedMs: 0,
      timestamp: Date.now(),
    })
    execProgress.value.done = execProgress.value.total
  }

  // 3 秒后隐藏进度
  setTimeout(() => {
    execProgress.value.visible = false
  }, 3000)
}

function onClearOutput() {
  outputs.value = []
}
</script>

<style scoped>
.code-module {
  display: flex;
  height: 100%;
  overflow: hidden;
}

.code-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.editor-pane {
  flex: 55;
  min-height: 0;
}

.console-pane {
  flex: 45;
  min-height: 0;
}
</style>
