<template>
  <div class="work-area">
    <el-tabs v-model="activeTab" class="work-tabs">
      <el-tab-pane label="图像" name="image">
        <ImageModule />
      </el-tab-pane>
      <el-tab-pane label="代码" name="code">
        <div class="tab-placeholder">代码内容区</div>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import ImageModule from './ImageModule.vue'

const activeTab = ref('image')
</script>

<style scoped>
.work-area {
  flex: 1; background: var(--el-bg-color-page);
  display: flex; flex-direction: column;
}

.work-tabs {
  flex: 1; display: flex; flex-direction: column;
}

.work-tabs :deep(.el-tabs__header) {
  margin: 0; padding: 0 16px;
}

.work-tabs :deep(.el-tabs__content) {
  flex: 1;
}

.work-tabs :deep(.el-tab-pane) {
  height: 100%;
}

.tab-placeholder {
  height: 100%;
  display: flex; align-items: center; justify-content: center;
  color: var(--el-text-color-disabled); font-size: var(--el-font-size-base);
}
</style>
