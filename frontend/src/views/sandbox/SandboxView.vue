<template>
  <main class="campus-map">
    <header class="campus-head">
      <div><h1>青岛科技大学崂山校区 · 卫星地图</h1><p>松岭路99号 | 真实卫星底图与 OSM 地理数据 · 纯软件仿真，不连接飞控</p></div>
    </header>
    <div class="campus-stage">
      <div class="map-shell">
        <div ref="mapEl" class="map" aria-label="校园卫星地图"></div>
        <div v-if="imageryStatus && !imageryLoaded" class="map-notice" role="status">{{ imageryStatus }}</div>
      </div>
      <aside class="campus-panel">
        <h2>校园道路巡检演示</h2>
        <p>{{ geoStatus }}</p><p v-if="imageryStatus">{{ imageryStatus }}</p><button v-if="imageryFailed" @click="retryImagery">重新加载卫星影像</button><p v-if="error" class="error">{{ error }}</p>
        <button v-if="!campus && !loadingGeo" @click="loadGeo">重新读取真实地理数据</button>
        <label v-if="!campus && !loadingGeo">导入崂山校区 OSM JSON（离线备份）<input type="file" accept=".json,application/json" @change="importGeo"></label>
        <label>巡检道路
          <select v-model="roadId" @change="chooseRoad" :disabled="running || !roads.length">
            <option value="">请选择校园道路</option>
            <option v-for="road in roads" :key="road.id" :value="road.id">{{ road.name }} · {{ Math.round(lengthOf(road.points)) }} m</option>
          </select>
        </label>
        <p v-if="campus">道路 {{ roads.length }} 段 · 建筑轮廓 {{ campus.buildings.length }} 个</p><p>{{ businessStatus }}</p>
        <div class="telemetry"><div><small>巡检进度</small><strong>{{ percent }}%</strong></div><div><small>仿真里程</small><strong>{{ Math.round(travelled) }} m</strong></div><div><small>显示状态</small><strong>{{ running?'巡检中':percent===100?'已完成':'待机' }}</strong></div><div><small>播放速度</small><strong>{{ speed }}×</strong></div></div>
        <progress :value="percent" max="100"></progress>
        <div class="controls"><button @click="toggle" :disabled="!path.length">{{ running?'暂停':percent===100?'重新演示':'开始 / 继续' }}</button><button @click="reset" :disabled="!path.length">重置</button></div>
        <label>播放速度<select v-model.number="speed"><option :value="1">1×</option><option :value="2">2×</option><option :value="4">4×</option></select></label>
        <label>视角<select v-model="cameraMode" @change="updateView">
          <option value="overview">校园全景</option>
          <option value="follow" :disabled="!path.length">跟随无人机</option>
        </select></label>
      </aside>
    </div>
    <footer>地理数据：<a href="https://www.openstreetmap.org/way/372416289" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a> · 卫星影像：Esri World Imagery · <a href="https://www.qust.edu.cn/xxgk/kddt_.htm" target="_blank" rel="noopener noreferrer">学校官方地图</a> · 航线由真实道路折线生成，仅供仿真展示。</footer>
  </main>
