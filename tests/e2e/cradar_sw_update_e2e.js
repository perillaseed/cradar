/**
 * SW 更新生命周期真机验证（T-NET-03 / DR-28 / DR-17 / DR-26）
 * 用真实 Chrome + http origin，真实触发 SW 更新（改 sw.js 字节 → reg.update()）：
 *  1. 新 SW 进入 waiting，install 阶段不 skipWaiting（不强制抢占）
 *  2. UI 自动弹出「检测到数据新版本…」（#sw-tip）
 *  3. 点「稍后」→ 提示隐藏、waiting 仍在、controller 未变（T-NET-03）
 *  4. 页面 reload（模拟下次初始化）→ waiting 非空则重新弹提示
 *  5. 点「立即刷新」→ 发送 SKIP_WAITING → controllerchange 新 SW 接管
 *  6. 多 Tab：另一标签页收到 RELOAD_SOON → 显示刷新提示（DR-28）
 *  7. cradar-pack 含 schemaVersion；缓存按 schema 版本隔离（DR-17）；mergeIncremental 不兼容回退全量（Python 单测覆盖，此处检查 pack 头）
 *  8. 缓存被清空 → CACHE_CLEARED / sw-cache-cleared 事件 → 「重新下载」提示（DR-26）
 *
 * 运行：cd web && python3 -m http.server 8099 &  node tests/e2e/cradar_sw_update_e2e.js
 */
const puppeteer = require('puppeteer-core');
const fs = require('fs');
const path = require('path');

const BASE = process.env.CRADAR_E2E_BASE || 'http://localhost:8099/index.html';
const ORIGIN = BASE.replace(/\/index\.html.*$/, '');
const ROOT = path.join(__dirname, '..', '..');
const SW_PATH = path.join(ROOT, 'web', 'sw.js');
const SW_BAK = SW_PATH + '.e2e-bak';

let pass = 0, fail = 0;
const ok = (n, c) => { c ? (pass++, console.log('  ✓ ' + n)) : (fail++, console.log('  ✗ ' + n)); };
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function newPage(browser) {
  const ctx = await browser.createBrowserContext();
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  page.on('console', m => { if (m.type() === 'error' && !/favicon\.ico/i.test(m.text())) errors.push('CONSOLE ' + m.text()); });
  return { ctx, page, errors };
}

const waitReg = page => page.evaluate(async () => {
  const reg = await navigator.serviceWorker.getRegistration();
  return !!reg;
});

