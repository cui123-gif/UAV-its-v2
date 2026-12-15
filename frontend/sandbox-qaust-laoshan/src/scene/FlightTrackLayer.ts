import * as THREE from 'three';
import type { AtmosphereState } from './Atmosphere';

export interface FlightTrack {
  id: string;
  code: string;
  name: string;
  road: string;
  device: string;
  operator: string;
  date: string;
  status: 'completed' | 'running';
  detections: number;
  color: string;
  duration: number;
  distance: number;
  /** [x, y, z] 沙盘本地坐标（米） */
  path: [number, number, number][];
  /** 每个点对应的相对秒数 */
  times: number[];
}

export interface FlightTracksData {
  flights: FlightTrack[];
}

/** 无人机 3D 飞行轨迹图层。 */
export class FlightTrackLayer {
  readonly group = new THREE.Group();

  private tracks: FlightTrack[] = [];
  private curves: THREE.CatmullRomCurve3[] = [];
  private lineGroups: THREE.Group[] = [];
  private glowMats: THREE.MeshBasicMaterial[] = [];
  private coreMats: THREE.MeshBasicMaterial[] = [];
  private droneGroup = new THREE.Group();
  private droneLight = new THREE.PointLight(0xffffff, 0, 90, 2);
  private activeIndex = -1;
  private droneMarkers: THREE.Mesh[] = [];

  constructor(data: FlightTracksData) {
    this.tracks = data.flights || [];
    this.group.name = 'flight-tracks';

    for (let i = 0; i < this.tracks.length; i++) {
      const f = this.tracks[i];
      const color = new THREE.Color(f.color);
      const pts = f.path.map((p) => new THREE.Vector3(p[0], p[1], p[2]));
      const curve = new THREE.CatmullRomCurve3(pts);
      this.curves.push(curve);

      const segs = Math.min(260, Math.max(48, Math.floor(f.distance / 6)));
      const g = new THREE.Group();

      const glowMat = new THREE.MeshBasicMaterial({
        color, transparent: true, opacity: 0.30,
        blending: THREE.AdditiveBlending, depthWrite: false
      });
      const coreMat = new THREE.MeshBasicMaterial({
        color, transparent: true, opacity: 0.95, depthWrite: false
      });
      const glow = new THREE.Mesh(new THREE.TubeGeometry(curve, segs, 4.5, 6, false), glowMat);
      const core = new THREE.Mesh(new THREE.TubeGeometry(curve, segs, 1.8, 5, false), coreMat);
      g.add(glow, core);
      this.glowMats.push(glowMat);
      this.coreMats.push(coreMat);

      // 起点/终点标记
      const markerMat = new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.9 });
      const start = new THREE.Mesh(new THREE.OctahedronGeometry(4.2), markerMat);
      start.position.copy(pts[0]);
      const end = new THREE.Mesh(new THREE.ConeGeometry(3.5, 9, 4), markerMat);
      end.position.copy(pts[pts.length - 1]);
      end.rotation.z = Math.PI;
      g.add(start, end);

