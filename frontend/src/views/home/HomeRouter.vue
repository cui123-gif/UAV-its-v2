<template>
  <component :is="current" />
</template>

<script setup>
import { computed } from 'vue'
import { useAuthStore } from '@/stores/auth'
import AdminHome from './AdminHome.vue'
import OperatorHome from './OperatorHome.vue'
import ReviewerHome from './ReviewerHome.vue'
import DecisionHome from './DecisionHome.vue'
import ViewerHome from './ViewerHome.vue'

const auth = useAuthStore()
const MAP = {
  admin: AdminHome, operator: OperatorHome, reviewer: ReviewerHome,
  decision: DecisionHome, viewer: ViewerHome,
}
const current = computed(() => MAP[auth.role] || ViewerHome)
</script>
