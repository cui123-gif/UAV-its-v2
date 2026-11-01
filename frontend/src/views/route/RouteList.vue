<template>
  <CrudTable :api="routesApi" :columns="columns" :fields="fields" :can-write="auth.can('base:write')"
             empty-text="还没有航线。支持导入 KML 文件或手工登记航线参数（导入功能需后端开启 KML 解析扩展）">
    <template #filters>
      <el-select v-model="roadId" clearable placeholder="按路段筛选" style="width:180px"
                 @change="onRoadChange">
        <el-option v-for="r in roads" :key="r.id" :label="r.name" :value="r.id" />
      </el-select>
    </template>
  </CrudTable>
</template>

<script setup>
import { ref } from 'vue'
import CrudTable from '@/components/CrudTable.vue'
import { roadsApi, routesApi } from '@/api/business'
import { useAuthStore } from '@/stores/auth'
const auth = useAuthStore()
const roads = ref([])
const roadId = ref(null)
roadsApi.list().then((d) => (roads.value = d))
const table = ref()
function onRoadChange() { /* 列表组件内部按关键字刷新，路段筛选需后端支持 */ }
const columns = [
  { prop: 'code', label: '航线编号', width: 120 },
  { prop: 'name', label: '航线名称' },
  { prop: 'road_id', label: '关联路段ID', width: 110 },
  { prop: 'altitude_m', label: '飞行高度(m)', width: 110 },
  { prop: 'speed_ms', label: '速度(m/s)', width: 100 },
  { prop: 'distance_km', label: '航程(km)', width: 100 },
  { prop: 'waypoint_count', label: '航点数', width: 90 },
]
const fields = [
  { prop: 'code', label: '航线编号', required: true },
  { prop: 'name', label: '航线名称', required: true },
  { prop: 'road_id', label: '关联路段ID', type: 'number' },
  { prop: 'altitude_m', label: '飞行高度(m)', type: 'number' },
  { prop: 'speed_ms', label: '速度(m/s)', type: 'number' },
  { prop: 'distance_km', label: '航程(km)', type: 'number' },
  { prop: 'waypoint_count', label: '航点数', type: 'number' },
  { prop: 'kml_path', label: 'KML文件路径' },
]
</script>