      this.lineGroups.push(g);
      this.group.add(g);
    }

    this.buildDrone();
    this.group.add(this.droneGroup);
    this.group.add(this.droneLight);
    this.showAll();
  }

  private buildDrone(): void {
    // 机身
    const bodyMat = new THREE.MeshStandardMaterial({
      color: 0x1a2638, metalness: 0.65, roughness: 0.35
    });
    const accentMat = new THREE.MeshStandardMaterial({
      color: 0x25d9ff, emissive: 0x25d9ff, emissiveIntensity: 0.8, metalness: 0.4, roughness: 0.3
    });
    const body = new THREE.Mesh(new THREE.BoxGeometry(7, 2.6, 9), bodyMat);
    body.castShadow = true;
    const nose = new THREE.Mesh(new THREE.ConeGeometry(2.2, 5, 8), accentMat);
    nose.rotation.x = Math.PI / 2;
    nose.position.z = 6.5;
    this.droneGroup.add(body, nose);

    // 四旋翼
    const armMat = new THREE.MeshStandardMaterial({ color: 0x334155, metalness: 0.6, roughness: 0.4 });
    const rotorMat = new THREE.MeshBasicMaterial({
      color: 0x9fecff, transparent: true, opacity: 0.55, side: THREE.DoubleSide
    });
    const arms: [number, number][] = [[-6, -6], [6, -6], [-6, 6], [6, 6]];
    for (const [x, z] of arms) {
      const arm = new THREE.Mesh(new THREE.BoxGeometry(1, 0.9, 1), armMat);
      arm.position.set(x, 0.4, z);
      arm.scale.set(Math.abs(x), 1, Math.abs(z));
      this.droneGroup.add(arm);
      const rotor = new THREE.Mesh(new THREE.RingGeometry(2.4, 3.2, 24), rotorMat);
      rotor.rotation.x = -Math.PI / 2;
      rotor.position.set(x * 1.55, 1, z * 1.55);
      this.droneGroup.add(rotor);
      this.droneMarkers.push(rotor);
    }

    // 底部探照光锥
    const beam = new THREE.Mesh(
      new THREE.ConeGeometry(6, 26, 16, 1, true),
      new THREE.MeshBasicMaterial({
        color: 0x25d9ff, transparent: true, opacity: 0.10,
        side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending
      })
    );
    beam.position.y = -14;
    beam.rotation.x = Math.PI;
    this.droneGroup.add(beam);
    this.droneGroup.scale.setScalar(1.6);
    this.droneGroup.visible = false;
  }

  get count(): number { return this.tracks.length; }
  get active(): number { return this.activeIndex; }

  getTrack(index: number): FlightTrack | undefined { return this.tracks[index]; }

  /** 仅显示指定轨迹（其余淡化），并设置无人机颜色。 */
  showOnly(index: number): void {
    this.activeIndex = index;
    for (let i = 0; i < this.lineGroups.length; i++) {
      const active = i === index;
      this.lineGroups[i].visible = active;
    }
    if (index >= 0 && this.tracks[index]) {
      const c = new THREE.Color(this.tracks[index].color);
      (this.droneGroup.children[1] as THREE.Mesh).material = new THREE.MeshStandardMaterial({
        color: c, emissive: c, emissiveIntensity: 0.9
      });
      this.droneLight.color.copy(c);
    }
  }

  showAll(): void {
    this.activeIndex = -1;
    this.lineGroups.forEach((g) => { g.visible = true; });
  }

  /** 按轨迹进度 t∈[0,1] 返回无人机世界坐标与朝向。 */
  sample(index: number, t: number): { position: THREE.Vector3; heading: number } {
    const curve = this.curves[index];
    const clamped = THREE.MathUtils.clamp(t, 0, 1);
    const position = curve.getPointAt(clamped);
    const tangent = curve.getTangentAt(clamped);
    const heading = Math.atan2(tangent.x, tangent.z);
    return { position, heading };
  }

  /** 把无人机放到进度 t 处。 */
  setProgress(index: number, t: number): THREE.Vector3 {
    if (index < 0 || index >= this.curves.length) return new THREE.Vector3();
    this.showOnly(index);
    const { position, heading } = this.sample(index, t);
    this.droneGroup.visible = true;
    this.droneGroup.position.copy(position);
    this.droneGroup.rotation.y = heading;
    this.droneLight.position.copy(position).add(new THREE.Vector3(0, 2, 0));
    return position;
  }

  hideDrone(): void {
    this.droneGroup.visible = false;
    this.droneLight.intensity = 0;
  }

  update(atmo: AtmosphereState, elapsed: number): void {
    // 夜间增强轨迹发光，与模板其他系统保持一致
    const lit = THREE.MathUtils.clamp(
      atmo.nightFactor * 1.15 + atmo.duskFactor * 0.35, 0, 1.25
    );
    for (let i = 0; i < this.glowMats.length; i++) {
      this.glowMats[i].opacity = 0.20 + lit * 0.38;
      this.coreMats[i].opacity = 0.55 + lit * 0.42;
    }
    // 旋翼转动
    this.droneMarkers.forEach((m, i) => {
      m.rotation.z = elapsed * (i % 2 === 0 ? 1 : -1) * 14;
    });
    this.droneLight.intensity = this.droneGroup.visible ? 0.55 + lit * 0.9 : 0;
  }
}
