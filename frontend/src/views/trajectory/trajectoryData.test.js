import { describe, expect, it } from 'vitest'

import {
  actionLabel, buildTrajectoryPoints, cleanTrack, pointAlongTrack, trackMetrics,
} from './trajectoryData'

describe('flight trajectory data', () => {
  it('normalizes annotated waypoints and GeoJSON coordinates while dropping invalid entries', () => {
    const track = cleanTrack([
      { lat: 30.6, lng: 104.0, alt_m: 120, action: 'photo', dwell_s: 5, note: '桥头' },
      [104.01, 30.61, 135],
      { lat: null, lng: 104.02 },
      { lat: 95, lng: 104.02 },
      'bad',
    ])

    expect(track).toEqual([
      { lat: 30.6, lng: 104.0, alt_m: 120, action: 'photo', dwell_s: 5, note: '桥头' },
      { lat: 30.61, lng: 104.01, alt_m: 135 },
    ])
    expect(actionLabel('photo')).toBe('拍照')
  })

  it('interpolates position and altitude along the track by distance fraction', () => {
    const track = [
      { lat: 30, lng: 104, alt_m: 100, action: 'transit' },
      { lat: 30, lng: 104.01, alt_m: 140, action: 'photo' },
    ]
    const metrics = trackMetrics(track)
    expect(metrics.distanceKm).toBeGreaterThan(0.9)
    expect(metrics.distanceKm).toBeLessThan(1.05)
    expect(metrics.maxAlt).toBe(140)
    expect(metrics.fractions).toEqual([0, 1])

    const middle = pointAlongTrack(track, 0.5, metrics)
    expect(middle.lng).toBeCloseTo(104.005, 5)
    expect(middle.lat).toBeCloseTo(30, 5)
    expect(middle.alt_m).toBeCloseTo(120, 5)
    expect(middle.waypointIndex).toBe(0)

    const end = pointAlongTrack(track, 1, metrics)
    expect(end).toMatchObject({ lat: 30, lng: 104.01, alt_m: 140, waypointIndex: 1 })
    expect(pointAlongTrack([], 0.5)).toBeNull()
  })

  it('uses detection GPS points first and falls back to task images without detection GPS', () => {
    const detections = [
      { id: 7, cls_name: '坑槽', level: 3, conf: 0.91, road_name: 'S106',
        image: { gps_lat: 30.6, gps_lng: 104.0, shoot_time: '2026-12-16T09:30:00' } },
      { id: 8, cls: '落石', image: { gps_lat: null, gps_lng: 104.1 } },
    ]
    const points = buildTrajectoryPoints({ images: [{ id: 1, gps_lat: 31, gps_lng: 105 }] }, detections)
    expect(points).toEqual([
      expect.objectContaining({ id: 'detection-7', title: '坑槽', level: 3, lat: 30.6, lng: 104.0, detail: 'S106' }),
    ])

    const fallback = buildTrajectoryPoints({
      images: [
        { id: 2, filename: 'DJI_0002.JPG', gps_lat: 30.61, gps_lng: 104.02, shoot_time: '2026-12-16T09:31:00' },
        { id: 3, filename: 'no-gps.jpg', gps_lat: null, gps_lng: null },
      ],
    }, [{ id: 9, image: { gps_lat: null, gps_lng: null } }])
    expect(fallback).toEqual([
      expect.objectContaining({ id: 'image-2', title: 'DJI_0002.JPG', lat: 30.61, lng: 104.02, level: null }),
    ])
  })
})
