<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  selectedCount: number
  onlineCount: number
  offlineCount: number
}>()

const emit = defineEmits<{
  batchConnect: []
  batchDisconnect: []
  batchRemove: []
}>()

const visible = computed(() => props.selectedCount > 0)
</script>

<template>
  <div v-if="visible" class="batch-bar">
    <span class="batch-label">📦 已选 {{ selectedCount }} 台（在线 {{ onlineCount }} / 离线 {{ offlineCount }}）</span>
    <div class="batch-buttons">
      <el-button size="small" type="primary" :disabled="offlineCount === 0" @click="emit('batchConnect')">
        连接
      </el-button>
      <el-button size="small" :disabled="onlineCount === 0" @click="emit('batchDisconnect')">
        断开
      </el-button>
      <el-button size="small" type="danger" @click="emit('batchRemove')">
        删除
      </el-button>
    </div>
  </div>
</template>

<style scoped>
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
</style>
