// CRadar Service Worker (TASK-D01~D05, 绑定 DR-17 / DR-18 / DR-26 / DR-28)
// 关键约束：
//  * sw.js 自身禁止长缓存（部署侧 Cache-Control: no-cache），此处不劫持导航请求强缓存
//  * cradar-pack 按 schemaVersion 隔离缓存；版本不兼容直接丢弃旧缓存、全量重拉（DR-17）
//  * 禁止 install 阶段 skipWaiting；仅在收到页面 SKIP_WAITING 消息（用户点“立即刷新”）才执行（DR-28）
//  * 缓存被浏览器清空 -> 通知页面“正在重新下载”（DR-26）

var SCHEMA_VERSION = '1.6.9';
var CACHE_PREFIX = 'cradar-pack-';
var CACHE_NAME = CACHE_PREFIX + SCHEMA_VERSION;

self.addEventListener('install', function (event) {
  // 不调用 skipWaiting()，进入 waiting 等待用户确认（DR-28：禁止 install 阶段抢占）
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        // 丢弃非当前 schemaVersion 的旧 pack 缓存
        if (k.indexOf(CACHE_PREFIX) === 0 && k !== CACHE_NAME) return caches.delete(k);
      }));
    })
  );
  // 清掉上一轮的“待刷新”标记（本版本已激活）
  caches.open(CACHE_NAME).then(function (c) {
    return c.delete(new Request('__cradar__/' + PENDING_KEY));
  }).catch(function () {});
  // 不 self.clients.claim()，避免多 Tab 版本撕裂
  // 新版本激活且存在旧版本 pack 缓存 → 通知所有标签页刷新，避免多 Tab 版本撕裂（DR-28）
  self.caches.keys().then(function (ks) {
    if (ks.some(function (k) { return k.indexOf(CACHE_PREFIX) === 0 && k !== CACHE_NAME; })) broadcastReloadSoon();
  });
});

// 多 Tab 防撕裂 (DR-28)：
//  1) 广播给当前受控的所有窗口；
//  2) 同时把“待提示”写入缓存 + BroadcastChannel，
//     供【新打开/尚未受控】的标签页在注册完成后自行读取（matchAll 拿不到它们）。
var BC_NAME = 'cradar-sw';
var PENDING_KEY = 'reload-soon-pending';
var _bc = null;
try { if ('BroadcastChannel' in self) { _bc = new BroadcastChannel(BC_NAME); } } catch (e) { _bc = null; }

function markPending() {
  try {
    caches.open(CACHE_NAME).then(function (c) {
      return c.put(new Request('__cradar__/' + PENDING_KEY),
                   new Response(JSON.stringify({ type: 'RELOAD_SOON', at: Date.now() })));
    }).catch(function () {});
  } catch (e) {}
}

function broadcastReloadSoon() {
  markPending();
  if (_bc) { try { _bc.postMessage({ type: 'RELOAD_SOON' }); } catch (e) {} }
  self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (clients) {
    clients.forEach(function (c) { try { c.postMessage({ type: 'RELOAD_SOON' }); } catch (e) {} });
  });
}

self.addEventListener('message', function (event) {
  if (event.data && event.data.type === 'QUERY_PENDING') {
    // 未受控/新开的标签页来问：有待提示标记就回给它
    try {
      caches.open(CACHE_NAME).then(function (c) {
        return c.match(new Request('__cradar__/' + PENDING_KEY));
      }).then(function (r) {
        if (r && event.source) { event.source.postMessage({ type: 'PENDING_RELOAD_SOON' }); }
      }).catch(function () {});
    } catch (e) {}
    return;
  }
  if (event.data && event.data.type === 'SKIP_WAITING') {
    // 用户确认后：遍历所有 tabs 提示刷新，再 skipWaiting
    broadcastReloadSoon();
    self.skipWaiting();
  }
});

// SWR：先返回缓存，后台更新；schema 不兼容则放弃增量、全量重拉
self.addEventListener('fetch', function (event) {
  var url = new URL(event.request.url);
  if (url.pathname.indexOf('/cradar-pack') === -1) return; // 只接管 pack
  event.respondWith(
    caches.open(CACHE_NAME).then(function (cache) {
      return cache.match(event.request).then(function (cached) {
        var network = fetch(event.request).then(function (resp) {
          var clone = resp.clone();
          // 校验 schemaVersion 头，不兼容则不写缓存（放弃合并）
          var sv = resp.headers.get('X-CRadar-Schema');
          if (sv && sv !== SCHEMA_VERSION) return resp; // 全量新版本，交给页面处理
          cache.put(event.request, clone);
          return resp;
        }).catch(function () {
          if (!cached) notifyCacheCleared();
          return cached || Response.error();
        });
        return cached || network;
      });
    })
  );
});

function notifyCacheCleared() {
  self.clients.matchAll({ type: 'window' }).then(function (clients) {
    clients.forEach(function (c) { c.postMessage({ type: 'CACHE_CLEARED' }); });
  });
}
