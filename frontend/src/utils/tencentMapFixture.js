import { wgs84ToGcj02 } from './coords'

export const displayCoordinate = (lat, lng) => {
  const point = wgs84ToGcj02(lat, lng)
  return [point.lat, point.lng]
}

export function makeTencentMapsFixture() {
  const maps = []

  class LatLng {
    constructor(lat, lng) { this.lat = lat; this.lng = lng }
    getLat() { return this.lat }
    getLng() { return this.lng }
  }

  class LatLngBounds {
    constructor(first) { this.points = [[first.lat, first.lng]] }
    extend(point) { this.points.push([point.lat, point.lng]) }
  }

  class Point {
    #x
    #y
    constructor(x, y) { this.#x = x; this.#y = y }
    getX() { return this.#x }
    getY() { return this.#y }
  }

  class TencentMap {
    constructor(container, options) {
      this.container = container
      this.options = options
      this.listeners = {}
      this.lines = []
      this.points = []
      this.popups = []
      this.fit = []
      this.draggable = true
      maps.push(this)
    }
    on(event, listener) { this.listeners[event] = listener }
    fitBounds(bounds, options) { this.fit.push({ bounds, options }) }
    setDraggable(value) { this.draggable = value }
    projectToContainer({ lat, lng }) { return new Point(lng * 1000, lat * 1000) }
    unprojectFromContainer(point) { return new LatLng(point.getY() / 1000, point.getX() / 1000) }
    destroy() { this.destroyed = true }
  }

  class MultiPolyline {
    constructor({ map }) { map.lines.push(this); this.geometries = [] }
    setStyles(styles) { this.styles = styles }
    setGeometries(geometries) { this.geometries = geometries }
    on(event, listener) { this[event] = listener }
    destroy() { this.geometries = [] }
  }

  class PolylineStyle {
    constructor(options) { Object.assign(this, options) }
  }

  class DOMOverlay {
    constructor(options) {
      this.map = options.map
      this.onInit(options)
      this.el = this.createDOM()
      this.el.setPointerCapture = () => {}
      this.map.points.push(this)
      this.map.container.append(this.el)
      this.updateDOM()
    }
    destroy() {
      this.onDestroy()
      this.el.remove()
      this.destroyed = true
    }
    setMap(map) { this.map = map }
  }

  class InfoWindow {
    constructor({ map }) { map.popups.push(this) }
    setPosition(position) { this.position = position }
    setContent(content) { this.content = content }
    open() { this.isOpen = true }
    close() { this.isOpen = false }
    destroy() { this.close() }
  }

  return {
    sdk: { Map: TencentMap, LatLng, LatLngBounds, Point, MultiPolyline, PolylineStyle, DOMOverlay, InfoWindow },
    maps,
    get map() { return maps.at(-1) },
    paths(color) {
      return this.map.lines.flatMap(({ geometries, styles, click }) => geometries.map((geometry) => ({
        geometry, click, style: styles[geometry.styleId],
        coordinates: geometry.paths.map(({ lat, lng }) => [lat, lng]),
      }))).filter((line) => color === undefined || line.style.color === color)
    },
    points() { return this.map.points.filter((point) => !point.destroyed) },
    clickMap(lat, lng) { this.map.listeners.click({ latLng: new LatLng(...displayCoordinate(lat, lng)) }) },
    pointer(point, type, lat, lng) {
      const [displayLat, displayLng] = displayCoordinate(lat, lng)
      const event = new MouseEvent(type, { button: 0, clientX: displayLng * 1000, clientY: displayLat * 1000 })
      Object.defineProperty(event, 'pointerId', { value: 1 })
      point.el.dispatchEvent(event)
    },
  }
}
