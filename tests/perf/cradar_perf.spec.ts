// CRadar 性能基准回归 (TASK-F07, 绑定 NFR-PERF-01/02/03)
// 阈值：离线计算 <50ms、首屏渲染 <1s、首屏可交互 <3s。CI 可跑，超出告警不阻断。
import { test, expect } from '@playwright/test';

const BASE = process.env.CRADAR_BASE || 'http://127.0.0.1:8080/index.html';
const BUDGET = { computeMs: 50, renderMs: 1000, fcpMs: 3000 };

test('算法离线计算 < 50ms（1000 站）', async ({ page }) => {
  await page.goto(BASE);
  const ms = await page.evaluate(() => {
    const stations = Array.from({ length: 1000 }, (_, i) => ({
      stationId: 'S' + i, cityId: 'C' + (i % 300), city: '城' + (i % 300),
      station: '站' + i, lng: 116 + (i % 60) * 0.1, lat: 39 + (i % 30) * 0.1,
      duration_min: 30 + (i % 400)
    }));
    const t0 = performance.now();
    // 复用页面暴露的聚合+归桶（纯计算，不含绘制）
    const clustered = window.CRadarRadarRing.cluster(stations);
    const inBucket = stations.filter(s => window.CRadarRadarRing.bucketOf(s.duration_min) !== null);
    return { ms: performance.now() - t0, clustered: clustered.length, inBucket: inBucket.length };
  });
  expect(ms.ms).toBeLessThan(BUDGET.computeMs);
});

test('雷达圈首屏渲染 < 1s', async ({ page }) => {
  const t0 = Date.now();
  await page.goto(BASE);
  await page.waitForSelector('canvas');
  await page.waitForFunction(() => {
    const c = document.querySelector('canvas');
    if (!c) return false;
    const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let g = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 1] > 80 && d[i + 1] > d[i]) g++;
    return g > 100;
  }, { timeout: BUDGET.renderMs });
  expect(Date.now() - t0).toBeLessThan(BUDGET.renderMs);
});

test('首屏可交互 FCP < 3s（Performance API）', async ({ page }) => {
  await page.goto(BASE);
  const fcp = await page.evaluate(() => new Promise<number>(resolve => {
    const po = new PerformanceObserver(list => {
      for (const e of list.getEntries()) if (e.name === 'first-contentful-paint') resolve(e.startTime);
    });
    po.observe({ type: 'paint', buffered: true });
    setTimeout(() => resolve(99999), 3000);
  }));
  expect(fcp).toBeLessThan(BUDGET.fcpMs);
});

test('LOD：低缩放聚合数 < 全量 marker 数（DR-24）', async ({ page }) => {
  await page.goto(BASE);
  const r = await page.evaluate(() => {
    const total = 800;
    const lod = window.CRadarLOD;
    return { low: lod.visibleMarkerCount(total, 10), mid: lod.visibleMarkerCount(total, 12),
             full: lod.visibleMarkerCount(total, 14) };
  });
  expect(r.low).toBeLessThan(r.full);
  expect(r.mid).toBeLessThanOrEqual(r.full);
});
