<template>
  <CrudTable title="路段" description="维护道路基础台账，为航线规划、巡检任务和风险定位提供统一参照。" :api="roadsApi" :columns="columns" :fields="fields" :can-write="auth.can('base:write')"
             empty-text="还没有路段数据，请在管养单位提供的路段台账基础上录入真实路段" />
</template>

<script setup>
import CrudTable from '@/components/CrudTable.vue'
import { roadsApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
const columns = [
  { prop: 'code', label: '路段编号', width: 130 },
  { prop: 'name', label: '路段名称' },
  { prop: 'road_class', label: '技术等级', width: 100 },
  { prop: 'start_stake', label: '起点桩号', width: 110 },
  { prop: 'end_stake', label: '终点桩号', width: 110 },
  { prop: 'length_km', label: '里程(km)', width: 100 },
  { prop: 'status', label: '状态', width: 90 },
]
const fields = [
  { prop: 'code', label: '路段编号', required: true },
  { prop: 'name', label: '路段名称', required: true },
  { prop: 'road_class', label: '技术等级', type: 'select', options: [
    { value: '高速', label: '高速' }, { value: '国道', label: '国道' },
    { value: '省道', label: '省道' }, { value: '县道', label: '县道' }] },
  { prop: 'start_stake', label: '起点桩号' },
  { prop: 'end_stake', label: '终点桩号' },
  { prop: 'length_km', label: '里程(km)', type: 'number' },
  { prop: 'region', label: '所属区域' },
  { prop: 'status', label: '状态', type: 'select', options: [
    { value: 'in_use', label: '在用' }, { value: 'disabled', label: '停用' }] },
]
</script>
