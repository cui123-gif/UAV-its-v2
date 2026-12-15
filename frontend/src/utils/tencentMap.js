import { gcj02ToWgs84, wgs84ToGcj02 } from './coords'

let loading
let requestId = 0

export function loadTencentMaps(key = import.meta.env.VITE_TENCENT_MAP_KEY) {
  if (window.TMap?.Map) return Promise.resolve(window.TMap)
  if (!key?.trim()) return Promise.reject(new Error('请配置腾讯地图开发者 Key（VITE_TENCENT_MAP_KEY）'))
  if (loading) return loading

  loading = new Promise((resolve, reject) => {
    const callback = `__uavTencentMapReady${++requestId}`
    const script = document.createElement('script')
    const url = new URL('https://map.qq.com/api/gljs')
    url.search = new URLSearchParams({ v: '1.exp', key: key.trim(), callback })
    script.src = url.href
    script.async = true

    const cleanup = () => {
      clearTimeout(timeout)
      delete window[callback]
      script.onerror = null
      loading = null
    }
    const fail = () => {
      cleanup()
      script.remove()
      reject(new Error('腾讯地图加载失败，请检查网络和开发者 Key 的域名配置'))
    }
    const timeout = setTimeout(fail, 15000)
    script.onerror = fail
    window[callback] = () => {
      if (!window.TMap?.Map) return fail()
      cleanup()
      resolve(window.TMap)
    }
    document.head.append(script)
  })
  return loading
}

export const DEFAULT_MAP_CENTER = { lat: 25.04, lng: 102.71 }

export async function createTencentMap(container, { zoom, onClick } = {}) {
  const TMap = await loadTencentMaps()
  const asLatLng = ({ lat, lng }) => {
    const display = wgs84ToGcj02(lat, lng)
    return new TMap.LatLng(display.lat, display.lng)
  }
  const asStored = (latLng) => gcj02ToWgs84(latLng.getLat(), latLng.getLng())
  let map
  try {
    map = new TMap.Map(container, { center: asLatLng(DEFAULT_MAP_CENTER), zoom, viewMode: '2D' })
  } catch {
    throw new Error('腾讯地图初始化失败，请检查浏览器 WebGL 支持')
  }
  if (onClick) map.on('click', ({ latLng }) => { if (latLng) onClick(asStored(latLng)) })
  const release = []
  let popup
  let pointDragActive = false

  function closePopup() {
    popup?.close()
  }

  function openPopup(position, content) {
    popup ??= new TMap.InfoWindow({ map, position, content })
    popup.setPosition(position)
    popup.setContent(content)
    popup.open()
  }

  function makeLineLayer({ interactive = true, zIndex } = {}) {
    const layer = new TMap.MultiPolyline({ map, zIndex, disableInteractive: !interactive, enableSimplify: false })
    let entriesById = new Map()
    if (interactive) {
      layer.on('click', ({ geometry, latLng }) => {
        const entry = entriesById.get(geometry?.id)
        if (entry?.popup && latLng) openPopup(latLng, entry.popup)
      })
    }
    release.push(() => layer.destroy())
    return {
      set(entries) {
        entriesById = new Map(entries.map((entry, index) => [String(index), entry]))
        const styles = {}
        const geometries = [...entriesById.entries()].map(([id, entry]) => {
          styles[id] = new TMap.PolylineStyle({
            color: entry.color, width: entry.width, dashArray: entry.dashArray,
          })
          return { id, styleId: id, paths: entry.points.map(asLatLng) }
        })
        layer.setStyles(styles)
        layer.setGeometries(geometries)
      },
    }
  }

  class PointOverlay extends TMap.DOMOverlay {
    onInit({ entry }) {
      this.entry = entry
      this.position = asLatLng(entry.point)
    }

    createDOM() {
      const { entry } = this
      const el = document.createElement(entry.popup || entry.onClick || entry.onMove ? 'button' : 'span')
      if (el.tagName === 'BUTTON') el.type = 'button'
      const diameter = entry.size ?? 14
      Object.assign(el.style, {
        position: 'absolute', top: '0', left: '0', display: 'grid', placeItems: 'center', padding: '0',
        height: `${diameter}px`, width: `${diameter}px`, borderRadius: '50%',
        border: '1px solid #04121f', backgroundColor: entry.color, color: '#04121f',
        font: '700 11px/1 system-ui, sans-serif', opacity: entry.opacity ?? 1,
        boxShadow: entry.selected ? '0 0 0 3px rgba(233,247,255,.75)' : '',
        cursor: entry.onMove ? 'grab' : entry.popup || entry.onClick ? 'pointer' : '',
        pointerEvents: el.tagName === 'SPAN' ? 'none' : '',
      })
      el.title = entry.title || ''
      el.textContent = entry.label ?? ''
      let pointer
      let moved = false
      el.addEventListener('click', (event) => {
        event.stopPropagation()
        if (moved) { moved = false; return }
        entry.onClick?.()
        if (entry.popup) openPopup(this.position, entry.popup)
      })
      if (entry.onMove) {
        el.style.touchAction = 'none'
        el.addEventListener('pointerdown', (event) => {
          if (event.button !== 0 || pointDragActive) return
          event.stopPropagation()
          pointer = { id: event.pointerId, x: event.clientX, y: event.clientY }
          moved = false
          pointDragActive = true
          map.setDraggable(false)
          el.setPointerCapture(event.pointerId)
        })
        el.addEventListener('pointermove', (event) => {
          if (event.pointerId !== pointer?.id) return
          if (!moved && Math.hypot(event.clientX - pointer.x, event.clientY - pointer.y) < 3) return
          moved = true
          const { left, top } = container.getBoundingClientRect()
          const pixel = new TMap.Point(event.clientX - left, event.clientY - top)
          const position = map.unprojectFromContainer(pixel)
          if (!position) return
          this.position = position
          this.updateDOM()
          entry.onMove(asStored(position))
        })
        const end = (event) => {
          if (event.pointerId !== pointer?.id) return
          pointer = null
          pointDragActive = false
          map.setDraggable(true)
          if (moved) entry.onMoveEnd?.()
        }
        for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) el.addEventListener(type, end)
      }
      this.element = el
      return el
    }

    updateDOM() {
      const pixel = map.projectToContainer(this.position)
      this.element.style.transform = `translate(${pixel.getX()}px, ${pixel.getY()}px) translate(-50%, -50%)`
    }

    onDestroy() { this.setMap(null) }
  }

  function makePointLayer() {
    let overlays = []
    const clear = () => {
      for (const overlay of overlays) overlay.destroy()
      overlays = []
      if (pointDragActive) {
        pointDragActive = false
        map.setDraggable(true)
      }
    }
    release.push(clear)
    return {
      set(entries) {
        clear()
        overlays = entries.map((entry) => new PointOverlay({ map, entry, isStopPropagation: true }))
      },
    }
  }

  return {
    makeLineLayer, makePointLayer, closePopup,
    openPopup(point, content) { openPopup(asLatLng(point), content) },
    fit(points, maxZoom) {
      if (!points.length) return
      const first = asLatLng(points[0])
      const bounds = new TMap.LatLngBounds(first, first)
      for (const point of points.slice(1)) bounds.extend(asLatLng(point))
      map.fitBounds(bounds, { padding: 40, maxZoom })
    },
    destroy() {
      popup?.destroy()
      for (const dispose of release) dispose()
      map.destroy()
    },
  }
}
