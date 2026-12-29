<template>
  <section class="tech-panel" :class="{ compact }">
    <header v-if="title" class="tech-panel__header">
      <span class="tech-panel__pulse" />
      <h3>{{ title }}</h3>
      <slot name="actions" />
    </header>
    <div class="tech-panel__body"><slot /></div>
  </section>
</template>

<script setup>
defineProps({ title: { type: String, default: '' }, compact: Boolean })
</script>
