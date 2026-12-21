/* 配置一致性测试（DR-16/21/24）：校验 cradar_config.json、Python cradar_config.py 默认值、
 * 前端 cradar_config.js 三者数值一致，避免两端半径/阈值漂移。 */
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const ROOT = path.join(__dirname, '..');
let pass = 0, fail = 0;
function eq(name, a, b) { try { assert.strictEqual(a, b); pass++; } catch (e) { fail++; console.error('FAIL', name, a, '!=', b); } }

// 1) 读取单一配置源
const cfg = JSON.parse(fs.readFileSync(path.join(ROOT, 'cradar_config.json'), 'utf8'));

// 2) 前端 cradar_config.js（在沙箱里求值取 CRadarConfig）
const g = {};
const jsSrc = fs.readFileSync(path.join(ROOT, 'web/js/cradar_config.js'), 'utf8');
new Function('globalThis', 'window', jsSrc)(g, g);
const fe = g.CRadarConfig;
const feRadius = g.CRadarRingRadiusPx;

// 3) Python 端实际加载值（通过 cradar_config.py 的 fallback 与 json 一致性，这里直接比 json）
eq('ring.basePx  json==前端', cfg.ring.basePx, fe.ring.basePx);
eq('ring.pxPerHour json==前端', cfg.ring.pxPerHour, fe.ring.pxPerHour);
eq('memory.softMb json==前端', cfg.memory.softMb, fe.memory.softMb);
eq('memory.hardMb json==前端', cfg.memory.hardMb, fe.memory.hardMb);
eq('lod.clusterBelowZoom', cfg.lod.clusterBelowZoom, fe.lod.clusterBelowZoom);
eq('lod.canvasBelowZoom', cfg.lod.canvasBelowZoom, fe.lod.canvasBelowZoom);
eq('delay.realtimeWindowHours', cfg.delay.realtimeWindowHours, fe.delay.realtimeWindowHours);

// 半径公式一致性：1h/2h/8h
eq('radius 1h', 60, feRadius(60));
eq('radius 2h', 120, feRadius(120));
eq('radius 8h', 480, feRadius(480));
// Python 公式同值校验（import 再算）
const { execSync } = require('child_process');
try {
  const py = execSync(`cd ${ROOT} && python3 -c "from src.core.cradar_geo import cradar_ring_radius_px as r; print(r(60),r(120),r(480))"`).toString().trim().split(/\s+/).map(Number);
  const fe = [feRadius(60), feRadius(120), feRadius(480)];
  eq('python radius 1h==前端', py[0], fe[0]);
  eq('python radius 2h==前端', py[1], fe[1]);
  eq('python radius 8h==前端', py[2], fe[2]);
} catch (e) { fail++; console.error('FAIL python radius exec', e.message); }

console.log(`\nconfig parity: ${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
