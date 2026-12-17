// CRadar 真实浏览器 E2E (TASK-F03/F04, 绑定 DR-09/DR-13/DR-20/DR-26/DR-28/DR-30)
// 运行：npx playwright test tests/e2e  （需先 npm i -D @playwright/test）
import { test, expect } from '@playwright/test';

const BASE = process.env.CRADAR_BASE || 'http://127.0.0.1:8080/index.html';

test.beforeEach(async ({ page }) => {
  await page.goto(BASE);
  await page.waitForTimeout(300);
});

test('雷达圈：背景与 6 档圆环真实绘制', async ({ page }) => {
  const info = await page.evaluate(() => {
    const c = document.querySelector('canvas');
    if (!c) return null;
    const ctx = c.getContext('2d');
    const d = ctx.getImageData(0, 0, c.width, c.height).data;
    let green = 0, nonBg = 0;
    for (let i = 0; i < d.length; i += 4) {
      const r = d[i], g = d[i + 1], b = d[i + 2];
      if (g > r && g > b && g > 80) green++;
      if (!(r === 238 && g === 244 && b === 238)) nonBg++;
    }
    return { w: c.width, h: c.height, green, nonBg };
  });
  expect(info).not.toBeNull();
  expect(info!.green).toBeGreaterThan(100);   // 圆环/标记绿像素存在
  expect(info!.nonBg).toBeGreaterThan(1000);  // 背景+内容已绘制
});

test('模式开关：最快到达(默认) 与 最短行程 切换后摘要变化', async ({ page }) => {
  const t0 = await page.textContent('#summary');
  await page.click('#mode-shortest');
  const t1 = await page.textContent('#summary');
  expect(t0).toContain('最快到达');
  expect(t1).toContain('最短行程');
  expect(t0).not.toEqual(t1);
});

test('时长滑块：拖动实时重绘并更新摘要计数', async ({ page }) => {
  const before = await page.textContent('#summary');
  await page.$eval('#range-max', (el: HTMLInputElement) => {
    el.value = '3'; el.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await page.waitForTimeout(150);
  const after = await page.textContent('#summary');
  expect(after).toMatch(/当前筛选/);
  expect(after).not.toEqual(before);
});

test('城市聚合：点击城市星状展开子站，再点击收起', async ({ page }) => {
  const city = page.locator('text=/天津/').first();
  await city.click();
  await page.waitForTimeout(150);
  const expanded = await page.textContent('#detail');
  expect(expanded).toMatch(/天津西|天津南/);
  await city.click();
  await page.waitForTimeout(150);
  const collapsed = await page.textContent('#detail');
  expect(collapsed).not.toMatch(/天津西[\s\S]*天津南/);
});

test('余票：手动点击触发查询，不自动轮询', async ({ page }) => {
  let reqs = 0;
  page.on('request', r => { if (r.url().includes('/cradar/ticket')) reqs++; });
  await page.waitForTimeout(600);
  expect(reqs).toBe(0);                    // 不自动查
  await page.click('#station-shijiazhuang');
  await page.waitForTimeout(200);
  expect(reqs).toBeGreaterThanOrEqual(1);  // 手动才查
});

test('预售期：日期选择器禁用超预售期日期', async ({ page }) => {
  const disabled = await page.$eval('#date-picker', (el: HTMLInputElement) => el.max);
  expect(disabled).toBeTruthy();
  const today = new Date().toISOString().slice(0, 10);
  expect(disabled! >= today).toBeTruthy();
});

test('SW 更新：出现提示后选“稍后”不强制刷新 (T-NET-03)', async ({ page }) => {
  let reloaded = false;
  page.on('framenavigated', () => { reloaded = true; });
  await page.evaluate(() => window.dispatchEvent(new CustomEvent('cradar-sw-update')));
  await page.waitForTimeout(200);
  const tip = page.locator('#sw-tip');
  await expect(tip).toBeVisible();
  await page.click('#sw-later');
  await page.waitForTimeout(300);
  expect(reloaded).toBeFalsy();             // 稍后 -> 不刷新
  await expect(tip).toBeHidden();
});

test('缓存清空：显示“浏览器已清除本地离线数据包，正在重新下载”', async ({ page }) => {
  await page.evaluate(() => window.dispatchEvent(new CustomEvent('cradar-cache-cleared')));
  await expect(page.locator('#cache-tip')).toHaveText(/浏览器已清除本地离线数据包，正在重新下载/);
});

test('弱网：SWR 先显旧缓存并提示“数据更新中”', async ({ page }) => {
  await page.evaluate(() => window.dispatchEvent(new CustomEvent('cradar-sw-force-stale')));
  await expect(page.locator('#sw-stale-tip')).toBeVisible();
});
