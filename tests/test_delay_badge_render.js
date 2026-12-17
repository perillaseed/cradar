// 晚点角标 Canvas 渲染接线测试 (DR-27)
// 验证 draw() 把 ReachResult 的 delay 字段经 cradarDelayBadge 画进画布：
//   LIVE -> “晚点X分”；PRECURSOR/approx -> “约晚X分·仅供参考”；无晚点 -> 不画角标。
const path = require('path');
require(path.join(__dirname, '..', 'web', 'js', 'radarring.js'));
const RR = globalThis.CRadarRadarRing;
let pass = 0, fail = 0;
function ok(n, c) { c ? (pass++, console.log('  ✓ ' + n)) : (fail++, console.error('  ✗ ' + n)); }

function fakeCtx() {
  const texts = [];
  const ctx = {
    _texts: texts, _fills: 0,
    fillRect: () => {}, beginPath: () => {}, moveTo: () => {}, lineTo: () => {},
    arc: () => {}, stroke: () => {}, fill: () => {}, setLineDash: () => {},
    save: () => {}, restore: () => {},
    measureText: (t) => ({ width: String(t).length * 6 }),
    fillText: (t) => { texts.push(t); },
    set fillStyle(v) {}, set strokeStyle(v) {}, set lineWidth(v) {}, set font(v) {}
  };
  return ctx;
}
function fakeCanvas() { const ctx = fakeCtx(); return { width: 390, height: 360, getContext: () => ctx, _ctx: ctx }; }

const origin = { stationId: 'BJP', cityId: 'beijing', city: '北京', station: '北京南站', lng: 116.385, lat: 39.871 };

// 场景1：LIVE 实时晚点（单站）
const cv1 = fakeCanvas();
RR.draw(cv1, origin, [
  { cityId: 'jinan', city: '济南', station: '济南西站', lng: 116.897, lat: 36.667,
    duration_min: 96, delay_min: 15, delay_source: 'LIVE', delay_approx: false }
], {});
const t1 = cv1._ctx._texts.join('|');
ok('LIVE 晚点角标出现在画布(晚点15分)', /晚点15分/.test(t1));
ok('LIVE 角标不带“仅供参考”', !/仅供参考/.test(t1));

// 场景2：PRECURSOR 前站推算（近似，须标注仅供参考）
const cv2 = fakeCanvas();
RR.draw(cv2, origin, [
  { cityId: 'nanjing', city: '南京', station: '南京南站', lng: 118.795, lat: 31.974,
    duration_min: 261, delay_min: 22, delay_source: 'PRECURSOR', delay_approx: true }
], {});
const t2 = cv2._ctx._texts.join('|');
ok('PRECURSOR 角标含“约晚22分”', /约晚22分/.test(t2));
ok('PRECURSOR 近似角标带“仅供参考”', /仅供参考/.test(t2));

// 场景3：无晚点（计划时刻）不画角标
const cv3 = fakeCanvas();
RR.draw(cv3, origin, [
  { cityId: 'shijiazhuang', city: '石家庄', station: '石家庄站', lng: 114.480, lat: 38.030,
    duration_min: 65, delay_min: 0, delay_source: 'SCHEDULE' }
], {});
const t3 = cv3._ctx._texts.join('|');
ok('计划时刻(无晚点)不画任何晚点角标', !/晚点|约晚/.test(t3));

// 场景4：城市聚合，代表站(最短)带晚点 -> 聚合点画角标；展开子站各自角标
const cv4 = fakeCanvas();
RR.draw(cv4, origin, [
  { cityId: 'tianjin', city: '天津', station: '天津西站', lng: 117.008, lat: 39.167,
    duration_min: 30, delay_min: 5, delay_source: 'LIVE' },
  { cityId: 'tianjin', city: '天津', station: '天津南站', lng: 116.934, lat: 39.128,
    duration_min: 48, delay_min: 12, delay_source: 'LIVE' }
], { expanded: { tianjin: true } });
const t4 = cv4._ctx._texts.join('|');
ok('聚合主点画代表站(最短)晚点角标(晚点5分)', /晚点5分/.test(t4));
ok('展开子站各画自己的晚点角标(天津南 晚点12分)', /晚点12分/.test(t4));

// cluster 携带 delay 代表值
const cl = RR.cluster([
  { cityId: 'tianjin', city: '天津', station: '天津西站', lng: 1, lat: 1, duration_min: 30, delay_min: 5, delay_source: 'LIVE' },
  { cityId: 'tianjin', city: '天津', station: '天津南站', lng: 1, lat: 1, duration_min: 48, delay_min: 12, delay_source: 'LIVE' }
]);
const tj = cl.find(x => x.cityId === 'tianjin');
ok('cluster 城市聚合携带代表站 delay_min=5(最短站)', tj && tj.delay_min === 5 && tj.delay_source === 'LIVE');

console.log('\n晚点角标渲染: ' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
