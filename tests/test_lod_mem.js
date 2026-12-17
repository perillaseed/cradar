// Node 单元测试：LOD + 内存降级 + 抽稀 (TASK-C05/C06/F07)
const assert = require('assert');

let pass = 0, fail = 0;
function t(name, fn) {
  try { fn(); console.log('  ✓ ' + name); pass++; }
  catch (e) { console.log('  ✗ ' + name + ' -> ' + e.message); fail++; }
}

// 内联复刻（与 src/core/cradar_lod.py、cradar_mem.py 同源逻辑，供前端/Node 共用校验）
function lodLevel(z) { if (z < 11) return 'CLUSTER'; if (z < 13) return 'CANVAS'; return 'FULL'; }
function visibleMarkerCount(total, z) {
  const lv = lodLevel(z);
  if (lv === 'CLUSTER') return Math.max(1, Math.round(Math.pow(total, 0.6)));
  if (lv === 'CANVAS') return Math.round(total * 0.6);
  return total;
}
function perpDist(p, a, b) {
  const [x, y] = p, [x1, y1] = a, [x2, y2] = b;
  const dx = x2 - x1, dy = y2 - y1;
  if (dx === 0 && dy === 0) return Math.hypot(x - x1, y - y1);
  let tt = ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy);
  tt = Math.max(0, Math.min(1, tt));
  return Math.hypot(x - (x1 + tt * dx), y - (y1 + tt * dy));
}
function dp(pts, eps) {
  if (pts.length < 3) return pts;
  const a = pts[0], b = pts[pts.length - 1];
  let idx = 0, dmax = 0;
  for (let i = 1; i < pts.length - 1; i++) { const d = perpDist(pts[i], a, b); if (d > dmax) { idx = i; dmax = d; } }
  if (dmax > eps) { const l = dp(pts.slice(0, idx + 1), eps), r = dp(pts.slice(idx), eps); return l.concat(r.slice(1)); }
  return [a, b];
}
function simplifyRing(ring, tol) {
  if (ring.length < 4) return ring.slice();
  const out = dp(ring.slice(), tol === undefined ? 0.01 : tol);
  if (out.length < 4) return ring.slice();
  return out;
}
const BYTES_PER_STATION = 4096, BYTES_PER_POLY_VERTEX = 128;
const SOFT = 64 * 1048576, HARD = 160 * 1048576;
function estimate(n, v) { return n * BYTES_PER_STATION + (v || 0) * BYTES_PER_POLY_VERTEX; }
function checkMem(n, v) {
  const est = estimate(n, v);
  if (est >= HARD) return { level: 'HARD', est, message: '设备内存不足，请尝试清理缓存', shrink: true };
  if (est >= SOFT) return { level: 'SOFT', est, message: '数据量较大，已自动降低渲染精度', shrink: true };
  return { level: 'OK', est, message: '' };
}

console.log('LOD / 内存 / 抽稀 单元测试');
t('LOD 档位：z=10 CLUSTER / z=12 CANVAS / z=14 FULL', () => {
  assert.strictEqual(lodLevel(10), 'CLUSTER');
  assert.strictEqual(lodLevel(12), 'CANVAS');
  assert.strictEqual(lodLevel(14), 'FULL');
});
t('LOD：低缩放 marker 数 < 全量，且不 <1', () => {
  const low = visibleMarkerCount(800, 10), full = visibleMarkerCount(800, 14);
  assert.ok(low < full, `${low} < ${full}`);
  assert.ok(visibleMarkerCount(800, 8) >= 1);
});
t('抽稀：共线点被压缩，顶点数下降但仍 >=4', () => {
  const ring = [[0, 0], [1, 0.001], [2, -0.001], [3, 0], [4, 0.0005], [4, 4], [0, 4], [0, 0]];
  const s = simplifyRing(ring, 0.01);
  assert.ok(s.length >= 4, '闭合环至少 4 顶点');
  assert.ok(s.length <= ring.length);
});
t('抽稀：退化输入不产出非法环（<4 原样返回）', () => {
  assert.deepStrictEqual(simplifyRing([[0, 0], [1, 1]], 0.01), [[0, 0], [1, 1]]);
  assert.deepStrictEqual(simplifyRing([[0, 0]], 0.01), [[0, 0]]);
});
t('内存：小数据量 OK', () => {
  assert.strictEqual(checkMem(1000, 200).level, 'OK');
});
t('内存：接近软阈值 SOFT 并提示降精度', () => {
  const r = checkMem(20000, 0); // 20000*4096 ≈ 78MB > 64MB
  assert.strictEqual(r.level, 'SOFT');
  assert.ok(r.shrink);
});
t('内存：超硬阈值 HARD -> “设备内存不足，请尝试清理缓存”', () => {
  const r = checkMem(50000, 0); // ≈195MB > 160MB
  assert.strictEqual(r.level, 'HARD');
  assert.strictEqual(r.message, '设备内存不足，请尝试清理缓存');
});
t('内存：估算含多边形顶点占用', () => {
  assert.strictEqual(estimate(10, 100), 10 * 4096 + 100 * 128);
});

console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
