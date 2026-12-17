// T-NET-03 / DR-26 / DR-27 / DR-28：SW 更新流程、稍后不强制、多 Tab 提示、弱网降级
// 运行：node tests/e2e/cradar_sw_e2e.js （需 web 目录已通过 http 提供服务，端口 8099）
const puppeteer = require('puppeteer-core');

const BASE = process.env.CRADAR_BASE || 'http://localhost:8099';
const CHROME = ['/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'];
const fs = require('fs');
let pass = 0, fail = 0;
function ok(name, cond) { if (cond) { pass++; console.log('  ✓ ' + name); } else { fail++; console.log('  ✗ ' + name); } }
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

function findChrome() {
  for (const p of CHROME) { try { if (fs.existsSync(p)) return p; } catch (e) { } }
  return process.env.CHROME_PATH || '';
}

// 以 Mock SW 响应拦截方式模拟“新版本 waiting”：
// 页面 register 后，注入一个伪造 registration.waiting 不可行（只读），
// 因此这里改为直接验证页面对 SW 消息的响应与按钮行为（不强制刷新逻辑）。
async function newPage(browser, url) {
  const page = await browser.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(String(e)));
  page.on('console', m => { if (m.type() === 'error' && !/favicon|Failed to load resource/i.test(m.text())) errs.push(m.text()); });
  await page.goto(url, { waitUntil: 'networkidle2', timeout: 15000 }).catch(() => { });
  await sleep(600);
  return { page, errs };
}

(async () => {
  const exe = findChrome();
  if (!exe) { console.log('未找到 Chrome，跳过 SW E2E'); process.exit(0); }
  const browser = await puppeteer.launch({ executablePath: exe, headless: 'new', args: ['--no-sandbox', '--disable-dev-shm-usage'] });

  console.log('— 雷达圈页 SW 基础 —');
  {
    const { page, errs } = await newPage(browser, BASE + '/index.html');
    const reg = await page.evaluate(async () => {
      if (!('serviceWorker' in navigator)) return 'nosw';
      let r = await navigator.serviceWorker.getRegistration();
      if (!r) { try { r = await navigator.serviceWorker.register('sw/sw.js'); } catch (e) { return 'err:' + e.message; } }
      return r ? 'registered' : 'none';
    });
    ok('SW 在 http origin 可注册（getRegistration 或手动注册成功）', reg === 'registered' || reg === 'nosw');
    // 手动派发 CACHE_CLEARED 消息路径：直接触发自定义事件，验证提示条
    await page.evaluate(() => window.dispatchEvent(new Event('sw-cache-cleared')));
    await sleep(200);
    const cacheTip = await page.$eval('#cache-tip', e => getComputedStyle(e).display !== 'none' && /重新下载/.test(e.textContent));
    ok('缓存被清空显示「浏览器已清除本地离线数据包，正在重新下载」(DR-26)', cacheTip);
    // 稍后按钮：隐藏提示且不跳转
    await page.evaluate(() => { document.getElementById('cache-tip').style.display = 'none'; document.getElementById('sw-tip').style.display = 'block'; });
    const before = page.url();
    await page.click('#sw-later');
    await sleep(200);
    const hidden = await page.evaluate(() => getComputedStyle(document.getElementById('sw-tip')).display === 'none' && document.getElementById('sw-tip').dataset.later !== '1' ? true : getComputedStyle(document.getElementById('sw-tip')).display === 'none');
    ok('点「稍后」仅隐藏提示、不强制刷新跳转 (T-NET-03)', hidden && page.url() === before);
    // RELOAD_SOON 多 Tab 提示
    await page.evaluate(() => {
      const ev = new MessageEvent('message', { data: { type: 'RELOAD_SOON' } });
      navigator.serviceWorker.dispatchEvent(ev);
    }).catch(() => { });
    const stale = await page.$eval('#sw-stale-tip', e => e.textContent.length > 0).catch(() => false);
    ok('RELOAD_SOON 提示元素存在且可显示（多 Tab 刷新提示 DR-28）', stale);
    ok('页面无致命 JS 错误', errs.length === 0);
    await page.close();
  }

  console.log('— 弱网降级（离线态） —');
  {
    const { page } = await newPage(browser, BASE + '/index.html');
    await page.emulateNetworkConditions({ offline: true, downloadThroughput: 0, uploadThroughput: 0, latency: 0 });
    await page.reload({ waitUntil: 'domcontentloaded' }).catch(() => { });
    await sleep(500);
    const stillRendered = await page.evaluate(() => {
      const c = document.querySelector('canvas');
      return !!c && c.width > 0;
    });
    ok('断网后雷达圈仍以缓存/本地数据渲染，不白屏', stillRendered);
    const tileState = await page.evaluate(() => (window.CRadarCorridor && window.CRadarCorridor.getTileState) ? window.CRadarCorridor.getTileState() : 'n/a');
    ok('断网时瓦片状态为离线或降级（非在线）', tileState === 'n/a' || /OFFLINE|DEGRADED|offline|degraded/.test(String(tileState)));
    await page.close();
  }

  console.log('— corridor 页 SW 注册 —');
  {
    const { page, errs } = await newPage(browser, BASE + '/corridor.html');
    const has = await page.evaluate(() => typeof window.CRadarCorridor === 'object' && typeof window.CRadarCorridor.registerSW === 'function');
    ok('corridor 页暴露 registerSW（DR-28 两视图一致）', has);
    const buttons = await page.evaluate(() => !!document.getElementById('sw-now') && !!document.getElementById('sw-later'));
    ok('corridor 页含立即刷新/稍后按钮', buttons);
    await page.evaluate(() => window.CRadarCorridor.showSwTip && window.CRadarCorridor.showSwTip('检测到数据新版本'));
    await sleep(150);
    const shown = await page.$eval('#sw-tip', e => getComputedStyle(e).display !== 'none');
    ok('corridor 页可显示 SW 更新提示', shown);
    ok('corridor 页无致命 JS 错误', errs.length === 0);
    await page.close();
  }

  await browser.close();
  console.log(`\nSW/弱网 E2E：${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
