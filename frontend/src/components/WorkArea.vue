<template>
  <div class="work-area">
    <el-tabs v-model="activeTab" class="work-tabs">
      <el-tab-pane label="图像" name="image">
        <ImageModule />
      </el-tab-pane>
      <el-tab-pane label="代码" name="code">
        <CodeModule :online-devices="onlineDevices" />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import ImageModule from './ImageModule.vue'
import CodeModule from './CodeModule.vue'
import type { DeviceInfo } from '@/types/device'

defineProps<{
  onlineDevices: DeviceInfo[]
}>()

const activeTab = ref('image')
</script>

<style scoped>
.work-area {
  flex: 1; background: var(--el-bg-color-page);
  display: flex; flex-direction: column;
}

.work-tabs {
  flex: 1; display: flex; flex-direction: column;
  min-height: 0;
}

.work-tabs :deep(.el-tabs__header) {
  margin: 0; padding: 0 16px;
}

.work-tabs :deep(.el-tabs__content) {
  flex: 1; overflow: hidden;
}

.work-tabs :deep(.el-tab-pane) {
  height: 100%;
}
</style>
