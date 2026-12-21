/* 走廊等时面前端逻辑 Node 冒烟测试（无浏览器，用伪 L / 伪 DOM）。
 * 验证：凸包降级、桶过滤、聚合、延迟角标、LOD 分级、摘要文案。 */
'use strict';
let pass = 0, fail = 0;
function ok(name, cond) { if (cond) { pass++; console.log('  ✓ ' + name); } else { fail++; console.log('  ✗ ' + name); } }

// ---- 伪 Leaflet ----
const addedLayers = [];
function fakeLayer() {
  const L = {
    _popups: [], _tip: null,
    bindPopup(h) { this._html = h; return this; },
    bindTooltip() { return this; },
    on() { return this; },
    addTo(g) { if (g && g.addLayer) g.addLayer(this); else if (g && g.push) g.push(this); else addedLayers.push(this); return this; },
    setLatLng() { return this; }, openOn() { return this; },
  };
  return L;
}
const L = {
  map: () => ({ getZoom: () => 9, on() {}, setView() { return this; } }),
  tileLayer: () => ({ on() { return this; }, addTo() { return this; } }),
  layerGroup: () => ({ addTo: () => ({ clearLayers() {}, addLayer() {} }), clearLayers() {}, addLayer(l) { addedLayers.push(l); } }),
  circleMarker: () => fakeLayer(),
  polygon: (ring) => { const l = fakeLayer(); l._ring = ring; return l; },
  geoJSON: (g) => { const l = fakeLayer(); l._geo = g; return l; },
  popup: () => ({ setLatLng() { return this; }, setContent() { return this; }, openOn() { return this; } }),
};

// ---- 伪 DOM/window ----
const els = {};
els['r-max'] = { id: 'r-max', style: {}, value: '8', textContent: '', className: '' };
els['r-min'] = { id: 'r-min', style: {}, value: '1', textContent: '', className: '' };
['summary','mem-tip','cache-tip','sw-tip','detail'].forEach(id => { els[id] = { id, style: {}, value: '8', textContent: '', className: '' }; });
global.document = { getElementById: (id) => (els[id] = els[id] || { id, style: {}, value: '1', textContent: '', className: '' }) };
global.window = global;
global.L = L;
// 让 r-max 默认 8

els['map'] = { id: 'map' }; // 有容器，但 L.map 为伪实现

// 载入被测模块
require('../web/js/corridor.js');
const C = global.CRadarCorridor;

console.log('corridor.js 前端冒烟：');

// 1. LOD 分级
ok('LOD z<11 => CLUSTER', C.lodLevel(9) === 'CLUSTER');
ok('LOD z=12 => CANVAS', C.lodLevel(12) === 'CANVAS');
ok('LOD z=14 => FULL', C.lodLevel(14) === 'FULL');

// 2. 桶归桶（左开右闭）
ok('bucket 60=>0', C.bucketOf(60) === 0);
ok('bucket 121=>2', C.bucketOf(121) === 2);
ok('bucket 600=>null', C.bucketOf(600) === null);

// 3. 延迟角标
ok('delay LIVE', C.delayBadge({ delay_min: 15, delay_source: 'LIVE' }) === '晚点15分');
ok('delay PRECURSOR 仅供参考', C.delayBadge({ delay_min: 22, delay_source: 'PRECURSOR', delay_approx: true }).indexOf('仅供参考') >= 0);
ok('delay 无', C.delayBadge({ delay_min: 0 }) === '');

// 4. init + 散点数据渲染不崩
const stations = [
  { stationId: 'TJP', cityId: 'tianjin', city: '天津', station: '天津西站', lng: 117.008, lat: 39.154, total_min: 30 },
  { stationId: 'TJN', cityId: 'tianjin', city: '天津', station: '天津南站', lng: 116.934, lat: 39.128, total_min: 36 },
  { stationId: 'JNK', cityId: 'jinan', city: '济南', station: '济南西站', lng: 116.886, lat: 36.669, total_min: 90 },
  { stationId: 'SHH', cityId: 'shanghai', city: '上海', station: '上海虹桥站', lng: 121.32, lat: 31.19, total_min: 270 },
];
let crashed = false;
try { C.init({ stations: stations }); } catch (e) { crashed = true; console.log(e); }
ok('init+render 不崩溃', !crashed);

// 5. 摘要文案含模式与可达城市数
const summary = els['summary'].textContent;
els['r-min'] = { id: 'r-min', style: {}, value: '1', textContent: '', className: '' };
['summary'].textContent;
ok('摘要含模式名', summary.indexOf('最快到达') >= 0);
ok('摘要含可达城市', summary.indexOf('可达城市') >= 0);

// 6. 切最短行程模式
crashed = false;
C.setZoom(12);
try { C.setMode('SHORTEST_TRIP'); } catch (e) { crashed = true; }
ok('切模式不崩溃', !crashed && els['summary'].textContent.indexOf('最短行程') >= 0);

// 7. 有 corridor GeoJSON（MultiPolygon）渲染不崩
crashed = false;
try {
  C.setData({
    stations: stations,
    corridorGeoJSON: { type: 'FeatureCollection', features: [
      { type: 'Feature', geometry: { type: 'Polygon', coordinates: [[[116, 39], [117, 39], [117, 40], [116, 39]]] },
        properties: { bucket: 0, color: '#1B5E3A', kind: 'corridor', label: '<=1h' } },
      { type: 'Feature', geometry: null, properties: { bucket: 1, color: '#3E8E4E', kind: 'scatter', points: [[117, 39.1]] } },
    ] },
  });
} catch (e) { crashed = true; console.log(e); }
ok('GeoJSON 走廊渲染不崩溃', !crashed);

// 8. 内存/缓存/SW 提示
C.showMemTip('设备内存不足，请尝试清理缓存');
ok('内存空态提示', els['mem-tip'].textContent.indexOf('内存不足') >= 0);
C.showCacheTip('浏览器已清除本地离线数据包，正在重新下载');
ok('缓存清空提示', els['cache-tip'].textContent.indexOf('重新下载') >= 0);

console.log(`\n走廊前端：${pass} passed, ${fail} failed`);
process.exit(fail > 0 ? 1 : 0);
