<template>
  <ReportScreen v-if="auth.role === 'viewer'" />
  <RoleCockpit v-else :role="auth.role || 'viewer'" />
</template>

<script setup>
import { defineAsyncComponent } from 'vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const ReportScreen = defineAsyncComponent(() => import('./ReportScreen.vue'))
const RoleCockpit = defineAsyncComponent(() => import('@/components/cockpit/RoleCockpit.vue'))
</script>
