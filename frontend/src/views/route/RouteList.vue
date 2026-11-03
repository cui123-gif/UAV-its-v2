<template>
  <CrudTable title="航线" description="管理飞行高度、速度、里程与关联路段，形成可复用的巡检航线台账。" :api="routesApi" :columns="columns" :fields="fields" :filters="routeFilters" :can-write="auth.can('base:write')"
             empty-text="还没有航线，请点击新增登记实际航线参数">
    <template #filters>
      <el-select v-model="roadId" clearable placeholder="按路段筛选" style="width:180px">
        <el-option v-for="r in roads" :key="r.id" :label="r.name" :value="r.id" />
      </el-select>
    </template>
  </CrudTable>
</template>

<script setup>
import { computed, ref } from 'vue'
import CrudTable from '@/components/CrudTable.vue'
import { roadsApi, routesApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
const roads = ref([])
const roadId = ref(null)
roadsApi.list().then((d) => (roads.value = d)).catch(() => {})
const routeFilters = computed(() => roadId.value ? { road_id: roadId.value } : {})
const columns = [
  { prop: 'code', label: '航线编号', width: 120 },
  { prop: 'name', label: '航线名称' },
  { prop: 'road_id', label: '关联路段ID', width: 110 },
  { prop: 'altitude_m', label: '飞行高度(m)', width: 110 },
  { prop: 'speed_ms', label: '速度(m/s)', width: 100 },
  { prop: 'distance_km', label: '航程(km)', width: 100 },
  { prop: 'waypoint_count', label: '航点数', width: 90 },
]
const fields = computed(() => [
  { prop: 'code', label: '航线编号', required: true },
  { prop: 'name', label: '航线名称', required: true },
  { prop: 'road_id', label: '关联路段', type: 'select', options: roads.value.map((r) => ({ value: r.id, label: r.name })) },
  { prop: 'altitude_m', label: '飞行高度(m)', type: 'number' },
  { prop: 'speed_ms', label: '速度(m/s)', type: 'number' },
  { prop: 'distance_km', label: '航程(km)', type: 'number' },
  { prop: 'waypoint_count', label: '航点数', type: 'number' },
  { prop: 'remark', label: '备注', type: 'textarea' },
])
</script>
