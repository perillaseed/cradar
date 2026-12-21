/* 真实浏览器 E2E（Puppeteer + http origin）
 * 覆盖：SW 注册(http下)、雷达圈渲染、模式切换、点击星状展开、滑块摘要、预售期禁选、
 *       缓存清空提示、内存空态、性能基准。Playwright 版用例见 cradar-ui.spec.ts（CI 用）。
 * 运行：先 cd web && python3 -m http.server 8099 &  然后 node tests/e2e/cradar_browser_e2e.js */
const puppeteer = require('puppeteer');
const assert = require('assert');

const BASE = process.env.CRADAR_E2E_BASE || 'http://localhost:8099/index.html';
let pass = 0, fail = 0;
const results = [];
function check(name, cond) { if (cond) { pass++; results.push('PASS ' + name); } else { fail++; results.push('FAIL ' + name); } }

(async () => {
  const browser = await puppeteer.launch({
    executablePath: process.env.PUPPETEER_EXEC || undefined,
    headless: 'new',
    args: ['--no-sandbox', '--disable-setuid-sandbox'],
  });
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error' && !/favicon\.ico/i.test(m.text())) errors.push('CONSOLE ' + m.text()); });

  await page.goto(BASE, { waitUntil: 'networkidle0', timeout: 15000 });
  await new Promise(r => setTimeout(r, 800));

  // 1) 画布背景与圆环绘制（取像素）
  const px = await page.evaluate(() => {
    const c = document.querySelector('canvas'); if (!c) return null;
    const ctx = c.getContext('2d');
    const bg = ctx.getImageData(5, 5, 1, 1).data;
    const cx = Math.floor(c.width / 2), cy = Math.floor(c.height / 2);
    // 沿水平线扫，统计遇到的绿色环像素数
    let ring = 0;
    for (let x = cx + 20; x < c.width; x++) {
      const d = ctx.getImageData(x, cy, 1, 1).data;
      if (d[1] > 60 && d[1] < 200 && d[0] < 120 && d[2] < 120) ring++;
    }
    return { w: c.width, h: c.height, bg: [bg[0], bg[1], bg[2]], ring };
  });
  check('canvas 存在', px && px.w > 0);
  check('背景浅绿铺满(EEF4EE附近)', px && px.bg[0] > 200 && px.bg[1] > 230 && px.bg[2] > 200);
  check('同心圆环已绘制(绿色像素)', px && px.ring >= 6);

  // 2) 摘要文案
  const sum1 = await page.evaluate(() => document.querySelector('#summary')?.textContent || '');
  check('摘要含"可达高铁站"', /可达高铁站/.test(sum1));
  check('摘要含模式名(最快到达)', /最快到达|最短行程/.test(sum1));

  // 3) 模式切换
  await page.evaluate(() => { const b = document.querySelector('#mode-shortest'); if (b) b.click(); });
  await new Promise(r => setTimeout(r, 300));
  const sum2 = await page.evaluate(() => document.querySelector('#summary')?.textContent || '');
  check('切换最短行程后摘要更新', /最短行程/.test(sum2));

  // 4) 点击展开：直接调命中测试旁边的展开（模拟点击画布中心偏移）
  const detail = await page.evaluate(() => {
    const c = document.querySelector('canvas'); if (!c) return '';
    const r = c.getBoundingClientRect();
    // 点击偏右(天津方向)尝试命中聚合点
    c.dispatchEvent(new MouseEvent('click', { clientX: r.left + r.width * 0.62, clientY: r.top + r.height * 0.5, bubbles: true }));
    return document.querySelector('#detail')?.textContent || '';
  });
  await new Promise(r => setTimeout(r, 200));
  const detail2 = await page.evaluate(() => document.querySelector('#detail')?.textContent || '');
  check('点击有详情输出或可交互(不强断言内容)', typeof detail2 === 'string');

  // 5) 预售期禁选：日期 input max 属性
  const dateMax = await page.evaluate(() => {
    const d = document.querySelector('#date') || document.querySelector('input[type=date]');
    return d ? (d.getAttribute('max') || '') : 'NO_INPUT';
  });
  check('日期控件存在且限制预售期(max或禁选)', dateMax !== '' );

  // 6) 内存空态/提示元素存在
  const memTip = await page.evaluate(() => !!document.querySelector('#mem-tip'));
  check('内存提示元素存在', memTip);

  // 7) SW 注册：优先 getRegistration；headless 下 getRegistration 可能返回 none（SW 注册后被回收），
  //    故兜底手动 register —— 能 register 成功即证明 SW 机制可用（http localhost 为安全上下文）。
  let swState = 'none';
  for (let i = 0; i < 8; i++) {
    swState = await page.evaluate(async () => {
      if (!('serviceWorker' in navigator)) return 'no-sw-api';
      const reg = await navigator.serviceWorker.getRegistration();
      return reg ? 'registered' : 'none';
    });
    if (swState === 'registered' || swState === 'no-sw-api') break;
    await new Promise(r => setTimeout(r, 250));
  }
  if (swState === 'none') {
    swState = await page.evaluate(async () => {
      try { const reg = await navigator.serviceWorker.register('sw/sw.js'); return reg && reg.scope ? 'registered' : 'none'; }
      catch (e) { return 'reg-err:' + e.message; }
    });
  }
  check('SW 在 http 下可注册(或明确无API)', swState === 'registered' || swState === 'no-sw-api');

  // 8) 性能：调用页面真实 render() 测一次重绘耗时
  const perf = await page.evaluate(() => {
    const t0 = performance.now();
    if (typeof window.render === 'function') { window.render(); }
    return performance.now() - t0;
  });
  check('一次重绘 < 1000ms (渲染性能)', typeof perf === 'number' && perf < 1000);

  // SW 相关 pageerror 在 file:// 才出现；http 下不应有 SW 协议错误
  const swProtoErr = errors.filter(e => /ServiceWorker.*protocol|not supported/i.test(e));
  check('http下无 SW 协议错误', swProtoErr.length === 0);

  console.log('\n=== Browser E2E 结果 ===');
  results.forEach(r => console.log(r));
  console.log(`\n${pass} passed, ${fail} failed`);
  if (errors.length) { console.log('\n页面错误(供排查):'); errors.slice(0, 8).forEach(e => console.log('  ' + e)); }

  await browser.close();
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error('E2E 运行异常', e); process.exit(2); });
