// 渲染冒烟：用伪 canvas ctx 记录调用，验证背景铺满、6 档圆环、源站、聚合标记都被绘制。
const path = require('path');
require(path.join(__dirname, '..', 'web', 'js', 'radarring.js'));
const RR = globalThis.CRadarRadarRing;
let pass = 0, fail = 0;
function ok(n, c) { c ? (pass++, console.log('  ✓ ' + n)) : (fail++, console.error('  ✗ ' + n)); }

function fakeCtx() {
  const calls = { fillRect: 0, arc: 0, stroke: 0, fillText: 0, setLineDash: 0 };
  const ctx = {
    _fills: [], _strokes: [], _texts: [],
    fillRect: () => calls.fillRect++,
    beginPath: () => {}, moveTo: () => {}, lineTo: () => {},
    arc: (x, y, r) => { calls.arc++; ctx._arcR = ctx._arcR || []; ctx._arcR.push(r); },
    stroke: function () { calls.stroke++; }, fill: function () {},
    fillText: (t) => { calls.fillText++; ctx._texts.push(t); },
    setLineDash: () => calls.setLineDash++,
    set fillStyle(v) {}, set strokeStyle(v) {}, set lineWidth(v) {}, set font(v) {}
  };
  ctx._c = calls; return ctx;
}
function fakeCanvas(w, h) { const ctx = fakeCtx(); return { width: w, height: h, getContext: () => ctx, _ctx: ctx }; }

const origin = { stationId: 'BJP', cityId: 'beijing', city: '北京', station: '北京南站', lng: 116.405, lat: 39.900 };
const stations = [
  { cityId: 'tianjin', city: '天津', station: '天津西站', lng: 117.008, lat: 39.167, duration_min: 36 },
  { cityId: 'tianjin', city: '天津', station: '天津南站', lng: 116.934, lat: 39.128, duration_min: 48 },
  { cityId: 'shijiazhuang', city: '石家庄', station: '石家庄站', lng: 114.480, lat: 38.030, duration_min: 65 },
  { cityId: 'shanghai', city: '上海', station: '上海虹桥站', lng: 121.318, lat: 31.195, duration_min: 270 },
];

const cv = fakeCanvas(390, 360);
RR.draw(cv, origin, stations, { expanded: { tianjin: true } });
const c = cv._ctx._c;

ok('背景 fillRect 铺满被调用', c.fillRect >= 1);
ok('绘制了圆环+站点弧线(arc≥7: 6环+源站+标记)', c.arc >= 7);
ok('stroke 至少 6 次(6 档圆环)', c.stroke >= 6);
ok('fillText 有文字(刻度/站名)', c.fillText >= 5);
const hasCityLabel = cv._ctx._texts.some(t => t.indexOf('天津') >= 0);
const hasSingleLabel = cv._ctx._texts.some(t => t.indexOf('石家庄') >= 0 || t.indexOf('上海') >= 0);
const hasExpandedChild = cv._ctx._texts.some(t => t.indexOf('天津南站') >= 0 || t.indexOf('天津西站') >= 0);
ok('多站城市显示城市聚合标签(天津)', hasCityLabel);
ok('单站显示站名标签', hasSingleLabel);
ok('展开态显示子站(天津西/南站)', hasExpandedChild);

// 聚合逻辑
const cl = RR.cluster(stations);
const tj = cl.find(x => x.cityId === 'tianjin');
ok('同城多站聚合 kind=city count=2', tj && tj.kind === 'city' && tj.count === 2);
ok('聚合代表值取最短(36min)', tj && tj.duration_min === 36);
const sjz = cl.find(x => x.cityId === 'shijiazhuang');
ok('单站 kind=station', sjz && sjz.kind === 'station' && sjz.count === 1);

// 归桶边界
ok('bucketOf(60)=0 整点归本桶', RR.bucketOf(60) === 0);
ok('bucketOf(61)=1 (2h01m→3h 语义的左开右闭边界)', RR.bucketOf(61) === 1);
ok('bucketOf(480)=5', RR.bucketOf(480) === 5);
ok('bucketOf(600)=null 超上限', RR.bucketOf(600) === null);

console.log('\nradarring render: ' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
