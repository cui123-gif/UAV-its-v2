import { describe, expect, it } from 'vitest'
import { CAMPUS, lengthOf, sample, parseCampus } from './campusGeo'
import source from './SandboxView.vue?raw'
describe('崂山校区校园卫星地图', () => {
  it('只保留崂山校区，不引用旧虚拟场景', () => {
    expect(source).toContain('青岛科技大学崂山校区')
    expect(source).not.toContain('/sandbox/index.html')
    expect(source).not.toContain('五四广场')
    expect(source).not.toContain('三维沙盘')
    expect(source).not.toContain('模拟机载视角')
    expect(source).toContain('跟随无人机')
    expect(source).not.toContain('三维建筑图层')
    expect(source).not.toContain('/campus-3d/')
    expect(source).not.toContain('<iframe')
    expect(source).toContain('重新加载卫星影像')
    expect(source).toContain('L.tileLayer(IMAGERY')
    expect(CAMPUS.id).toBe(372416289)
    expect(CAMPUS.center).toEqual([36.12093, 120.47426])
  })
  it('仅在真实边界内的道路上生成仿真路线，不生成虚构建筑高度', () => {
    const geom = points => points.map(([lat,lon]) => ({lat,lon}))
    const boundary = [[36.12,120.47],[36.12,120.48],[36.126,120.48],[36.126,120.47],[36.12,120.47]]
    const roads = [[36.121,120.472],[36.122,120.473],[36.123,120.474]]
    const result = parseCampus([
      {type:'way',id:CAMPUS.id,geometry:geom(boundary)},
      {type:'way',id:1,tags:{highway:'service'},geometry:geom(roads)},
      {type:'way',id:2,tags:{highway:'service'},geometry:geom([[36.14,120.48],[36.15,120.49]])},
      {type:'way',id:3,tags:{building:'yes'},geometry:geom([roads[0],roads[1],roads[2],roads[0]])},
      {type:'way',id:4,tags:{building:'yes','building:levels':'5'},geometry:geom([roads[0],roads[1],roads[2],roads[0]])},
      {type:'way',id:5,tags:{building:'yes',height:'18 m'},geometry:geom([roads[0],roads[1],roads[2],roads[0]])},
    ])
    expect(result.roads).toHaveLength(1)
    expect(result.roads[0].points).toEqual(roads)
    expect(result.buildings[0].height).toBeNull()
    expect(result.buildings[0].levels).toBeNull()
    expect(result.buildings[1]).toMatchObject({height:null,levels:5})
    expect(result.buildings[2]).toMatchObject({height:18,levels:null})
    expect(sample(roads,0).point).toEqual(roads[0])
    expect(sample(roads,lengthOf(roads)).point[0]).toBeCloseTo(roads[2][0])
    expect(()=>parseCampus([])).toThrow()
  })
})