</template>
<script setup>
import { computed, onMounted, onBeforeUnmount, ref, shallowRef } from 'vue'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { detectionsApi } from '@/api/business'
import { normalizeListResponse } from '@/utils/pagination'
import { CAMPUS, IMAGERY, CREDIT, fetchCampus, lengthOf, sample, parseCampus, inside } from './campusGeo'
const mapEl=ref(null)
const imageryLoaded=ref(false), imageryFailed=ref(false)
const campus=shallowRef(null), loadingGeo=ref(false), geoStatus=ref('正在读取 OSM 校园地理数据…'), imageryStatus=ref('卫星影像加载中…'), error=ref('')
const roadId=ref(''), path=shallowRef([]), travelled=ref(0), running=ref(false), speed=ref(1), cameraMode=ref('overview')
const businessPoints=shallowRef([]), businessStatus=ref('尚未读取病害定位')
const roads=computed(()=>campus.value?.roads||[]), total=computed(()=>lengthOf(path.value)), percent=computed(()=>total.value?Math.min(100,Math.floor(travelled.value/total.value*100)):0)
let map, tiles, overlays, routeLayer, marker, frame, last=0, controller, timer, disposed=false, resize
function makeLabel(text){const node=document.createElement('span');node.textContent=text;return node}
function drawMap(){
  if(!map||!campus.value)return
  overlays.clearLayers()
  L.polygon(campus.value.boundary,{color:'#34d6f3',weight:2,fillOpacity:0.04}).addTo(overlays)
  for (const b of campus.value.buildings) L.polygon(b.points,{weight:1,color:'#e0eef5',fillOpacity:0.12}).addTo(overlays)
  for (const r of roads.value) L.polyline(r.points,{color:'#8be8ff',weight:3,opacity:0.65}).addTo(overlays).on('click',()=>{if(!running.value){roadId.value=r.id;chooseRoad()}})
  for(const p of businessPoints.value) L.circleMarker(p.point,{radius:6,color:'#fff',fillColor:'#ff726a',fillOpacity:1}).addTo(overlays).bindTooltip(makeLabel(p.label))
  if(cameraMode.value==='overview')map.fitBounds(L.latLngBounds(campus.value.boundary),{padding:[35,35]})
}
async function loadBusiness(){
  if(!campus.value)return
  try{
    const result=normalizeListResponse(await detectionsApi.list({page:1,page_size:100}))
    if(disposed)return
    businessPoints.value=result.items.flatMap(row=>{
      const lat=row.image?.gps_lat,lon=row.image?.gps_lng
      if(lat==null||lon==null||!Number.isFinite(Number(lat))||!Number.isFinite(Number(lon)))return []
      const point=[Number(lat),Number(lon)]
      return inside(point,campus.value.boundary)?[{point,label:'病害 #'+row.id+' · '+(row.cls_name||row.cls||'未知类型')+'（影像位置）'}]:[]
    })
    businessStatus.value='已加载首批业务记录：校内有坐标病害 '+businessPoints.value.length+' 处（影像位置）'
    drawMap()
  }catch{businessStatus.value='真实业务病害记录暂不可用，不生成演示病害。'}
}
function applyGeo(data, source){
  campus.value=data;geoStatus.value=data.roads.length?source+'校园矢量数据已加载':'校园边界已加载，但暂无可用道路折线'
  drawMap()
  if(data.roads.length){roadId.value=data.roads[0].id;chooseRoad()}
  else {roadId.value='';chooseRoad()}
  loadBusiness()
}
async function importGeo(event){
  try{const file=event.target.files?.[0];if(!file)return;const data=JSON.parse(await file.text());applyGeo(parseCampus(data.elements||[]),'导入的 OSM ')}
  catch{error.value='无法读取符合要求的崂山校区 OSM 数据文件。'}
}
async function loadGeo(){
  if(loadingGeo.value)return
  loadingGeo.value=true;geoStatus.value='正在读取 OSM 校园边界、道路和建筑…';error.value=''
  controller=new AbortController();timer=setTimeout(()=>controller.abort(),25000)
  try {const data=await fetchCampus(controller.signal);if(disposed)return;applyGeo(data,'在线 OSM ')}
  catch {if(!disposed)geoStatus.value='OSM 暂不可用，保留真实卫星图；无真实道路数据时禁用飞行演示。'}
  finally {clearTimeout(timer);loadingGeo.value=false}
}
function chooseRoad(){
  path.value=roads.value.find(r=>r.id===roadId.value)?.points||[]
  reset()
  if(map){routeLayer.clearLayers();if(path.value.length)L.polyline(path.value,{color:'#ffdf64',weight:5}).addTo(routeLayer)}
  renderFrame()
}
function reset(){running.value=false;travelled.value=0;last=0;renderFrame()}
function toggle(){if(!path.value.length)return;if(travelled.value>=total.value)travelled.value=0;running.value=!running.value;last=0}
function tick(time){
  if(disposed)return
  if(running.value){if(last)travelled.value=Math.min(total.value,travelled.value+Math.min((time-last)/1000,0.2)*12*speed.value);if(travelled.value>=total.value)running.value=false;renderFrame()}
  last=time;frame=requestAnimationFrame(tick)
}
function renderFrame(){
  const state=sample(path.value,travelled.value)
  if(!state){marker?.remove();return}
  if(map){
    if(!marker)marker=L.circleMarker(state.point,{radius:9,color:'#fff',weight:3,fillColor:'#16dbf4',fillOpacity:1}).addTo(map)
    else marker.setLatLng(state.point).addTo(map)
    if(cameraMode.value==='follow')map.panTo(state.point,{animate:false})
  }
}
function updateView(){
  if(cameraMode.value==='overview'){
    if(campus.value) map.fitBounds(L.latLngBounds(campus.value.boundary),{padding:[35,35]})
    else map.setView(CAMPUS.center,16)
  }
  renderFrame()
}
function retryImagery(){
  imageryFailed.value=false;imageryStatus.value='卫星影像重新加载中…';tiles?.redraw()
}
onMounted(()=>{
  map=L.map(mapEl.value,{maxZoom:19}).setView(CAMPUS.center,16)
  tiles=L.tileLayer(IMAGERY,{maxZoom:19,attribution:CREDIT}).addTo(map)
  tiles.on('tileload',()=>{imageryLoaded.value=true;imageryStatus.value='';imageryFailed.value=false})
  tiles.on('tileerror',()=>{imageryFailed.value=true;imageryStatus.value=imageryLoaded.value?'部分卫星影像无法加载，请重试。':'卫星影像暂不可用，请检查网络连接或重新加载。'})
  overlays=L.layerGroup().addTo(map);routeLayer=L.layerGroup().addTo(map)
  resize=typeof ResizeObserver==='undefined'?null:new ResizeObserver(()=>map?.invalidateSize());resize?.observe(mapEl.value)
  loadGeo();frame=requestAnimationFrame(tick)
})
onBeforeUnmount(()=>{disposed=true;controller?.abort();clearTimeout(timer);cancelAnimationFrame(frame);resize?.disconnect();map?.remove()})
</script>
<style scoped>
.campus-map{display:flex;flex-direction:column;min-height:650px;height:100%;background:#081c2e;border:1px solid #21465f;border-radius:10px;overflow:hidden;color:#e6f5ff}
.campus-head{display:flex;align-items:center;justify-content:space-between;gap:14px;padding:14px 18px;border-bottom:1px solid #21465f}.campus-head h1{font-size:20px;margin:0}.campus-head p,.campus-panel p{font-size:12px;color:#a4c4d8;margin:6px 0;line-height:1.55}
.campus-stage{display:flex;flex:1;min-height:560px;position:relative}.map-shell{position:relative;flex:1;min-width:0;min-height:560px;display:flex}.map{flex:1;min-width:0;min-height:560px;background:#172e40}.map-notice{position:absolute;inset:0;display:grid;place-items:center;color:#c7e7f5;background:#081c2ecc;pointer-events:none}.campus-panel{width:275px;padding:16px;background:#0b2238;display:flex;flex-direction:column;gap:10px;border-left:1px solid #21465f}.campus-panel h2{font-size:16px;margin:0}.campus-panel label{display:grid;gap:6px;font-size:12px;color:#b5d0e0}.controls{display:flex;gap:8px;flex-wrap:wrap}button,select{color:#e5faff;background:#16405c;border:1px solid #376b87;padding:7px 10px;border-radius:5px;cursor:pointer}button:disabled{opacity:.45;cursor:not-allowed}.telemetry{display:grid;grid-template-columns:1fr 1fr;gap:7px}.telemetry div{display:grid;gap:5px;background:#102d43;padding:9px;border-radius:5px}.telemetry small{color:#9bbcd0}.telemetry strong{font-size:16px;color:#78def4}progress{width:100%;accent-color:#26c9eb}.error{color:#ffb495!important}footer{padding:8px 16px;font-size:11px;color:#95b3c7}a{color:#82ddf5}@media(max-width:850px){.campus-stage{flex-direction:column}.campus-panel{width:auto}.campus-head{align-items:flex-start;flex-direction:column}}
</style>
