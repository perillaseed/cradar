/* CRadar 走廊等时面视图 (TASK-C02/C05, DR-02/DR-09/DR-24)
 * 依赖 Leaflet 已在全局 L；数据来自 cradar-pack / mock 适配器；
 * 若无走廊 GeoJSON（后端未产），前端用站点+凸包降级画散点。
 * LOD：z<11 聚合点、11<=z<13 Canvas circleMarker、z>=13 全量+面填充。
 */
(function (global) {
  'use strict';

  var ORIGIN = { lng: 116.385126, lat: 39.871153, name: '北京南站' };
  var BUCKET_COLOR = ['#1B5E3A', '#3E8E4E', '#6FB04A', '#9CC63A', '#C7D22E', '#E8D321'];
  var BUCKET_LABEL = ['<=1h', '2h', '3h', '4h', '6h', '8h'];

  var map = null, layerCtrl = null, corrLayer = null, markerLayer = null;
  var state = { mode: 'FASTEST_ARRIVAL', rmin: 1, rmax: 8, stations: [], geojson: null };

  function lodLevel(z) {
    var cfg = (global.CRadarConfig && global.CRadarConfig.lod) || {};
    if (z < (cfg.clusterBelowZoom || 11)) return 'CLUSTER';
    if (z < (cfg.canvasBelowZoom || 13)) return 'CANVAS';
    return 'FULL';
  }

  function bucketOf(totalMin) {
    var cap = [60, 120, 180, 240, 360, 480];
    for (var i = 0; i < cap.length; i++) { if (totalMin <= cap[i]) return i; }
    return null;
  }

  function delayBadge(r) {
    if (!r || !r.delay_min || r.delay_min <= 0) return '';
    if (r.delay_source === 'LIVE') return '晚点' + r.delay_min + '分';
    if (r.delay_source === 'PRECURSOR' || r.delay_approx) return '约晚' + r.delay_min + '分·仅供参考';
    return '';
  }

  var headless = false;
  var addedHL = [];
  var _state = { z: 9 };
  function initMap() {
    if (map) return map;
    // Node/无 Leaflet/无 #map 容器：降级 headless，渲染函数只算不画（供单测）
    if (typeof L === 'undefined' || !L.map || (typeof document !== 'undefined' && !document.getElementById('map'))) {
      headless = true; map = { getZoom: function () { return _state.z; }, on: function () {} };
      if (!corrLayer) corrLayer = { clearLayers: function () {}, addLayer: function (l) { addedHL.push(l); } };
      if (!markerLayer) markerLayer = { clearLayers: function () {}, addLayer: function () {} };
      return map;
    }
    map = L.map('map', { preferCanvas: true }).setView([ORIGIN.lat, ORIGIN.lng], 5) // 全国范围：z5 时 LOD=聚合点；放大到 z>=11 才出走廊面/散点;
    // 瓦片层 (TASK-A04)：离线本地瓦片优先 -> 在线 OSM 回退 -> 全失败降级纯面+散点
    setupTileLayers(map);
    corrLayer = L.layerGroup().addTo(map);
    markerLayer = L.layerGroup().addTo(map);
    map.on('zoomend', renderMarkers);
    return map;
  }

  // 瓦片可得性：OFFLINE_LOCAL / ONLINE_AMAP / ONLINE_OSM / DEGRADED_FLAT
  var tileState = 'ONLINE';
  var curLayer = null;

  /* 读取地图源设置：offline | amap | osm
   * 优先级：URL 参数 ?tile=amap|osm|offline > localStorage(mapSrc) > 默认 amap */
  function getMapPref() {
    try {
      var q = null;
      if (typeof location !== 'undefined' && location.search) {
        q = new URLSearchParams(location.search).get('tile');
      }
      if (q === 'amap' || q === 'osm' || q === 'offline') return q;
      var s = (typeof localStorage !== 'undefined') ? localStorage.getItem('mapSrc') : null;
      if (s === 'amap' || s === 'osm' || s === 'offline') return s;
    } catch (e) {}
    return 'amap';
  }
  function getAmapKey() {
    try { return (localStorage.getItem('amapKey') || '').trim(); } catch (e) { return ''; }
  }

  /* 高德瓦片：webrd（路网）/ vec（矢量街图）；国内可直连，中文注记 */
  function amapLayers(key) {
    var sub = ['webrd01','webrd02','webrd03','webrd04'];
    var base = L.tileLayer('https://{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&style=7&x={x}&y={y}&z={z}' + (key ? ('&key=' + encodeURIComponent(key)) : ''),
      { subdomains: sub, maxZoom: 18, opacity: 0.9, attribution: '&copy; 高德地图 AutoNavi', errorTileUrl: blankTile() });
    var label = L.tileLayer('https://{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&style=8&x={x}&y={y}&z={z}' + (key ? ('&key=' + encodeURIComponent(key)) : ''),
      { subdomains: sub, maxZoom: 18, opacity: 0.9, attribution: '&copy; 高德地图', errorTileUrl: blankTile() });
    return L.layerGroup([base, label]);
  }

  function blankTile() {
    return 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';
  }

  function setupTileLayers(map) {
    var blank = blankTile();
    var manifest = (global.CRadarTileManifest || null);
    var offline = (typeof navigator !== 'undefined' && navigator.onLine === false);
    var pref = getMapPref();

    // 在线且选高德：优先高德（国内可直连、中文注记）
    if (!offline && pref === 'amap') {
      var g = amapLayers(getAmapKey());
      var failed = 0;
      g.eachLayer(function (ly) {
        ly.on('tileerror', function () { failed++; if (failed > 8) { tileState = 'DEGRADED_FLAT'; showTileTip(tileState); } });
        ly.on('load', function () { if (failed <= 8) { tileState = 'ONLINE_AMAP'; showTileTip(tileState); } });
      });
      g.addTo(map); curLayer = g;
      tileState = 'ONLINE_AMAP'; showTileTip(tileState);
      // 离线瓦片作为底垫（有则用，无则不影响）
      if (manifest && manifest.urlTemplate) {
        try { L.tileLayer(manifest.urlTemplate, { minZoom: manifest.zMin || 5, maxZoom: manifest.zMax || 11, opacity: 0.5, errorTileUrl: blank }).addTo(map); } catch (e) {}
      }
      return;
    }
    // 1) 离线本地瓦片（若 manifest 声明且非纯在线）
    if (manifest && manifest.urlTemplate) {
      var local = L.tileLayer(manifest.urlTemplate, {
        minZoom: manifest.zMin || 5, maxZoom: manifest.zMax || 11,
        opacity: 0.75, attribution: manifest.attribution || '&copy; OpenStreetMap',
        errorTileUrl: blank
      });
      local.on('tileerror', function () { /* 单张缺失：由 Leaflet 用 errorTileUrl 兜底，不报错 */ });
      if (offline) { local.addTo(map); tileState = 'OFFLINE_LOCAL'; showTileTip(tileState); return; }
      // 在线时也叠加本地已缓存瓦片作为底（缺失格由在线层补）
      local.addTo(map);
    }
    // 2) 在线 OSM 回退（用户显式选 osm，或高德失败后由 switchTile 切换）
    if (pref === 'osm' && !offline) {
      var online = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
        { maxZoom: 18, opacity: 0.75, attribution: '&copy; OpenStreetMap', errorTileUrl: blank });
      var failed = 0;
      online.on('tileerror', function () { failed++; if (failed > 6) { tileState = 'DEGRADED_FLAT'; showTileTip(tileState); } });
      online.on('load', function () { if (failed <= 6) { tileState = 'ONLINE_OSM'; showTileTip(tileState); } });
      online.addTo(map); curLayer = online;
      tileState = 'ONLINE_OSM'; showTileTip(tileState);
      return;
    }
    tileState = offline ? 'DEGRADED_FLAT' : 'ONLINE_AMAP';
    showTileTip(tileState);
  }

  /* 运行时切底图源：'amap' | 'osm' | 'offline' */
  function switchTile(map, src) {
    if (!map) return;
    try {
      if (curLayer) { map.removeLayer(curLayer); curLayer = null; }
      localStorage.setItem('mapSrc', src);
    } catch (e) {}
    setupTileLayers(map);
  }

  function showTileTip(state) {
    if (typeof document === 'undefined') return;
    var el = document.getElementById('tile-tip');
    if (!el) return;
    if (state === 'OFFLINE_LOCAL') el.textContent = '离线瓦片模式（本地底图）';
    else if (state === 'ONLINE_AMAP') el.textContent = '在线底图 · 高德';
    else if (state === 'ONLINE_OSM') el.textContent = '在线底图 · OSM';
    else if (state === 'DEGRADED_FLAT') el.textContent = '无底图：在线瓦片不可达，已降级为纯走廊面+站点';
    else el.textContent = '在线底图';
    el.style.display = 'inline';
  }

  // 供外部/测试查询当前瓦片态
  function getTileState() { return tileState; }
  function getCurLayer() { return curLayer; }

  // 载入数据：优先 pack 的 corridor GeoJSON；否则由 stations 现算散点
  function setData(payload) {
    state.stations = (payload && payload.stations) || [];
    state.geojson = (payload && payload.corridorGeoJSON) || null;
    render();
  }

  function render() {
    if (!map) initMap();
    renderCorridor();
    renderMarkers();
    renderSummary();
  }

  function inRange(b) { return b !== null && b >= state.rmin - 1 && b <= state.rmax - 1; }

  function renderCorridor() {
    if (corrLayer) corrLayer.clearLayers();
    var z = map.getZoom();
    if (headless && typeof L !== 'undefined' && L.polygon) { /* 测试：允许凸包计算 */ }
    if (lodLevel(z) === 'CLUSTER') return; // 低缩放只显聚合点，不画大面
    if (!state.geojson || !state.geojson.features) {
      // 无走廊 GeoJSON：前端按桶现算凸包面降级（保证有瓦片视图也有面）
      drawConvexFallback(z);
      return;
    }
    state.geojson.features.forEach(function (f) {
      var b = f.properties && f.properties.bucket;
      if (!inRange(b)) return;
      if (f.properties.kind === 'scatter') return; // 散点走 marker
      var color = (f.properties && f.properties.color) || '#6FB04A';
      try {
        L.geoJSON(f.geometry, {
          style: { color: color, fillColor: color, fillOpacity: 0.22, weight: 1.4, opacity: 0.7 }
        }).addTo(corrLayer);
      } catch (e) { /* 非法几何跳过，不崩 */ }
    });
  }

  // 前端凸包降级：按桶把站点求凸包成面（n<3 跳过，评审#6 不在前端产非法面）
  function drawConvexFallback(z) {
    if (lodLevel(z) === 'CLUSTER') return;
    var groups = {};
    state.stations.forEach(function (s) {
      var b = bucketOf(s.total_min);
      if (!inRange(b)) return;
      (groups[b] = groups[b] || []).push([s.lng, s.lat]);
    });
    Object.keys(groups).forEach(function (b) {
      var pts = groups[b];
      var hull = convexHull(pts);
      if (hull.length < 3) return; // 退化：不产非法面，散点由 marker 承担
      var color = BUCKET_COLOR[b] || '#6FB04A';
      var ring = hull.concat([hull[0]]);
      L.polygon(ring, { color: color, fillColor: color, fillOpacity: 0.2, weight: 1.3, opacity: 0.7 })
        .addTo(corrLayer);
    });
  }

  function convexHull(points) {
    var pts = points.slice().sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; });
    if (pts.length <= 1) return pts;
    function cross(o, a, b) { return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]); }
    var lower = [];
    for (var i = 0; i < pts.length; i++) {
      while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], pts[i]) <= 0) lower.pop();
      lower.push(pts[i]);
    }
    var upper = [];
    for (var j = pts.length - 1; j >= 0; j--) {
      while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], pts[j]) <= 0) upper.pop();
      upper.push(pts[j]);
    }
    upper.pop(); lower.pop();
    return lower.concat(upper);
  }

  function renderMarkers() {
    if (markerLayer) markerLayer.clearLayers();
    var z = map.getZoom();
    var lv = lodLevel(z);
    var byCity = {};
    state.stations.forEach(function (s) {
      var b = bucketOf(s.total_min);
      if (!inRange(b)) return;
      var key = s.cityId || s.city;
      (byCity[key] = byCity[key] || []).push(s);
    });
    var color = function (s) { return BUCKET_COLOR[bucketOf(s.total_min)] || '#1B5E3A'; };

    Object.keys(byCity).forEach(function (k) {
      var grp = byCity[k];
      if (lv === 'CLUSTER' && grp.length > 1) {
        // 聚合：城市名+最短时长
        var shortest = grp.reduce(function (a, b) { return a.total_min <= b.total_min ? a : b; });
        addMarker(shortest.lng, shortest.lat,
          shortest.city + ' ' + fmtDur(shortest.total_min) + ' · ' + grp.length + '站',
          color(shortest), true, grp);
      } else {
        grp.forEach(function (s) {
          var lbl = (grp.length > 1 ? s.station : s.station) + ' ' + fmtDur(s.total_min);
          var bd = delayBadge(s);
          addMarker(s.lng, s.lat, lbl + (bd ? '\n' + bd : ''), color(s), false, [s]);
        });
      }
    });
    // 源站
    L.circleMarker([ORIGIN.lat, ORIGIN.lng], { radius: 7, color: '#0F3D2E', fillColor: '#0F3D2E', fillOpacity: 1 })
      .bindPopup(ORIGIN.name).addTo(markerLayer);
  }

  function addMarker(lng, lat, label, color, isCity, children) {
    var parts = label.split('\n');
    var m = L.circleMarker([lat, lng], {
      radius: isCity ? 8 : 5, color: '#fff', weight: 1.5,
      fillColor: color, fillOpacity: 0.95
    });
    var html = '<b>' + parts[0] + '</b>' + (parts[1] ? '<br><span style="color:#C0392B">' + parts[1] + '</span>' : '');
    if (children && children.length > 1) {
      html += '<br><span style="color:#888;font-size:12px">双击查余票 · 子站：</span><br>';
      children.slice().sort(function (a, b) { return a.total_min - b.total_min; }).forEach(function (c) {
        var bd = delayBadge(c);
        html += '· ' + c.station + ' ' + fmtDur(c.total_min) + (bd ? '（' + bd + '）' : '') + '<br>';
      });
    }
    m.bindPopup(html);
    // 双击手动查余票（DR-12：仅手动、不轮询）
    if (m.on) m.on('dblclick', function () { queryTicket(children && children[0]); });
    m.addTo(markerLayer);
    // 常驻标签（canvas 模式用 tooltip 常显，避免大量 DOM）
    if (map.getZoom() >= 11 && m.bindTooltip) {
      m.bindTooltip(parts[0], { permanent: false, direction: 'top', offset: [0, -6] });
    }
    return m;
  }

  function queryTicket(st) {
    if (!st) return;
    var adapter = global.CRadarMock;
    if (!adapter) return;
    adapter.fetch('/cradar/ticket', { stationId: st.stationId, date: todayStr() })
      .then(function (res) {
        var txt = res && res.data ? (res.data.status || '未知') : '查询失败';
        if (res && res.error) txt = '降级：' + (res.error.code || 'ERR');
        if (L.popup) L.popup().setLatLng([st.lat, st.lng]).setContent(st.station + ' 余票：' + txt).openOn(map);
      });
  }

  function fmtDur(min) {
    min = Math.round(min);
    var h = Math.floor(min / 60), m = min % 60;
    return h > 0 ? (h + 'h' + (m ? m + 'm' : '')) : (m + 'min');
  }
  function todayStr() { var d = new Date(); return d.toISOString().slice(0, 10); }

  function renderSummary() {
    var el = document.getElementById('summary');
    if (!el) return;
    var modeName = state.mode === 'FASTEST_ARRIVAL' ? '最快到达' : '最短行程';
    var cnt = 0;
    var seen = {};
    state.stations.forEach(function (s) {
      var b = bucketOf(s.total_min);
      if (inRange(b)) { var k = s.cityId || s.city; if (!seen[k]) { seen[k] = 1; cnt++; } }
    });
    el.textContent = '当前筛选（' + modeName + '）：' + state.rmin + '–' + state.rmax + ' 小时，共 ' + cnt + ' 个可达城市';
  }

  // ---- 控件绑定 ----
  function bindControls() {
    var mf = document.getElementById('mode-fastest'), ms = document.getElementById('mode-shortest');
    if (mf) mf.onclick = function () { setMode('FASTEST_ARRIVAL'); };
    if (ms) ms.onclick = function () { setMode('SHORTEST_TRIP'); };
    var rmin = document.getElementById('r-min'), rmax = document.getElementById('r-max');
    if (rmin) rmin.oninput = function () { state.rmin = +rmin.value; if (state.rmin > state.rmax) { rmax.value = rmin.value; state.rmax = state.rmin; } render(); };
    if (rmax) rmax.oninput = function () { state.rmax = +rmax.value; if (state.rmax < state.rmin) { rmin.value = rmax.value; state.rmin = state.rmax; } render(); };
  }
  function setMode(m) {
    state.mode = m;
    var mf = document.getElementById('mode-fastest'), ms = document.getElementById('mode-shortest');
    if (mf) mf.className = 'modebtn' + (m === 'FASTEST_ARRIVAL' ? ' on' : '');
    if (ms) ms.className = 'modebtn' + (m === 'SHORTEST_TRIP' ? ' on' : '');
    render();
  }

  function showTip(id, msg) { var el = document.getElementById(id); if (el) { el.style.display = 'block'; el.textContent = msg; } }

  global.CRadarCorridor = {
    init: function (payload) { initMap(); bindControls(); setData(payload || {}); return map; },
    setData: setData, setMode: setMode, render: render,
    bucketOf: bucketOf, delayBadge: delayBadge, lodLevel: lodLevel, convexHull: convexHull,
    setZoom: function (z) { _state.z = z; render(); },
    showSwTip: function (m) { showTip('sw-tip', m); },
    showCacheTip: function (m) { showTip('cache-tip', m); },
    showMemTip: function (m) { showTip('mem-tip', m); },
    switchTileUI: function(src){try{switchTile(map,src);}catch(e){}},
    applyTheme: function(dark){try{map.getContainer().classList.toggle('dark',!!dark);}catch(e){}},
    getTileState: getTileState, getMapPref: getMapPref, switchTile: switchTile, setupTileLayers: setupTileLayers,
    _state: state,
    registerSW: registerSW
  };

  // SW 更新流程（DR-28）：waiting 非空每次初始化重弹；稍后不强制；install 不抢占
  function registerSW() {
    if (!('serviceWorker' in navigator)) return null;
    var reg = null;
    navigator.serviceWorker.register('/sw.js').then(function (r) {
      reg = r;
      var tip = document.getElementById('sw-tip');
      function show() { if (reg.waiting && tip) { tip.style.display = 'block'; } }
      r.addEventListener('updatefound', function () {
        var nw = r.installing; if (!nw) return;
        nw.addEventListener('statechange', function () {
          if (nw.state === 'installed' && navigator.serviceWorker.controller) show();
        });
      });
      if (r.waiting) show();
      var now = document.getElementById('sw-now');
      var later = document.getElementById('sw-later');
      if (now) now.onclick = function () { if (reg.waiting) reg.waiting.postMessage({ type: 'SKIP_WAITING' }); if (tip) tip.style.display = 'none'; };
      if (later) later.onclick = function () { if (tip) tip.style.display = 'none'; };
    });
    navigator.serviceWorker.addEventListener('message', function (ev) {
      var d = ev.data || {};
      if (d.type === 'CACHE_CLEARED') showTip('cache-tip', '浏览器已清除本地离线数据包，正在重新下载…');
      else if (d.type === 'RELOAD_SOON') showTip('sw-stale-tip', '数据已更新，请刷新本标签页加载最新离线包');
    });
    return reg;
  }
})(window);
