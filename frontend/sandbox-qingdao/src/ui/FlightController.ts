import type { FlightTrack, FlightTracksData } from '../scene/FlightTrackLayer';

export interface FlightCallbacks {
  onSelect: (index: number, flyTo: boolean) => void;
  onProgress: (index: number, t: number) => void;
  onToggleFollow: (active: boolean) => void;
}

/** 飞行轨迹回放面板控制器：任务列表、播放控制、进度条、时间显示。 */
export class FlightController {
  private tracks: FlightTrack[];
  private cb: FlightCallbacks;
  private index = 0;
  private t = 0;
  private playing = false;
  private following = false;
  private speed = 1;

  private listEl = document.getElementById('flight-list') as HTMLElement;
  private playBtn = document.getElementById('btn-flight-play') as HTMLButtonElement;
  private followBtn = document.getElementById('btn-flight-follow') as HTMLButtonElement;
  private slider = document.getElementById('flight-slider') as HTMLInputElement;
  private timeEl = document.getElementById('flight-time') as HTMLElement;
  private roadEl = document.getElementById('flight-road') as HTMLElement;
  private deviceEl = document.getElementById('flight-device') as HTMLElement;
  private statusEl = document.getElementById('flight-status') as HTMLElement;
  private chips: HTMLButtonElement[] = [];

  constructor(data: FlightTracksData, cb: FlightCallbacks) {
    this.tracks = data.flights || [];
    this.cb = cb;
    this.buildList();
    this.bind();
    // 支持 ?flight=N&autoplay=1 直接播放指定飞行（便于集成演示）
    const params = new URLSearchParams(window.location.search);
    const autoplay = params.get('autoplay') === '1';
    const requested = Number(params.get('flight'));
    const start = Number.isInteger(requested) && requested >= 0 && requested < this.tracks.length ? requested : 0;
    if (start !== 0 || autoplay) {
      this.select(start, autoplay);
      if (autoplay) this.playing = true;
      this.syncPlayBtn();
    } else {
      // 初始只高亮第一条，不主动飞向无人机（默认展示沙盘全景）
      this.index = 0;
      this.chips[0]?.classList.add('is-active');
      this.updateInfo();
      this.cb.onSelect(0, false);
    }
  }

  private buildList(): void {
    this.listEl.innerHTML = '';
    this.tracks.forEach((f, i) => {
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.className = 'flight-chip';
      chip.innerHTML = `<span class="flight-chip-dot" style="background:${f.color}"></span><span>${f.code}</span>`;
      chip.title = `${f.name} · ${f.date} · ${f.detections} 处病害`;
      chip.addEventListener('click', () => this.select(i, true));
      this.listEl.appendChild(chip);
      this.chips.push(chip);
    });
  }

  private bind(): void {
    this.playBtn?.addEventListener('click', () => this.togglePlay());
    this.followBtn?.addEventListener('click', () => this.toggleFollow());
    this.slider?.addEventListener('input', () => {
      this.t = Number(this.slider.value);
      this.playing = false;
      this.syncPlayBtn();
      this.cb.onProgress(this.index, this.t);
      this.updateInfo();
    });
  }

  get current(): number { return this.index; }
  get progress(): number { return this.t; }
  get isPlaying(): boolean { return this.playing; }
  get isFollowing(): boolean { return this.following; }
  get activeTrack(): FlightTrack | undefined { return this.tracks[this.index]; }

  select(index: number, flyTo = false): void {
    if (index < 0 || index >= this.tracks.length) return;
    this.index = index;
    this.t = 0;
    this.playing = false;
    this.chips.forEach((c, i) => c.classList.toggle('is-active', i === index));
    this.slider.value = '0';
    this.syncPlayBtn();
    this.cb.onSelect(index, flyTo);
    this.cb.onProgress(index, 0);
    this.updateInfo();
  }

  togglePlay(): void {
    if (this.t >= 1) this.t = 0;
    this.playing = !this.playing;
    this.syncPlayBtn();
  }

  toggleFollow(): void {
    this.following = !this.following;
    this.followBtn?.classList.toggle('is-playing', this.following);
    if (this.followBtn) this.followBtn.textContent = this.following ? '◉ 跟随中' : '◎ 跟随';
    this.cb.onToggleFollow(this.following);
  }

  stopFollow(): void {
    if (!this.following) return;
    this.following = false;
    this.followBtn?.classList.remove('is-playing');
    if (this.followBtn) this.followBtn.textContent = '◎ 跟随';
    this.cb.onToggleFollow(false);
  }

  /** 每帧推进播放进度，返回是否发生了变化。 */
  update(dt: number): boolean {
    if (!this.playing) return false;
    const f = this.tracks[this.index];
    if (!f || f.duration <= 0) return false;
    this.t += (dt * this.speed) / f.duration;
    if (this.t >= 1) {
      this.t = 1;
      this.playing = false;
      this.syncPlayBtn();
    }
    this.slider.value = String(this.t);
    this.updateInfo();
    return true;
  }

  private syncPlayBtn(): void {
    if (!this.playBtn) return;
    this.playBtn.classList.toggle('is-playing', this.playing);
    this.playBtn.textContent = this.playing ? '❚❚ 暂停' : '▶ 播放';
  }

  private formatTime(sec: number): string {
    const m = Math.floor(sec / 60).toString().padStart(2, '0');
    const s = Math.floor(sec % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
  }

  private updateInfo(): void {
    const f = this.tracks[this.index];
    if (!f) return;
    if (this.timeEl) this.timeEl.textContent = `${this.formatTime(this.t * f.duration)} / ${this.formatTime(f.duration)}`;
    if (this.roadEl) this.roadEl.textContent = f.road;
    if (this.deviceEl) this.deviceEl.textContent = `${f.device} · ${f.operator}`;
    if (this.statusEl) {
      const label = f.status === 'completed' ? '已完成' : '执行中';
      this.statusEl.textContent = `${label} · 检出 ${f.detections} 处`;
      this.statusEl.style.color = f.status === 'completed' ? '#34d399' : '#f59e0b';
    }
  }
}
