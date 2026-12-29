import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

// Same geographic coordinates and imagery as the route overview.
export function createImageryMap(container, { zoom, onClick, center }) {
  const map = L.map(container).setView(center, zoom)
  const tiles = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 19, attribution: '&copy; Esri, Maxar, Earthstar Geographics',
  }).addTo(map)
  let loaded = false
  const warning = L.DomUtil.create('div', 'imagery-warning', container)
  warning.style.cssText = 'position:absolute;z-index:500;left:12px;bottom:24px;background:white;color:#334155;padding:4px 8px;pointer-events:none'
  warning.textContent = '卫星影像加载中'
  tiles.on('tileerror', () => {
    if (!loaded) warning.textContent = '卫星底图暂不可用，请检查网络连接'
  })
  tiles.on('tileload', () => { loaded = true; warning.remove() })
  if (onClick) map.on('click', ({ latlng }) => onClick({ lat: latlng.lat, lng: latlng.lng }))

  function marker(entry) {
    const size = entry.size || 14
    const dot = document.createElement('span')
    dot.textContent = entry.label ?? ''
    Object.assign(dot.style, {
      display: 'grid', placeItems: 'center', width: '100%', height: '100%',
      borderRadius: '50%', backgroundColor: entry.color, color: '#04121f',
      border: '1px solid #04121f', font: '700 11px system-ui',
      boxShadow: entry.selected ? '0 0 0 3px white' : '',
    })
    const point = L.marker(entry.point, {
      icon: L.divIcon({ className: 'inspection-marker', html: dot, iconSize: [size, size] }),
      opacity: entry.opacity ?? 1, title: entry.title || '', draggable: !!entry.onMove,
    })
    if (entry.onClick) point.on('click', entry.onClick)
    if (entry.onMove) point.on('drag', () => {
      const { lat, lng } = point.getLatLng()
      entry.onMove({ lat, lng })
    }).on('dragend', () => entry.onMoveEnd?.())
    return point
  }

  function layer(make) {
    const group = L.layerGroup().addTo(map)
    return {
      set(entries) {
        group.clearLayers()
        for (const entry of entries) {
          const item = make(entry)
          if (entry.popup) item.bindPopup(entry.popup)
          group.addLayer(item)
        }
      },
    }
  }
  const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => map.invalidateSize())
  observer?.observe(container)
  return {
    makePointLayer: () => layer(marker),
    makeLineLayer: () => layer(entry => L.polyline(entry.points, {
      color: entry.color, weight: entry.width, dashArray: entry.dashArray?.join(' '),
      bubblingMouseEvents: !entry.popup,
    })),
    closePopup: () => map.closePopup(),
    openPopup: (point, content) => map.openPopup(content, point),
    fit(points, maxZoom) {
      if (points.length) map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: maxZoom ?? 18 })
    },
    destroy() { observer?.disconnect(); warning.remove(); map.remove() },
  }
}
