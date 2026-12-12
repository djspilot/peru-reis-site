/* Offline-First Service Worker for Peru Reisgids
 * Subpath-safe for GitHub Pages (/peru-reis-site/) and localhost (/).
 * Zero external dependencies.
 */

const CACHE_PREFIX = "peru-reis-";
const CORE_CACHE = "peru-reis-core-v1";
const RUNTIME_CACHE = "peru-reis-runtime-v1";
const TILE_CACHE = "peru-reis-tiles-v1";

const MAX_RUNTIME_ENTRIES = 80;
const MAX_TILE_ENTRIES = 260;
const NETWORK_TIMEOUT_MS = 3500;

const PRECACHE_PATHS = [
  "./",
  "./index.html",
  "./hotels/",
  "./hotels/index.html",
  "./voorbereiding/",
  "./voorbereiding/index.html",
  "./kaart/",
  "./kaart/index.html",
  "./data/trip.json",
  "./assets/readable.css",
  "./assets/offline-pwa.js",
  "./assets/icon.svg",
  "./assets/apple-touch-icon.png",
  "./assets/icon-192.png",
  "./assets/icon-512.png",
  "./manifest.webmanifest",
  "./hotels/img/casaandina.jpg",
  "./hotels/img/hosteria.jpg",
  "./hotels/img/katari.jpg",
  "./hotels/img/palla.jpg",
  "./hotels/img/tambos.jpg",
  "./hotels/img/tierraviva.jpg"
];

const DIRECTORY_ROUTES = new Set(["hotels", "voorbereiding", "kaart"]);

const OPTIONAL_CDN_ASSETS = [
  "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css",
  "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
];

const TILE_HOSTS = new Set([
  "tile.openstreetmap.org",
  "a.tile.openstreetmap.org",
  "b.tile.openstreetmap.org",
  "c.tile.openstreetmap.org",
  "server.arcgisonline.com"
]);

const RUNTIME_CDN_HOSTS = new Set([
  "unpkg.com",
  "fonts.googleapis.com",
  "fonts.gstatic.com"
]);

function scopeUrlObj() {
  return new URL(self.registration.scope);
}

async function precacheCoreAssets() {
  const cache = await caches.open(CORE_CACHE);
  const scope = self.registration.scope;
  await Promise.all(
    PRECACHE_PATHS.map(async (relPath) => {
      const fullUrl = new URL(relPath, scope).href;
      const res = await fetch(new Request(fullUrl, { cache: "reload" }));
      if (!res || !res.ok) {
        throw new Error(`Precache mislukt voor ${relPath} (HTTP ${res ? res.status : "netwerkfout"})`);
      }
      await cache.put(fullUrl, res);
    })
  );
}

async function warmOptionalCdnAssets() {
  try {
    const runtime = await caches.open(RUNTIME_CACHE);
    await Promise.all(
      OPTIONAL_CDN_ASSETS.map(async (url) => {
        const existing = await runtime.match(url);
        if (existing) return;
        const res = await fetch(url, { mode: "cors" });
        if (res && (res.ok || res.type === "opaque")) {
          await runtime.put(url, res);
        }
      })
    );
  } catch (_) {
    // Non-fatal: core local app still installs 100% offline-ready
  }
}

async function trimCache(cacheName, maxItems) {
  try {
    const cache = await caches.open(cacheName);
    const keys = await cache.keys();
    if (keys.length <= maxItems) return;
    const overflow = keys.length - maxItems;
    for (let i = 0; i < overflow; i++) {
      await cache.delete(keys[i]);
    }
  } catch (_) {}
}

