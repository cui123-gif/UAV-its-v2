<template>
  <ViewerHome v-if="auth.role === 'viewer'" />
  <DecisionHome v-else-if="auth.role === 'decision'" />
  <AdminHome v-else-if="auth.role === 'admin'" />
  <ReviewerHome v-else-if="auth.role === 'reviewer'" />
  <RoleCockpit v-else :role="auth.role || 'viewer'" />
</template>

<script setup>
import { defineAsyncComponent } from 'vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const ViewerHome = defineAsyncComponent(() => import('./ViewerHome.vue'))
const DecisionHome = defineAsyncComponent(() => import('./DecisionHome.vue'))
const AdminHome = defineAsyncComponent(() => import('./AdminHome.vue'))
const ReviewerHome = defineAsyncComponent(() => import('./ReviewerHome.vue'))
const RoleCockpit = defineAsyncComponent(() => import('@/components/cockpit/RoleCockpit.vue'))
</script>
