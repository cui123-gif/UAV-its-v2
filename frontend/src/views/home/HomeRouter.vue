<template><RoleCockpit :role="auth.role || 'viewer'" /></template>

<script setup>
import { useAuthStore } from '@/stores/auth'
import RoleCockpit from '@/components/cockpit/RoleCockpit.vue'

const auth = useAuthStore()
</script>
