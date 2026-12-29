// WGS84 location from OSM way 372416289 (QUST Laoshan, Songling Rd).
export const CAMPUS = { center: [36.12093, 120.47426], id: 372416289, bounds: [[36.115,120.467],[36.127,120.481]] }
export const IMAGERY = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
export const CREDIT = 'Esri, Maxar, Earthstar Geographics · © OpenStreetMap contributors'
const radians = Math.PI / 180
export function distance(a,b) {
  const x = Math.sin((b[0]-a[0])*radians/2)**2 + Math.cos(a[0]*radians)*Math.cos(b[0]*radians)*Math.sin((b[1]-a[1])*radians/2)**2
  return 6371008.8*2*Math.asin(Math.min(1,Math.sqrt(x)))
}
export function lengthOf(points) { return points.slice(1).reduce((sum,p,i)=>sum+distance(points[i],p),0) }
export function sample(points, meters) {
  if (points.length < 2) return null
  let d = Math.max(0,meters)
  for (let i=1;i<points.length;i++) {
    const a=points[i-1], b=points[i], len=distance(a,b)
    if (d<=len || i===points.length-1) {
      const f=len ? Math.min(1,d/len):0
      return { point:[a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f], heading:Math.atan2((b[1]-a[1])*Math.cos(a[0]*radians),b[0]-a[0]) }
    }
    d-=len
  }
}
export function inside(point, polygon) {
  let hit=false
  for(let i=0,j=polygon.length-1;i<polygon.length;j=i++) {
    const a=polygon[i],b=polygon[j]
    if ((a[0]>point[0]) !== (b[0]>point[0]) && point[1]<(b[1]-a[1])*(point[0]-a[0])/(b[0]-a[0])+a[1]) hit=!hit
  }
  return hit
}
export function parseCampus(elements) {
  const coords=e=>(e.geometry||[]).map(p=>[p.lat,p.lon]).filter(p=>p.every(Number.isFinite))
  const boundary=coords(elements.find(e=>e.type==='way' && e.id===CAMPUS.id)||{})
  if(boundary.length<4 || !boundary.every(p=>p[0]>=CAMPUS.bounds[0][0] && p[0]<=CAMPUS.bounds[1][0] && p[1]>=CAMPUS.bounds[0][1] && p[1]<=CAMPUS.bounds[1][1])) throw Error('OSM 校园边界尚不可用或超出校区范围')
  const roads=[], buildings=[]
  for(const e of elements) {
    const tags=e.tags||{}, points=coords(e)
    if(e.type!=='way'||e.id===CAMPUS.id)continue
    if(tags.highway && !['construction','proposed','motorway','trunk','primary','secondary','steps'].includes(tags.highway)) {
      let segment=[]
      const finish=()=>{if(segment.length>1 && lengthOf(segment)>15)roads.push({id:e.id+'-'+roads.length,name:tags.name||'校园道路（OSM 未命名）',points:segment});segment=[]}
      for(const p of points) {if(inside(p,boundary))segment.push(p);else finish()}
      finish()
    }
    if(tags.building && points.length>=4 && points.some(p=>inside(p,boundary))) {
      const raw=String(tags.height||'').trim()
      const height=/^\d+(\.\d+)?( m)?$/.test(raw)?parseFloat(raw):null
      const floorValue=String(tags['building:levels']||'').trim()
      const levels=/^\d+(\.\d+)?$/.test(floorValue)?Number(floorValue):null
      buildings.push({id:e.id,name:tags.name||'建筑',points,height:height>0?height:null,levels:levels>0?levels:null})
    }
  }
  return {boundary,roads:roads.sort((a,b)=>lengthOf(b.points)-lengthOf(a.points)),buildings}
}
export async function fetchCampus(signal) {
  const query='[out:json][timeout:20];(way(372416289);way["highway"](36.115,120.467,36.127,120.481);way["building"](36.115,120.467,36.127,120.481););out geom;'
  const response=await fetch('https://overpass-api.de/api/interpreter?data='+encodeURIComponent(query),{signal})
  if(!response.ok)throw Error('OSM 数据请求失败')
  return parseCampus((await response.json()).elements||[])
}
