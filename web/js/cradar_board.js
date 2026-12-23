/* CRadar 车站大屏（检票口/状态）字段适配
 * 说明：
 *  - 12306「车站大屏」无公开跨域接口，浏览器直连必被 CORS/风控拦截。
 *  - 因此：前端只按大屏字段结构渲染；真实数据由自建 BFF 代理 12306 大屏后回填。
 *  - BFF 未配置时返回 NO_BFF，UI 显示“以车站广播为准”，不编造检票口。
 */
(function (global) {
  'use strict';
  var CACHE_KEY = 'cradar_board_cache';
  var TTL = 30 * 60 * 1000; // 30 分钟（检票口可能临时调整）

  function ls(k, v) {
    try {
      if (v === undefined) { var s = localStorage.getItem(k); return s === null ? null : s; }
      localStorage.setItem(k, v); return v;
    } catch (e) { return null; }
  }
  function bff() { return (typeof global.CRadarBFF !== 'undefined' && global.CRadarBFF.url) ? global.CRadarBFF.url() : (ls('bffUrl') || ''); }
  function hasBFF() { return !!bff(); }

  function cache() { try { return JSON.parse(ls(CACHE_KEY) || '{}'); } catch (e) { return {}; } }
  function cacheGet(no, date) {
    var c = cache(); var it = c[no + '|' + date];
    if (it && (Date.now() - it.ts) < TTL) return it.data;
    return null;
  }
  function cachePut(no, date, data) {
    var c = cache(); c[no + '|' + date] = { ts: Date.now(), data: data };
    try { ls(CACHE_KEY, JSON.stringify(c)); } catch (e) {}
  }

  /* 大屏字段 → 统一结构
   * 12306 大屏常见字段（BFF 透传或映射后）：
   *   stationcheckgate / gate        检票口
   *   waittingcheckgate              候车区
   *   boardingState  boarding        状态：检票中/候车/停止检票/开车
   *   checkGateTime                  检票时间
   *   stationEnterTime               进站时间
   *   delayTime / delay              晚点分钟
   *   platform                       站台
   */
  function normalize(d) {
    if (!d) return null;
    var state = d.boardingState || d.boarding || d.state || '';
    var st = '未知';
    if (/停止检票|停检|已停/.test(state)) st = '停止检票';
    else if (/检票中|正在检票|开始检票/.test(state)) st = '检票中';
    else if (/候车|待检|未检票/.test(state)) st = '候车';
    else if (/开车|出发|已开/.test(state)) st = '已开车';
    return {
      gate: d.stationcheckgate || d.gate || d.checkGate || '',
      waitGate: d.waittingcheckgate || d.waitGate || '',
      platform: d.platform || d.stationPlatform || '',
      state: st,
      stateRaw: state,
      checkTime: d.checkGateTime || d.checkTime || '',
      enterTime: d.stationEnterTime || d.enterTime || '',
      delayMin: (d.delayTime !== undefined && d.delayTime !== null) ? parseInt(d.delayTime, 10) : (d.delay || 0),
      raw: d
    };
  }

  function stateColor(st) {
    if (st === '检票中') return '#1B5E3A';
    if (st === '停止检票') return '#C0392B';
    if (st === '候车') return '#B8860B';
    if (st === '已开车') return '#9AA8A0';
    return '#6B7B72';
  }

  /* 查单趟车的大屏信息 */
  function queryBoard(trainNo, date, cb) {
    var d = date || new Date().toISOString().slice(0, 10);
    var hit = cacheGet(trainNo, d);
    if (hit) { cb && cb({ ok: true, data: hit, cached: true }); return; }
    if (!hasBFF()) { cb && cb({ ok: false, reason: 'NO_BFF', text: '检票口以车站广播为准' }); return; }
    var url = bff().replace(/\/$/, '') + '/api/board?train_no=' + encodeURIComponent(trainNo) + '&date=' + encodeURIComponent(d);
    var to = setTimeout(function () { cb && cb({ ok: false, reason: 'TIMEOUT', text: '大屏查询超时' }); }, 6000);
    fetch(url, { headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error('HTTP ' + r.status)); })
      .then(function (j) {
        clearTimeout(to);
        var n = normalize(j && (j.data || j));
        if (!n) { cb && cb({ ok: false, reason: 'EMPTY', text: '大屏暂无该车次' }); return; }
        cachePut(trainNo, d, n);
        cb && cb({ ok: true, data: n });
      })
      .catch(function (e) { clearTimeout(to); cb && cb({ ok: false, reason: 'ERR', text: '大屏查询失败' }); });
  }

  /* 渲染成一行 HTML（车次详情内联展示） */
  function renderInline(b) {
    if (!b) return '<span style="color:#9AA8A0">大屏暂无信息</span>';
    var g = b.gate ? ('检票口 <b>' + b.gate + '</b>') : '检票口以广播为准';
    var s = '<span style="color:' + stateColor(b.state) + '">' + b.state + '</span>';
    var extra = [];
    if (b.platform) extra.push('站台' + b.platform);
    if (b.checkTime) extra.push('检票 ' + b.checkTime);
    if (b.delayMin > 0) extra.push('<span style="color:#C0392B">晚点' + b.delayMin + '分</span>');
    return g + ' · ' + s + (extra.length ? ' · ' + extra.join(' · ') : '');
  }

  global.CRadarBoard = {
    query: queryBoard,
    normalize: normalize,
    renderInline: renderInline,
    stateColor: stateColor,
    hasBFF: hasBFF,
    TTL: TTL
  };
})(typeof window !== 'undefined' ? window : globalThis);
