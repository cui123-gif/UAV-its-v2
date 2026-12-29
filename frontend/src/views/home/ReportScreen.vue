<template>
  <div class="report-screen">
    <iframe class="report-screen__frame" src="/viewer-screen.html" title="无人机巡检态势汇报大屏" />
  </div>
</template>

<script setup>
</script>

<style scoped>
.report-screen {
  width: 100%;
  height: 100%;
  background: #02060d;
  overflow: hidden;
}

.report-screen__frame {
  display: block;
  width: 100%;
  height: 100%;
  border: 0;
  background: #02060d;
}
</style>
