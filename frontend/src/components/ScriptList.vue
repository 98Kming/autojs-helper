<template>
  <div class="script-list">
    <div class="list-header">
      <el-input
        v-model="search"
        placeholder="搜索脚本"
        size="small"
        clearable
        prefix-icon="Search"
      />
    </div>

    <div class="list-body">
      <div
        class="script-item temp"
        :class="{ active: current === '__temp__' }"
        @click="$emit('select', '__temp__')"
      >
        <span class="item-icon">📄</span>
        <span class="item-name">临时脚本</span>
      </div>

      <el-divider class="list-divider" />

      <div
        v-for="s in filteredScripts"
        :key="s.name"
        class="script-item"
        :class="{ active: current === s.name }"
        @click="$emit('select', s.name)"
        @contextmenu.prevent="openContextMenu($event, s.name)"
      >
        <span class="item-icon">📄</span>
        <span class="item-name">{{ s.name }}</span>
      </div>

      <div v-if="filteredScripts.length === 0 && search" class="empty-hint">
        无匹配脚本
      </div>
    </div>

    <div class="list-footer">
      <el-button size="small" type="primary" plain @click="$emit('create')">
        + 新建脚本
      </el-button>
    </div>

    <!-- 右键菜单 -->
    <teleport to="body">
      <div
        v-if="ctxMenu.visible"
        class="ctx-menu"
        :style="{ top: ctxMenu.y + 'px', left: ctxMenu.x + 'px' }"
        @click.stop
      >
        <div class="ctx-item" @click="startRename">重命名</div>
        <div class="ctx-item danger" @click="confirmDelete">删除</div>
      </div>
    </teleport>

    <!-- 重命名对话框 -->
    <el-dialog
      v-model="renameDialog.visible"
      title="重命名脚本"
      width="360px"
      :close-on-click-modal="false"
    >
      <el-input
        v-model="renameDialog.name"
        placeholder="输入新名称"
        @keyup.enter="doRename"
      />
      <template #footer>
        <el-button @click="renameDialog.visible = false">取消</el-button>
        <el-button type="primary" @click="doRename">确认</el-button>
      </template>
    </el-dialog>

    <!-- 删除确认 -->
    <el-popconfirm
      v-if="deleteTarget"
      :title="`确认删除「${deleteTarget}」？`"
      confirm-button-text="删除"
      @confirm="doDelete"
      @cancel="deleteTarget = null"
      :visible="deleteTarget !== null"
    >
      <template #reference>
        <span style="display:none"></span>
      </template>
    </el-popconfirm>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import type { ScriptInfo } from '@/types/script'

const props = defineProps<{
  scripts: ScriptInfo[]
  current: string | null
}>()

const emit = defineEmits<{
  select: [name: string]
  create: []
  rename: [oldName: string, newName: string]
  delete: [name: string]
}>()

const search = ref('')

const filteredScripts = computed(() => {
  let list = props.scripts.filter(s => s.name !== '__temp__.js')
  if (!search.value) return list
  const q = search.value.toLowerCase()
  return list.filter(s => s.name.toLowerCase().includes(q))
})

// ---- 右键菜单 ----
const ctxMenu = ref<{ visible: boolean; x: number; y: number }>({ visible: false, x: 0, y: 0 })
const ctxTarget = ref<string | null>(null)

function openContextMenu(e: MouseEvent, name: string) {
  ctxTarget.value = name
  ctxMenu.value = { visible: true, x: e.clientX, y: e.clientY }
}

function closeCtxMenu() {
  ctxMenu.value = { visible: false, x: 0, y: 0 }
}

onMounted(() => document.addEventListener('click', closeCtxMenu))
onUnmounted(() => document.removeEventListener('click', closeCtxMenu))

// ---- 重命名 ----
const renameDialog = ref<{ visible: boolean; name: string }>({ visible: false, name: '' })

function startRename() {
  renameDialog.value = { visible: true, name: ctxTarget.value || '' }
  ctxMenu.value.visible = false
}

function doRename() {
  if (renameDialog.value.name && ctxTarget.value && renameDialog.value.name !== ctxTarget.value) {
    emit('rename', ctxTarget.value, renameDialog.value.name)
  }
  renameDialog.value.visible = false
}

// ---- 删除 ----
const deleteTarget = ref<string | null>(null)

function confirmDelete() {
  deleteTarget.value = ctxTarget.value
  ctxMenu.value.visible = false
}

function doDelete() {
  if (deleteTarget.value) {
    emit('delete', deleteTarget.value)
  }
  deleteTarget.value = null
}
</script>

<style scoped>
.script-list {
  width: 240px;
  border-right: 1px solid var(--el-border-color-light);
  display: flex;
  flex-direction: column;
  background: var(--el-bg-color);
  height: 100%;
}

.list-header {
  padding: 8px;
  flex-shrink: 0;
}

.list-body {
  flex: 1;
  overflow-y: auto;
  padding: 4px 0;
}

.script-item {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  cursor: pointer;
  font-size: 13px;
  gap: 6px;
}

.script-item:hover {
  background: var(--el-fill-color-light);
}

.script-item.active {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}

.script-item.temp {
  border-bottom: none;
}

.item-icon {
  flex-shrink: 0;
  font-size: 14px;
}

.item-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.list-divider {
  margin: 4px 0;
}

.list-footer {
  padding: 8px;
  flex-shrink: 0;
  text-align: center;
}

.list-footer .el-button {
  width: 100%;
}

.empty-hint {
  padding: 12px;
  text-align: center;
  color: var(--el-text-color-disabled);
  font-size: 12px;
}

.ctx-menu {
  position: fixed;
  z-index: 9999;
  background: var(--el-bg-color-overlay);
  border: 1px solid var(--el-border-color-light);
  border-radius: 4px;
  box-shadow: var(--el-box-shadow-light);
  padding: 4px 0;
  min-width: 120px;
}

.ctx-item {
  padding: 6px 16px;
  cursor: pointer;
  font-size: 13px;
}

.ctx-item:hover {
  background: var(--el-fill-color-light);
}

.ctx-item.danger {
  color: var(--el-color-danger);
}
</style>
