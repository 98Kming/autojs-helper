<script setup lang="ts">
import { computed } from 'vue'
import DevicePanel from './components/DevicePanel.vue'
import WorkArea from './components/WorkArea.vue'
import { useDevices } from '@/composables/useDevices'

const { devices } = useDevices()
const onlineDevices = computed(() =>
  devices.value.filter(d => d.status === 'online')
)
</script>

<template>
  <div class="app-shell">
    <DevicePanel />
    <WorkArea :online-devices="onlineDevices" />
  </div>
</template>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body, #app { height: 100%; overflow: hidden; }
body {
  font-family: -apple-system, 'Microsoft YaHei', sans-serif;
  background: var(--el-bg-color-page);
  color: var(--el-text-color-primary);
}
</style>

<style scoped>
.app-shell { display: flex; height: 100vh; }
</style>
