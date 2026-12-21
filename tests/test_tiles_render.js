/* TASK-A04 前端瓦片态：setupTileLayers/getTileState 决策与 tile-tip 文案（Node 伪 Leaflet） */
let passed = 0, failed = 0;
function ck(n, c) {
  if (c) { passed++; console.log('  ✓', n); }
  else { failed++; console.log('  ✗', n); }
}

const added = [];
global.L = {
  map: () => ({ getZoom: () => 9, on: () => {}, setView: () => ({}) }),
  layerGroup: () => ({ addTo: () => ({ clearLayers() {}, addLayer() {} }), clearLayers() {}, addLayer() {} }),
  tileLayer: function (url, opt) {
    const rec = {
      url: url, opt: opt, handlers: {},
      addTo: function () { added.push(this); return this; },
      on: function (ev, fn) { this.handlers[ev] = fn; return this; },
      fire: function (ev) { if (this.handlers[ev]) { this.handlers[ev](); } }
    };
    return rec;
  }
};

const els = {};
function mkEl(id) {
  if (!els[id]) { els[id] = { id: id, textContent: '', style: {} }; }
  return els[id];
}
global.document = { getElementById: function (id) { return id === 'map' ? null : mkEl(id); } };
global.window = global;
global.CRadarTileManifest = { urlTemplate: 'tiles/{z}/{x}/{y}.png', zMin: 5, zMax: 9, attribution: '&copy; OSM' };

function setOnline(v){ try{ Object.defineProperty(global,'navigator',{value:{onLine:v},configurable:true,writable:true}); }catch(e){ global.navigator={onLine:v}; } }

require('../web/js/corridor.js');
const C = global.CRadarCorridor;

// 1. 在线：建层 + ONLINE
added.length = 0;
setOnline(true);
C.setupTileLayers({});
ck('在线建立瓦片层', added.length >= 1);
ck('在线态=ONLINE', C.getTileState() === 'ONLINE');
ck('tile-tip=在线底图', els['tile-tip'] && els['tile-tip'].textContent === '在线底图');
ck('叠加本地离线瓦片层', added.some(function (l) { return l.url === 'tiles/{z}/{x}/{y}.png'; }));

// 2. 离线 + manifest -> OFFLINE_LOCAL
added.length = 0;
setOnline(false);
C.setupTileLayers({});
ck('离线+manifest->OFFLINE_LOCAL', C.getTileState() === 'OFFLINE_LOCAL');
ck('离线tip含离线瓦片', els['tile-tip'].textContent.indexOf('离线') >= 0);

// 3. 在线连续 tileerror>6 -> DEGRADED_FLAT
added.length = 0;
setOnline(true);
C.setupTileLayers({});
let onlineLayer = added.find(function (l) { return l.url.indexOf('openstreetmap') >= 0; });
if (!onlineLayer) { onlineLayer = added[added.length - 1]; }
for (let i = 0; i < 7; i++) { onlineLayer.fire('tileerror'); }
ck('连续瓦片失败->DEGRADED_FLAT', C.getTileState() === 'DEGRADED_FLAT');
ck('降级tip含纯走廊面', els['tile-tip'].textContent.indexOf('纯走廊面') >= 0);

// 4. 无 manifest + 离线 -> DEGRADED_FLAT
added.length = 0;
global.CRadarTileManifest = null;
setOnline(false);
C.setupTileLayers({});
ck('无manifest离线->DEGRADED_FLAT', C.getTileState() === 'DEGRADED_FLAT');

console.log('\n走廊瓦片前端：' + passed + ' passed, ' + failed + ' failed');
process.exit(failed ? 1 : 0);
