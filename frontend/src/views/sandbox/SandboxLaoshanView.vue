<template>
  <main class="sandbox-view">
    <iframe class="sandbox-view__frame" src="/sandbox-laoshan/index.html" title="青岛科技大学崂山校区 无人机巡检 3D 沙盘" />
  </main>
</template>

<script setup>
</script>

<style scoped>
.sandbox-view {
  width: 100%;
  height: 100%;
  min-height: 640px;
  background: #0b1a2b;
  overflow: hidden;
}

.sandbox-view__frame {
  display: block;
  width: 100%;
  height: 100%;
  border: 0;
  background: #0b1a2b;
}
</style>