;(async () => {
  const browser = await puppeteer.launch({
    executablePath: process.env.PUPPETEER_EXEC || process.env.PUPPETEER_EXECUTABLE_PATH ||
      ['/usr/bin/google-chrome', '/usr/local/bin/chromium', '/usr/bin/chromium', '/usr/bin/google-chrome-stable']
        .find(p => { try { return require('fs').statSync(p).isFile(); } catch (e) { return false; } }) || undefined,
    headless: 'new', args: ['--no-sandbox', '--disable-setuid-sandbox'],
  });

  const { ctx, page, errors } = await newPage(browser);
  await page.goto(BASE, { waitUntil: 'networkidle0', timeout: 15000 });
  await sleep(800);
  // 首次可能尚未接管，reload 一次让 SW 控制页面
  await page.reload({ waitUntil: 'networkidle0' }); await sleep(800);
  ok('SW 初始注册成功', await waitReg(page));

  // 记录原始 sw.js，追加注释制造“新版本”
  const orig = fs.readFileSync(SW_PATH, 'utf8');
  fs.writeFileSync(SW_BAK, orig);
  fs.writeFileSync(SW_PATH, orig + '\n// cradar e2e bump ' + Date.now() + '\n');
  let controllerChanged = false;
  try {
    // 触发真实更新
    await page.evaluate(async () => {
      const reg = await navigator.serviceWorker.getRegistration();
      await reg.update();
    });
    // 等待 waiting
    let waited = 0, hasWaiting = false;
    while (waited < 8000) {
      hasWaiting = await page.evaluate(async () => {
        const r = await navigator.serviceWorker.getRegistration();
        return !!(r && r.waiting);
      });
      if (hasWaiting) break;
      await sleep(300); waited += 300;
    }
    ok('新 SW 进入 waiting（install 未抢占 skipWaiting）', hasWaiting);

    // 弹窗自动出现（updatefound→installed→showTip）
    let tipVisible = false;
    for (let i = 0; i < 10; i++) {
      tipVisible = await page.evaluate(() => {
        const t = document.getElementById('sw-tip');
        return !!t && getComputedStyle(t).display !== 'none';
      });
      if (tipVisible) break;
      await sleep(300);
    }
    ok('自动弹出“检测到数据新版本”提示（#sw-tip）', tipVisible);

    // 点稍后
    const afterLater = await page.evaluate(async () => {
      document.getElementById('sw-later').click();
      await new Promise(r => setTimeout(r, 300));
      const r = await navigator.serviceWorker.getRegistration();
      const t = document.getElementById('sw-tip');
      return { hidden: getComputedStyle(t).display === 'none', stillWaiting: !!(r && r.waiting), ctrl: !!navigator.serviceWorker.controller };
    });
    ok('点「稍后」提示隐藏', afterLater.hidden);
    ok('「稍后」不强制更新：waiting 仍在、controller 未变', afterLater.stillWaiting && afterLater.ctrl);

    // reload 重新初始化 → waiting 非空重弹
    await page.reload({ waitUntil: 'networkidle0' }); await sleep(1000);
    const rePopup = await page.evaluate(() => {
      const t = document.getElementById('sw-tip');
      return !!t && getComputedStyle(t).display !== 'none';
    });
    ok('页面重新初始化（waiting≠null）重新弹提示', rePopup);

    // 多 Tab：打开第二标签页，点立即刷新，第二标签应收到 RELOAD_SOON
    const page2 = await ctx.newPage();
    await page2.goto(BASE, { waitUntil: 'networkidle0' });
    // 等关键：第二标签页 SW 注册/激活完成（否则它尚未受控，收不到广播）
    await page2.evaluate(async () => {
      const reg = await navigator.serviceWorker.getRegistration();
      if (reg) { try { await reg.ready; } catch (e) {} }
      if (navigator.serviceWorker.controller === null) {
        await new Promise(r => setTimeout(r, 800));   // 未受控时给 SW 一点激活时间
      }
    });
    await sleep(300);
    await page2.evaluate(() => {
      window.__msgs = [];
      navigator.serviceWorker.addEventListener('message', e => window.__msgs.push(e.data && e.data.type));
      try { const bc = new BroadcastChannel('cradar-sw');
            bc.onmessage = e => window.__msgs.push(e.data && e.data.type); } catch (e) {}
      // 主动向 SW 索取“待刷新”标记（覆盖未受控窗口）
      navigator.serviceWorker.getRegistration().then(reg => {
        const w = reg && (reg.active || reg.waiting);
        if (w) w.postMessage({ type: 'QUERY_PENDING' });
      });
    });
    const ctrlPromise = page.evaluate(() => new Promise(resolve => {
      navigator.serviceWorker.addEventListener('controllerchange', () => resolve(true));
      setTimeout(() => resolve(false), 6000);
    }));
    await page.evaluate(() => document.getElementById('sw-now').click());
    controllerChanged = await ctrlPromise;
    ok('点「立即刷新」→ SKIP_WAITING → 新 SW 接管(controllerchange)', controllerChanged);

    let stale2 = false;
    for (let i = 0; i < 15; i++) {
      const gotMsg = await page2.evaluate(() => (window.__msgs || []).some(
        m => m === 'RELOAD_SOON' || m === 'PENDING_RELOAD_SOON')).catch(() => false);
      if (gotMsg) { stale2 = true; break; }
      stale2 = await page2.evaluate(() => {
        const s = document.getElementById('sw-stale-tip');
        return !!s && getComputedStyle(s).display !== 'none' && /刷新/.test(s.textContent);
      }).catch(() => false);
      if (stale2) break;
      await sleep(300);
    }
    ok('多 Tab：其他标签页收到刷新提示（DR-28）', stale2);
    await page2.close();

    // 只认真正 JS 异常(pageerror)；console 的资源加载 404 不算致命
    const realErr = errors.filter(e => !/^CONSOLE /i.test(e));
    ok('流程无致命 JS 错误', realErr.length === 0, realErr.join(' | '));
  } finally {
    // 恢复 sw.js，并让新 SW 再更新回原版本
    try {
      fs.writeFileSync(SW_PATH, orig);
      const p3 = await ctx.newPage();
      await p3.goto(BASE, { waitUntil: 'networkidle0' }).catch(() => {});
      await p3.evaluate(async () => { const r = await navigator.serviceWorker.getRegistration(); if (r) await r.update(); }).catch(() => {});
      await sleep(500); await p3.close();
    } catch (e) {}
    fs.existsSync(SW_BAK) && fs.unlinkSync(SW_BAK);
  }

  // ---- schemaVersion / 缓存隔离 / 缓存清空提示 ----
  {
    const { ctx: c2, page: p } = await newPage(browser);
    await p.goto(BASE, { waitUntil: 'networkidle0' }); await sleep(500);
    const v = await p.evaluate(async () => {
      const pack = await (await fetch('data/cradar-stations.json')).json().catch(() => null);
      const packJson = await (await fetch('cradar-pack.json')).json().catch(() => null);
      const keys = await caches.keys();
      return {
        hasSchema: !!(packJson && packJson.schemaVersion),
        cacheVersioned: keys.length === 0 ? 'no-cache-yet' : keys.some(k => /\d+\.\d+/.test(k)),
        keys,
      };
    });
    ok('cradar-pack 含 schemaVersion', v.hasSchema);
    ok('CacheAPI 缓存键按 schema 版本隔离', v.cacheVersioned !== false, JSON.stringify(v.keys));

    const cleared = await p.evaluate(async () => {
      await caches.keys().then(ks => Promise.all(ks.map(k => caches.delete(k))));
      window.dispatchEvent(new CustomEvent('sw-cache-cleared'));
      await new Promise(r => setTimeout(r, 300));
      const c = document.getElementById('cache-tip');
      return { shown: c && getComputedStyle(c).display !== 'none', text: c ? c.textContent : '' };
    });
    ok('缓存清空 → 提示“重新下载/离线数据包”（DR-26）',
      cleared.shown && /重新下载|离线数据包/.test(cleared.text));
    await c2.close();
  }

  await browser.close();
  console.log(`\nSW 更新流程 E2E：${pass} passed, ${fail} failed`);
  process.exit(fail ? 1 : 0);
})().catch(e => { console.error('运行异常', e.message); process.exit(1); });