async function notifyAllClients(payload) {
  try {
    const clients = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const client of clients) {
      client.postMessage(payload);
    }
  } catch (_) {}
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      await precacheCoreAssets();
      await warmOptionalCdnAssets();
      await self.skipWaiting();
    })()
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keep = new Set([CORE_CACHE, RUNTIME_CACHE, TILE_CACHE]);
      const names = await caches.keys();
      await Promise.all(
        names
          .filter((n) => n.startsWith(CACHE_PREFIX) && !keep.has(n))
          .map((n) => caches.delete(n))
      );
      await self.clients.claim();
      await notifyAllClients({ type: "PERU_SW_READY" });
    })()
  );
});

self.addEventListener("message", (event) => {
  const msg = event.data || {};
  if (msg.type === "SKIP_WAITING") {
    self.skipWaiting();
    return;
  }
  if (msg.type === "REFRESH_CORE_CACHE") {
    event.waitUntil(
      (async () => {
        try {
          await precacheCoreAssets();
          await warmOptionalCdnAssets();
          await notifyAllClients({ type: "PERU_CACHE_REFRESHED", ok: true });
        } catch (_) {
          await notifyAllClients({ type: "PERU_CACHE_REFRESHED", ok: false });
        }
      })()
    );
  }
});

function canonicalCoreKeys(reqUrl) {
  const scope = scopeUrlObj();
  const clean = new URL(reqUrl.href);
  clean.search = "";
  clean.hash = "";

  const rel = clean.pathname.slice(scope.pathname.length);
  if (rel === "" || rel === "index.html") {
    return [
      new URL("./", scope).href,
      new URL("./index.html", scope).href
    ];
  }

  const trimmed = rel.replace(/\/+$/, "");
  if (DIRECTORY_ROUTES.has(trimmed)) {
    return [
      new URL(`./${trimmed}/`, scope).href,
      new URL(`./${trimmed}/index.html`, scope).href
    ];
  }

  if (rel.endsWith("/index.html")) {
    const dir = rel.slice(0, -"/index.html".length);
    return [
      clean.href,
      new URL(dir ? `./${dir}/` : "./", scope).href
    ];
  }

  if (!rel.split("/").pop().includes(".")) {
    return [
      clean.href,
      new URL(`./${trimmed}/`, scope).href,
      new URL(`./${trimmed}/index.html`, scope).href
    ];
  }

  return [clean.href];
}

function isNetworkFirstCorePath(request, relPath) {
  if (request.mode === "navigate" || request.destination === "document") {
    return true;
  }
  const trimmed = relPath.replace(/\/+$/, "");
  if (relPath === "" || relPath.endsWith("/") || relPath.endsWith(".html") || DIRECTORY_ROUTES.has(trimmed)) {
    return true;
  }
  if (relPath === "data/trip.json") {
    return true;
  }
  return false;
}

async function matchFirstInCache(cache, keys) {
  for (const key of keys) {
    const hit = await cache.match(key);
    if (hit) return hit;
  }
  return null;
}

function fetchWithTimeout(request, timeoutMs) {
  return new Promise((resolve, reject) => {
    let settled = false;
    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        reject(new Error("Netwerk-timeout"));
      }
    }, timeoutMs);

    fetch(request)
      .then((res) => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          resolve(res);
        }
      })
      .catch((err) => {
        if (!settled) {
          settled = true;
          clearTimeout(timer);
          reject(err);
        }
      });
  });
}

async function handleNetworkFirstCore(event, reqUrl, keys) {
  const cache = await caches.open(CORE_CACHE);
  const cached = await matchFirstInCache(cache, keys);

  const cleanFetchUrl = new URL(keys[0]);
  cleanFetchUrl.search = reqUrl.search;

  try {
    const netReq = new Request(cleanFetchUrl.href, {
      cache: "no-cache",
      credentials: "same-origin"
    });
    const netRes = await fetchWithTimeout(netReq, cached ? NETWORK_TIMEOUT_MS : 10000);
    if (netRes && netRes.ok) {
      for (const key of keys) {
        await cache.put(key, netRes.clone());
      }
      return netRes;
    }
    if (cached) return cached;
    return netRes;
  } catch (_) {
    if (cached) return cached;
    if (event.request.mode === "navigate") {
      const homeFallback = await matchFirstInCache(cache, [
        new URL("./index.html", scopeUrlObj()).href,
        new URL("./", scopeUrlObj()).href
      ]);
      if (homeFallback) return homeFallback;
    }
    return new Response("Offline — pagina niet in cache gevonden.", {
      status: 503,
      headers: { "Content-Type": "text/plain; charset=utf-8" }
    });
  }
}

