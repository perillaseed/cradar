// CRadar 雷达圈模式视图 (TASK-C01/C03, 绑定 DR-09 / DR-16 / DR-31)
// 无瓦片降级视图：公里等距投影画正圆环，城市聚合显示最短时长，点击星状展开子站。
(function (global) {
  'use strict';

  var BUCKET_MAX_MIN = [60, 120, 180, 240, 360, 480];
  var BUCKET_COLOR = ['#1B5E3A', '#3E8E4E', '#6FB04A', '#9CC63A', '#C7D22E', '#E8D321'];
  var BUCKET_LABEL = ['≤1h', '2h', '3h', '4h', '6h', '8h'];
  // 半径映射统一走 cradar_config.js（单一配置源 DR-16）；缺失时回退本地默认
  var RING_BASE_PX = (global.CRadarConfig && global.CRadarConfig.ring.basePx) || 60;
  var RING_PX_PER_HOUR = (global.CRadarConfig && global.CRadarConfig.ring.pxPerHour) || 60;

  function bucketOf(min) {
    if (min < 0) return null;
    for (var i = 0; i < BUCKET_MAX_MIN.length; i++) if (min <= BUCKET_MAX_MIN[i]) return i;
    return null;
  }
  function ringRadiusPx(min) {
    if (global.CRadarRingRadiusPx) return global.CRadarRingRadiusPx(min);
    var h = min / 60; return RING_BASE_PX + (h - 1) * RING_PX_PER_HOUR;
  }

  // 公里等距投影（等比例轴保证正圆）
  function project(origin, p) {
    var kmLat = (p.lat - origin.lat) * 111;
    var kmLng = (p.lng - origin.lng) * 111 * Math.cos(origin.lat * Math.PI / 180);
    return { x: kmLng, y: -kmLat }; // y 向上为北
  }

  // 城市聚合 (DR-31)
  function cluster(stations) {
    var byCity = {};
    stations.forEach(function (s) { (byCity[s.cityId] = byCity[s.cityId] || []).push(s); });
    return Object.keys(byCity).map(function (cid) {
      var g = byCity[cid];
      if (g.length === 1) return { kind: 'station', cityId: cid, city: g[0].city, station: g[0].station,
        duration_min: g[0].duration_min, lng: g[0].lng, lat: g[0].lat, count: 1,
        delay_min: g[0].delay_min || 0, delay_source: g[0].delay_source || null,
        delay_approx: !!g[0].delay_approx, delay_degraded: !!g[0].delay_degraded,
        stationId: g[0].stationId };
      var shortest = g.reduce(function (a, b) { return a.duration_min <= b.duration_min ? a : b; });
      return { kind: 'city', cityId: cid, city: shortest.city, duration_min: shortest.duration_min,
        lng: shortest.lng, lat: shortest.lat, children: g.slice().sort(function (a, b) { return a.duration_min - b.duration_min; }),
        stations: g.slice().sort(function (a, b) { return a.duration_min - b.duration_min; }), count: g.length,
        delay_min: shortest.delay_min || 0, delay_source: shortest.delay_source || null,
        delay_approx: !!shortest.delay_approx, delay_degraded: !!shortest.delay_degraded };
    });
  }

  function draw(canvas, origin, stations, opts) {
    opts = opts || {};
    var ctx = canvas.getContext('2d');
    var W = canvas.width, H = canvas.height, cx = W / 2, cy = H / 2;
    // 背景铺满（修复“背景色未绘制”）
    ctx.fillStyle = '#EEF4EE'; ctx.fillRect(0, 0, W, H);

    var maxKm = 111 * 8 * 1.05; // 8h ≈ 888km 余量
    var scale = (Math.min(W, H) / 2 - 20) / maxKm;

    // 6 档同心圆环（正圆，修复“圆圈未绘制”）
    for (var b = 0; b < BUCKET_MAX_MIN.length; b++) {
      var r = ringRadiusPx(BUCKET_MAX_MIN[b]) * (scale * maxKm / ringRadiusPx(480));
      ctx.beginPath();
      ctx.arc(cx, cy, ringRadiusPx(BUCKET_MAX_MIN[b]) * (Math.min(W, H) / 2 - 20) / ringRadiusPx(480), 0, Math.PI * 2);
      ctx.strokeStyle = BUCKET_COLOR[b]; ctx.lineWidth = 2; ctx.stroke();
      ctx.fillStyle = BUCKET_COLOR[b]; ctx.font = '11px sans-serif';
      ctx.fillText(BUCKET_LABEL[b], cx + 4, cy - ringRadiusPx(BUCKET_MAX_MIN[b]) * (Math.min(W, H) / 2 - 20) / ringRadiusPx(480) - 3);
    }

    // 源站
    var o = { x: cx, y: cy };
    ctx.fillStyle = '#0F3D2E'; ctx.beginPath(); ctx.arc(cx, cy, 6, 0, Math.PI * 2); ctx.fill();
    ctx.fillText(origin.station, cx + 8, cy + 4);

    // 聚合 + 绘制
    var clusters = cluster(stations.filter(function (s) { return bucketOf(s.duration_min) !== null; }));
    clusters.forEach(function (c) {
      var pr = project(origin, c);
      var x = cx + pr.x * scale, y = cy + pr.y * scale;
      var b = bucketOf(c.duration_min);
      if (c.kind === 'city' && opts.expanded && opts.expanded[c.cityId]) {
        // 星状展开：中心连虚线到各子站
        c.children.forEach(function (child, i) {
          var cp = project(origin, child);
          var cx2 = cx + cp.x * scale, cy2 = cy + cp.y * scale;
          ctx.strokeStyle = '#999'; ctx.setLineDash([3, 3]);
          ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(cx2, cy2); ctx.stroke(); ctx.setLineDash([]);
          ctx.fillStyle = BUCKET_COLOR[bucketOf(child.duration_min) || 0];
          ctx.beginPath(); ctx.arc(cx2, cy2, 3, 0, Math.PI * 2); ctx.fill();
          ctx.fillStyle = '#333'; ctx.font = '10px sans-serif';
          var cl = child.station + ' ' + (child.duration_min / 60).toFixed(1) + 'h';
          ctx.fillText(cl, cx2 + 5, cy2 + 3);
          drawDelayBadge(ctx, child, cx2 + 5, cy2 + 3 + 11);
        });
      }
      // 城市/单站主标记
      ctx.fillStyle = BUCKET_COLOR[b || 0];
      ctx.beginPath(); ctx.arc(x, y, c.kind === 'city' ? 7 : 5, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#111'; ctx.font = 'bold 11px sans-serif';
      var label = c.kind === 'city'
        ? c.city + ' ' + (c.duration_min / 60).toFixed(1) + 'h (' + c.count + ')'
        : c.station + ' ' + (c.duration_min / 60).toFixed(1) + 'h';
      ctx.fillText(label, x + 9, y - 6);
      drawDelayBadge(ctx, c, x + 9, y - 6 + 12);
    });
  }

  // 晚点角标绘制 (DR-27)：LIVE 橙红“晚点X分”；PRECURSOR“约晚X分·仅供参考”；无晚点不画
  function drawDelayBadge(ctx, rec, tx, ty) {
    var badge = (typeof cradarDelayBadge !== 'undefined' ? cradarDelayBadge : global.CRadarDelayBadge);
    if (!badge) return;
    var text = badge(rec);
    if (!text) return;
    ctx.save();
    ctx.font = '10px sans-serif';
    var w = ctx.measureText ? ctx.measureText(text).width : text.length * 6;
    ctx.fillStyle = 'rgba(255,243,230,0.9)';
    ctx.fillRect(tx - 1, ty - 8, w + 4, 12);
    ctx.fillStyle = rec.delay_source === 'LIVE' ? '#C0392B' : '#D9822B';
    ctx.fillText(text, tx + 1, ty);
    ctx.restore();
  }

  // 命中测试：展开态优先匹配子站，否则匹配聚合主点（24px 容差）
  function hitTest(canvas, origin, stations, opts, px, py) {
    var ctx0 = canvas.getContext('2d');
    var W = canvas.width, H = canvas.height, cx = W / 2, cy = H / 2;
    var maxKm = 111 * 8 * 1.05, scale = (Math.min(W, H) / 2 - 20) / maxKm;
    var list = stations.filter(function (s) { return bucketOf(s.duration_min) !== null; });
    var cs = cluster(list), best = null, bestD = 24;
    cs.forEach(function (c) {
      var pr = project(origin, c), x = cx + pr.x * scale, y = cy + pr.y * scale;
      if (c.kind === 'city' && opts && opts.expanded && opts.expanded[c.cityId]) {
        (c.children || []).forEach(function (child) {
          var cp = project(origin, child), x2 = cx + cp.x * scale, y2 = cy + cp.y * scale;
          var d2 = Math.hypot(px - x2, py - y2);
          if (d2 <= bestD) { bestD = d2; best = { kind: 'station', cityId: child.cityId, station: child.station, duration_min: child.duration_min, stationId: child.stationId }; }
        });
      }
      var d = Math.hypot(px - x, py - y);
      if (d <= bestD) { bestD = d; best = c.kind === 'city'
        ? { kind: 'city', cityId: c.cityId, city: c.city, stations: c.stations, duration_min: c.duration_min, count: c.count }
        : { kind: 'station', cityId: c.cityId, station: c.station, duration_min: c.duration_min, stationId: c.stationId }; }
    });
    return best;
  }

  global.CRadarRadarRing = { draw: draw, cluster: cluster, bucketOf: bucketOf, ringRadiusPx: ringRadiusPx,
    hitTest: hitTest, BUCKET_COLOR: BUCKET_COLOR, BUCKET_LABEL: BUCKET_LABEL };
})(typeof window !== 'undefined' ? window : globalThis);

// ---- 晚点标注 (DR-27) ----
// 引擎 ReachResult 带 delay_min/delay_source/delay_approx；前端据此渲染角标。
// 规则：LIVE -> “晚点X分”；PRECURSOR -> “约晚X分·仅供参考”(近似)；SCHEDULE/0 -> 不显示。
function cradarDelayBadge(r) {
  if (!r || !r.delay_min || r.delay_min <= 0) return '';
  if (r.delay_source === 'PRECURSOR' || r.delay_approx) return '约晚' + r.delay_min + '分·仅供参考';
  if (r.delay_source === 'LIVE') return '晚点' + r.delay_min + '分';
  return '';
}
if (typeof window !== 'undefined') { window.CRadarDelayBadge = cradarDelayBadge; }
if (typeof module !== 'undefined' && module.exports) { module.exports = { cradarDelayBadge: cradarDelayBadge }; }
