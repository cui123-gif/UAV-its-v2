/**
 * OSM Overpass API 采集脚本 — 青岛科技大学崂山校区
 *
 * 从 OpenStreetMap 拉取校区范围内建筑/道路/水域/绿地矢量要素，
 * 缓存为本地中间文件，作为后续真实数据表的权威输入。
 *
 * 用法：node scripts/fetch-osm.mjs
 * 若所有 Overpass 端点不可达，脚本打印警告并退出（非零状态码），
 * 上游生成脚本可降级为纯 LandmarkData 模式。
 */
import { writeFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const CENTER_LAT = 36.1576;
const CENTER_LON = 120.4660;
const HALF_M = 400.0;
const MLAT = 110850.0;
const MLON = 91100.0;

const BBOX = {
  south: CENTER_LAT - HALF_M / MLAT,
  west: CENTER_LON - HALF_M / MLON,
  north: CENTER_LAT + HALF_M / MLAT,
  east: CENTER_LON + HALF_M / MLON,
};

const ENDPOINTS = [
  'https://overpass-api.de/api/interpreter',
  'https://overpass.kumi.systems/api/interpreter',
  'https://overpass.openstreetmap.ru/api/interpreter',
  'https://maps.mail.ru/osm/tools/overpass/api/interpreter',
];

const CACHE_DIR = resolve(__dirname, '../../../scripts/cache');
const OUTPUT_PATH = resolve(CACHE_DIR, 'laoshan-osm.json');

/**
 * 构造 Overpass QL 查询语句
 */
function buildQuery(bbox) {
  const b = `${bbox.south.toFixed(6)},${bbox.west.toFixed(6)},${bbox.north.toFixed(6)},${bbox.east.toFixed(6)}`;
  return `[out:json][timeout:60];(
  way["building"](${b});
  way["highway"](${b});
  way["natural"="water"](${b});
  way["landuse"](${b});
  way["leisure"](${b});
);out body;>;out skel qt;`;
}

/**
 * 查询 Overpass API，含指数退避重试
 */
async function queryOverpass(bbox, endpoints = ENDPOINTS) {
  const query = buildQuery(bbox);
  for (const ep of endpoints) {
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        const waitMs = attempt === 0 ? 0 : attempt === 1 ? 2000 : 4000;
        if (waitMs > 0) await new Promise(r => setTimeout(r, waitMs));
        const res = await fetch(ep, {
          method: 'POST',
          body: `data=${encodeURIComponent(query)}`,
          headers: {
            'User-Agent': 'UAV-Inspection-Sandbox/1.0 (qust-laoshan-data-collection)',
            'Content-Type': 'application/x-www-form-urlencoded',
          },
          signal: AbortSignal.timeout(60000),
        });
        if (res.status === 429) {
          console.warn(`[Overpass] ${ep} 返回 429，等待 60s 后重试...`);
          await new Promise(r => setTimeout(r, 60000));
          continue;
        }
        const text = await res.text();
        if (res.ok && text.startsWith('{') && text.length > 1000) {
          console.log(`[Overpass] 成功: ${ep} (${text.length} bytes)`);
          return JSON.parse(text);
        }
        console.warn(`[Overpass] ${ep} 无效响应 (status=${res.status}, size=${text.length})`);
      } catch (e) {
        console.warn(`[Overpass] ${ep} 错误: ${e.message}`);
      }
    }
  }
  return null;
}

/**
 * 经纬度 → 本地坐标（米）
 * x 轴向东为正，z 轴向南为正
 */
function lonLatToLocal(lat, lon, centerLat = CENTER_LAT, centerLon = CENTER_LON, mLat = MLAT, mLon = MLON) {
  const x = (lon - centerLon) * mLon;
  const z = -(lat - centerLat) * mLat;
  return [x, z];
}

/**
 * 计算多边形质心
 */
function centroid(nodes) {
  let cx = 0, cz = 0;
  for (const [x, z] of nodes) { cx += x; cz += z; }
  return [cx / nodes.length, cz / nodes.length];
}

/**
 * 计算最小外包矩形（MBR）与长边方向角
 */
function computeMbr(nodes) {
  let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
  for (const [x, z] of nodes) {
    if (x < minX) minX = x; if (x > maxX) maxX = x;
    if (z < minZ) minZ = z; if (z > maxZ) maxZ = z;
  }
  const w = maxX - minX;
  const d = maxZ - minZ;
  const angle = w >= d ? 0 : Math.PI / 2;
  return { width: w, depth: d, angle };
}

/**
 * 解析 OSM node/way 为分类要素
 */
function parseOsmElements(response, centerLat = CENTER_LAT, centerLon = CENTER_LON) {
  const elements = response.elements || [];
  const nodes = new Map();
  for (const el of elements) {
    if (el.type === 'node') {
      nodes.set(el.id, [el.lat, el.lon]);
    }
  }
  const result = { buildings: [], roads: [], waters: [], parks: [] };
  for (const el of elements) {
    if (el.type !== 'way' || !el.nodes) continue;
    const coords = el.nodes.map(id => nodes.get(id)).filter(Boolean);
    if (coords.length < 2) continue;
    const local = coords.map(([lat, lon]) => lonLatToLocal(lat, lon, centerLat, centerLon));
    const tags = el.tags || {};
    const base = {
      osmId: el.id,
      tags,
      localCoords: local.map(([x, z]) => [Math.round(x * 10) / 10, Math.round(z * 10) / 10]),
    };
    if (tags.building) {
      const c = centroid(local);
      const mbr = computeMbr(local);
      result.buildings.push({ ...base, centroid: c, mbr, name: tags.name || '', levels: parseInt(tags['building:levels']) || 0 });
    } else if (tags.highway) {
      result.roads.push({ ...base, highway: tags.highway, name: tags.name || '' });
    } else if (tags.natural === 'water') {
      result.waters.push({ ...base, name: tags.name || '' });
    } else if (tags.landuse || tags.leisure) {
      result.parks.push({ ...base, landuse: tags.landuse || tags.leisure, name: tags.name || '' });
    }
  }
  return result;
}

async function main() {
  console.log('=== 青岛科技大学崂山校区 OSM 数据采集 ===');
  console.log(`边界框: ${BBOX.south.toFixed(6)},${BBOX.west.toFixed(6)} → ${BBOX.north.toFixed(6)},${BBOX.east.toFixed(6)}`);
  const data = await queryOverpass(BBOX);
  if (!data) {
    console.error('⚠ 所有 Overpass 端点不可达。请检查网络或稍后重试。');
    console.error('  生成脚本将降级为纯 LandmarkData 模式（基于人工编制的真实数据表）。');
    process.exit(1);
  }
  const parsed = parseOsmElements(data);
  console.log(`建筑: ${parsed.buildings.length}, 道路: ${parsed.roads.length}, 水域: ${parsed.waters.length}, 绿地: ${parsed.parks.length}`);
  const namedBuildings = parsed.buildings.filter(b => b.name);
  console.log(`具名建筑: ${namedBuildings.length}`);
  namedBuildings.forEach(b => console.log(`  - ${b.name} (levels=${b.levels})`));
  mkdirSync(CACHE_DIR, { recursive: true });
  writeFileSync(OUTPUT_PATH, JSON.stringify(parsed, null, 2), 'utf-8');
  console.log(`✓ 已写入: ${OUTPUT_PATH}`);
}

main().catch(e => { console.error('致命错误:', e.message); process.exit(1); });