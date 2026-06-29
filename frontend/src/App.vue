<script setup lang="ts">
import DevicePanel from './components/DevicePanel.vue'
import WorkArea from './components/WorkArea.vue'
</script>

<template>
  <div class="app-shell">
    <DevicePanel />
    <WorkArea />
  </div>
</template>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body, #app { height: 100%; overflow: hidden; }
body { font-family: -apple-system, 'Microsoft YaHei', sans-serif; background: #12121a; color: #e0e0e0; }
</style>

<style scoped>
.app-shell { display: flex; height: 100vh; }
</style>