async function handleStaleWhileRevalidateCore(event, keys) {
  const cache = await caches.open(CORE_CACHE);
  const cached = await matchFirstInCache(cache, keys);

  const revalidate = fetch(event.request)
    .then(async (res) => {
      if (res && res.ok) {
        for (const key of keys) {
          await cache.put(key, res.clone());
        }
      }
      return res;
    })
    .catch(() => null);

  if (cached) {
    event.waitUntil(revalidate);
    return cached;
  }

  const fresh = await revalidate;
  if (fresh) return fresh;
  return new Response("", { status: 504, statusText: "Offline asset unavailable" });
}

async function handleBoundedExternal(event, cacheName, maxEntries, isFontCss) {
  const cache = await caches.open(cacheName);
  const cached =
    (await cache.match(event.request, { ignoreVary: true })) ||
    (await cache.match(event.request.url));

  const revalidate = fetch(event.request)
    .then(async (res) => {
      if (res && (res.ok || res.type === "opaque")) {
        await cache.put(event.request.url, res.clone());
        await trimCache(cacheName, maxEntries);
      }
      return res;
    })
    .catch(() => null);

  if (cached) {
    event.waitUntil(revalidate);
    return cached;
  }

  const fresh = await revalidate;
  if (fresh) return fresh;

  if (isFontCss) {
    return new Response("/* offline system font fallback */", {
      status: 200,
      headers: { "Content-Type": "text/css; charset=utf-8" }
    });
  }
  return new Response("", { status: 504, statusText: "Offline external resource unavailable" });
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  let reqUrl;
  try {
    reqUrl = new URL(req.url);
  } catch (_) {
    return;
  }
  if (reqUrl.protocol !== "http:" && reqUrl.protocol !== "https:") return;

  const scope = scopeUrlObj();

  // 1. Same-origin requests within our PWA scope (works under /peru-reis-site/ and /)
  if (reqUrl.origin === scope.origin && reqUrl.pathname.startsWith(scope.pathname)) {
    const relPath = reqUrl.pathname.slice(scope.pathname.length);

    // Ensure directory navigations without trailing slash redirect cleanly so ../ relative paths resolve
    if (req.mode === "navigate" && DIRECTORY_ROUTES.has(relPath)) {
      const target = new URL(`./${relPath}/` + reqUrl.search, scope);
      event.respondWith(Response.redirect(target.href, 302));
      return;
    }

    const keys = canonicalCoreKeys(reqUrl);
    if (isNetworkFirstCorePath(req, relPath)) {
      event.respondWith(handleNetworkFirstCore(event, reqUrl, keys));
      return;
    }

    event.respondWith(handleStaleWhileRevalidateCore(event, keys));
    return;
  }

  // 2. Viewed map tiles (OSM & Esri Topo/Sat) — bounded Stale-While-Revalidate + offline fallback
  if (TILE_HOSTS.has(reqUrl.hostname)) {
    event.respondWith(handleBoundedExternal(event, TILE_CACHE, MAX_TILE_ENTRIES, false));
    return;
  }

  // 3. External static libraries & fonts (Leaflet CDN, Google Fonts)
  if (RUNTIME_CDN_HOSTS.has(reqUrl.hostname)) {
    const isFontCss = reqUrl.hostname === "fonts.googleapis.com";
    event.respondWith(handleBoundedExternal(event, RUNTIME_CACHE, MAX_RUNTIME_ENTRIES, isFontCss));
  }
});
