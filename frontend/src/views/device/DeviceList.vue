<template>
  <CrudTable title="设备" description="查看无人机在册状态、设备型号与续航信息，支撑任务资源调度。" :api="devicesApi" :columns="columns" :fields="fields" :can-write="auth.can('base:write')"
             empty-text="还没有无人机设备，请录入实际在册的设备台账" />
</template>

<script setup>
import CrudTable from '@/components/CrudTable.vue'
import { devicesApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
const STATUS = [
  { value: 'idle', label: '空闲' }, { value: 'flying', label: '飞行中' },
  { value: 'maintenance', label: '维护中' }, { value: 'retired', label: '已退役' },
]
const columns = [
  { prop: 'code', label: '设备编号', width: 120 },
  { prop: 'name', label: '设备名称' },
  { prop: 'model', label: '型号', width: 140 },
  { prop: 'sn', label: '序列号', width: 150 },
  { prop: 'status', label: '状态', width: 100,
    formatter: (r) => (STATUS.find((s) => s.value === r.status) || {}).label || r.status },
  { prop: 'max_endurance_min', label: '续航(分钟)', width: 110 },
]
const fields = [
  { prop: 'code', label: '设备编号', required: true },
  { prop: 'name', label: '设备名称', required: true },
  { prop: 'model', label: '型号' },
  { prop: 'sn', label: '序列号' },
  { prop: 'status', label: '状态', type: 'select', options: STATUS },
  { prop: 'max_endurance_min', label: '续航(分钟)', type: 'number' },
  { prop: 'remark', label: '备注', type: 'textarea' },
]
</script>
