// CRadar BFF 本地 Mock 适配器 (TASK-E00, 绑定 FR-IF-01)
// 一期 L0 零成本档不部署真实 BFF 时，前端可开关 mock 模式：
//   - 返回 时刻表 / 检票口 / 余票 / 晚点 四类数据的假响应；
//   - 可注入 429(限流) / 503(上游失败) 错误，用于验证降级展示；
//   - 接口形状对齐《BFF 接口契约摘要》(DR-29)：{code,data,error}。
// 真实后端 (TASK-E01~E05) 就绪后，把 CRadarMock.enabled 置 false 即走 fetch 真实网关。
(function (global) {
  'use strict';

  var LATENCY_MS = 30;              // 模拟网络时延
  var PRESALE_DAYS = 15;            // 预售期(DR-30)
  var DELAY_WINDOW_MIN = 180;       // 12306 正晚点仅未来 3h (DR-27)

  // 可控故障注入开关（演示/测试用）
  var fault = { ticket: null, gate: null, timetable: null }; // null | 429 | 503

  function now0() { return Date.now(); }
  // 本地日期口径（与 BFF cradar_bff.py 一致）：按本地 0 点计算，避免 UTC 偏移误判
  function localDateStr(ts) { var d = new Date(ts == null ? now0() : ts); d.setHours(0, 0, 0, 0); return d.getTime(); }
  function withinPresale(dateStr) {
    if (!dateStr) return true;
    var d = new Date(dateStr + 'T00:00:00');
    if (isNaN(d.getTime())) return false;
    var today = localDateStr();
    var max = localDateStr(now0() + (PRESALE_DAYS - 1) * 864e5);
    var t = d.getTime();
    return t >= today && t <= max;
  }
  function delayApplicable(depInMin) { return depInMin != null && depInMin >= 0 && depInMin <= DELAY_WINDOW_MIN; }

  // 假数据生成器：余票三态有票/候补/无票；检票口 A1~B20；晚点 0~25min
  // 一期无 12306 授权：不编造余票，与 BFF 同口径返回 UNKNOWN（E01~E05）
  function fakeTicket(stationId) {
    return { stationId: stationId, state: 'UNKNOWN', note: '余票需官方数据', available: null };
  }
  function fakeGate(stationId) {
    var h = (stationId || 'x').split('').reduce(function (a, c) { return a + c.charCodeAt(0); }, 0);
    return { stationId: stationId, gate: 'A' + (1 + (h % 20)), status: h % 3 === 0 ? '候车中' : '待检', ttlSec: 1800 };
  }
  function fakeDelay(stationId, depInMin) {
    if (!delayApplicable(depInMin)) return { stationId: stationId, delayMin: null, approximated: depInMin != null && depInMin > DELAY_WINDOW_MIN };
    var h = (stationId || 'x').split('').reduce(function (a, c) { return a + c.charCodeAt(0); }, 0);
    return { stationId: stationId, delayMin: h % 26, approximated: false };
  }

  function respond(code, data, error) { return { code: code, data: data, error: error || null }; }

  // 统一入口：mockFetch(path, params) -> Promise<{code,data,error}>
  function mockFetch(path, params) {
    params = params || {};
    return new Promise(function (resolve) {
      setTimeout(function () {
        if (path.indexOf('/cradar/ticket') >= 0) {
          if (fault.ticket) return resolve(respond(fault.ticket, null, fault.ticket === 429 ? 'RATE_LIMITED' : 'UPSTREAM_ERROR'));
          if (!withinPresale(params.date)) return resolve(respond(400, null, 'BEYOND_PRESALE'));
          return resolve(respond(200, fakeTicket(params.stationId)));
        }
        if (path.indexOf('/cradar/gate') >= 0) {
          if (fault.gate) return resolve(respond(fault.gate, null, fault.gate === 429 ? 'RATE_LIMITED' : 'UPSTREAM_ERROR'));
          return resolve(respond(200, fakeGate(params.stationId)));
        }
        if (path.indexOf('/cradar/timetable') >= 0) {
          if (fault.timetable) return resolve(respond(fault.timetable, null, 'UPSTREAM_ERROR'));
          if (!withinPresale(params.date)) return resolve(respond(400, null, 'BEYOND_PRESALE'));
          return resolve(respond(200, { stationId: params.stationId, delay: fakeDelay(params.stationId, params.depInMin), trains: [] }));
        }
        return resolve(respond(404, null, 'NOT_FOUND'));
      }, LATENCY_MS);
    });
  }

  global.CRadarMock = {
    enabled: true,               // 总开关：false 时页面应走真实 fetch
    fetch: mockFetch,
    setFault: function (kind, code) { fault[kind] = code; },   // kind: ticket|gate|timetable; code: null|429|503
    clearFault: function () { fault = { ticket: null, gate: null, timetable: null }; },
    withinPresale: withinPresale,
    delayApplicable: delayApplicable,
    PRESALE_DAYS: PRESALE_DAYS,
    DELAY_WINDOW_MIN: DELAY_WINDOW_MIN
  };
})(typeof window !== 'undefined' ? window : globalThis);
