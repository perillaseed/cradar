// Node 侧行为验证：mock 适配器契约(DR-29)、预售期禁选(DR-30)、晚点3h窗口(DR-27)、429/503降级(DR-12)
// 运行：node tests/test_mock_adapter.js   （纯逻辑，不依赖浏览器/canvas）
const path = require('path');
const sat = require(path.join(__dirname, '..', 'web', 'js', 'mock_adapter.js'));
const M = (globalThis.CRadarMock || sat.CRadarMock);
let pass = 0, fail = 0;
function ok(name, cond) { cond ? (pass++, console.log('  ✓ ' + name)) : (fail++, console.error('  ✗ ' + name)); }

(async function run() {
  ok('mock 暴露 enabled 开关', M && typeof M.enabled === 'boolean');

  // 预售期：今天内通过，超期 400
  // 按本地日期（与 mock/BFF 口径一致，避免 UTC 跨日偏差）
  const _d = new Date(); const _p = n => String(n).padStart(2, '0');
  const today = _d.getFullYear() + '-' + _p(_d.getMonth() + 1) + '-' + _p(_d.getDate());
  const far = new Date(Date.now() + 30 * 864e5); const farStr = far.getFullYear() + '-' + _p(far.getMonth() + 1) + '-' + _p(far.getDate());
  ok('withinPresale 今天=true', M.withinPresale(today) === true);
  ok('withinPresale 超预售期=false', M.withinPresale(far) === false);

  // 余票正常 200
  let r = await M.fetch('/cradar/ticket', { stationId: 'AOH', date: today });
  // 一期无 12306 授权：不编造余票，返回 state=UNKNOWN（BFF 同口径 E01~E05）
  ok('余票正常返回 code=200 且 state=UNKNOWN(不编造)', r.code === 200 && r.data && r.data.state === 'UNKNOWN');

  // 余票超预售期 -> 400
  r = await M.fetch('/cradar/ticket', { stationId: 'AOH', date: far });
  ok('超预售期余票 code=400', r.code === 400 && r.error === 'BEYOND_PRESALE');

  // 429 限流降级
  M.setFault('ticket', 429);
  r = await M.fetch('/cradar/ticket', { stationId: 'AOH', date: today });
  ok('429 限流返回 code=429', r.code === 429 && r.error === 'RATE_LIMITED');
  M.clearFault();

  // 503 上游失败降级
  M.setFault('ticket', 503);
  r = await M.fetch('/cradar/ticket', { stationId: 'AOH', date: today });
  ok('503 上游失败 code=503', r.code === 503 && r.error === 'UPSTREAM_ERROR');
  M.clearFault();

  // 晚点 3h 窗口：窗内给值，窗外近似，负/无不阻塞
  ok('delayApplicable 窗内(100min)=true', M.delayApplicable(100) === true);
  ok('delayApplicable 边界(180min)=true', M.delayApplicable(180) === true);
  ok('delayApplicable 窗外(240min)=false', M.delayApplicable(240) === false);
  const din = await M.fetch('/cradar/timetable', { stationId: 'AOH', depInMin: 60, date: today });
  ok('晚点窗内 delayMin 非空', din.code === 200 && din.data.delay.delayMin != null && din.data.delay.approximated === false);
  const dout = await M.fetch('/cradar/timetable', { stationId: 'AOH', depInMin: 240, date: today });
  ok('晚点窗外 delayMin=null 且 approximated=true', dout.code === 200 && dout.data.delay.delayMin === null && dout.data.delay.approximated === true);

  // 未知路径 404
  r = await M.fetch('/cradar/unknown', {});
  ok('未知路径 code=404', r.code === 404);

  console.log('\nmock adapter: ' + pass + ' passed, ' + fail + ' failed');
  process.exit(fail ? 1 : 0);
})();
