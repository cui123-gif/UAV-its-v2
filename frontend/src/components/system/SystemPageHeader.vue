<template>
  <header class="system-page-header">
    <div class="system-page-header__copy">
      <div class="system-kicker">SYSTEM GOVERNANCE <span>/ {{ index }}</span></div>
      <h1>{{ title }}</h1>
      <p>{{ description }}</p>
    </div>
    <div class="system-page-header__side">
      <span v-if="badge" class="system-page-header__badge"><i />{{ badge }}</span>
      <slot name="actions" />
    </div>
  </header>
</template>

<script setup>
defineProps({
  index: { type: String, required: true },
  title: { type: String, required: true },
  description: { type: String, required: true },
  badge: { type: String, default: '' },
})
</script>
