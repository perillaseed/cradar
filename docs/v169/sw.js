"use strict";
(() => {
  // src/sw/cradarSw.ts
  var CACHE_VERSION = "1.6.9";
  var SHELL_CACHE = `cradar-shell::${CACHE_VERSION}`;
  var PACK_CACHE = `cradar-pack::${CACHE_VERSION}`;
  var KEEP = /* @__PURE__ */ new Set([SHELL_CACHE, PACK_CACHE]);
  var PACK_TTL_MS = 6 * 60 * 60 * 1e3;
  var SHELL_ASSETS = ["./", "./index.html", "./manifest.webmanifest", "./cradar_logo.png"];
  var sw = self;
  function stamp(res) {
    if (!res.body) return res;
    const headers = new Headers(res.headers);
    headers.set("x-cradar-saved-at", String(Date.now()));
    headers.delete("vary");
    return new Response(res.body, { status: res.status, statusText: res.statusText, headers });
  }
  async function cachePut(cacheName, req, res) {
    if (!res || !res.ok) return;
    const copy = res.clone();
    const cache = await caches.open(cacheName);
    await cache.put(req, stamp(copy));
  }
  async function swrPack(req) {
    const cache = await caches.open(PACK_CACHE);
    const cached = await cache.match(req, { ignoreVary: true });
    const revalidate = async () => {
      const res = await fetch(req);
      if (res.ok) await cachePut(PACK_CACHE, req, res);
      return res;
    };
    if (cached) {
      const savedAt = Number(cached.headers.get("x-cradar-saved-at") ?? "0");
      const stale = !savedAt || Date.now() - savedAt > PACK_TTL_MS;
      if (stale) {
        try {
          return await revalidate();
        } catch {
          return cached;
        }
      }
      void revalidate().catch(() => void 0);
      return cached;
    }
    return revalidate();
  }
  async function networkOnly(req) {
    try {
      return await fetch(req);
    } catch {
      return new Response(
        JSON.stringify({ code: 503, message: "\u79BB\u7EBF\u72B6\u6001\uFF0C\u63A5\u53E3\u4E0D\u53EF\u7528", retryAfter: 10 }),
        { status: 503, headers: { "content-type": "application/json; charset=utf-8" } }
      );
    }
  }
  async function cacheFirstShell(req) {
    const cache = await caches.open(SHELL_CACHE);
    const cached = await cache.match(req, { ignoreSearch: true, ignoreVary: true });
    if (cached) return cached;
    try {
      const res = await fetch(req);
      if (res.ok && new URL(req.url).origin === sw.location.origin) {
        await cachePut(SHELL_CACHE, req, res);
      }
      return res;
    } catch {
      const fallback = await cache.match("./index.html", { ignoreSearch: true });
      if (fallback) return fallback;
      throw new Error("offline");
    }
  }
  sw.addEventListener("install", (event) => {
    const e = event;
    e.waitUntil(
      (async () => {
        const cache = await caches.open(SHELL_CACHE);
        await Promise.all(
          SHELL_ASSETS.map(async (asset) => {
            try {
              const res = await fetch(new Request(asset, { cache: "reload" }));
              await cachePut(SHELL_CACHE, new Request(asset), res);
            } catch {
            }
          })
        );
        try {
          const res = await fetch("./index.html", { cache: "reload" });
          if (res.ok) {
            const html = await res.clone().text();
            await cache.put(new Request("./index.html"), stamp(res.clone()));
            const assets = [...html.matchAll(/(?:src|href)="([^"]+)"/g)].map((m) => m[1]).filter((u) => u.includes("/assets/"));
            await Promise.all(
              assets.map(async (u) => {
                try {
                  const r = await fetch(new Request(u, { cache: "reload" }));
                  await cachePut(SHELL_CACHE, new Request(u), r);
                } catch {
                }
              })
            );
          }
        } catch {
        }
      })()
    );
  });
  sw.addEventListener("activate", (event) => {
    const e = event;
    e.waitUntil(
      (async () => {
        const names = await caches.keys();
        await Promise.all(names.filter((n) => n.includes("cradar") && !KEEP.has(n)).map((n) => caches.delete(n)));
        await sw.clients.claim();
        const clients = await sw.clients.matchAll({ type: "window" });
        for (const client of clients) client.postMessage({ type: "CRADAR_SW_UPDATED", version: CACHE_VERSION });
      })()
    );
  });
  sw.addEventListener("message", (event) => {
    const e = event;
    if (e.data?.type === "SKIP_WAITING") {
      void sw.skipWaiting();
    }
  });
  sw.addEventListener("fetch", (event) => {
    const e = event;
    const req = e.request;
    if (req.method !== "GET") return;
    const url = new URL(req.url);
    if (url.origin !== sw.location.origin) return;
    if (url.pathname.includes("/pack/")) {
      e.respondWith(swrPack(req));
      return;
    }
    if (url.pathname.startsWith("/cradar/")) {
      e.respondWith(networkOnly(req));
      return;
    }
    if (req.mode === "navigate") {
      e.respondWith(
        (async () => {
          try {
            const res = await fetch(req);
            if (res.ok) await cachePut(SHELL_CACHE, req, res);
            return res;
          } catch {
            const cache = await caches.open(SHELL_CACHE);
            const fallback = await cache.match("./index.html", { ignoreSearch: true }) ?? await cache.match("./");
            if (fallback) return fallback;
            return new Response("<h1>\u79BB\u7EBF\u4E14\u65E0\u7F13\u5B58</h1>", { status: 503, headers: { "content-type": "text/html" } });
          }
        })()
      );
      return;
    }
    e.respondWith(cacheFirstShell(req));
  });
})();
