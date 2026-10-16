/* AquaLens service worker.
 *
 * 1. Watch alerts: shows push notifications and opens the assessment they point to.
 * 2. Offline: the last status this device saw stays readable without a connection.
 *    - Hashed build assets (/_next/static/) are cache-first: they never change.
 *    - Pages and AquaLens API reads (GET /api/v1/...) are network-first: online you always get
 *      fresh data; offline, on a server error, or when the server hangs, you get the last copy,
 *      and the page says so.
 *    - Anything else (writes, other sites, the MCP endpoint, PDFs) goes to the network untouched.
 *    When a saved copy is served because the network failed, open pages are told
 *    ({type: "aqualens-saved-copy"}), so they can say the data may be old even when the device
 *    itself is online and only AquaLens is unreachable; a fresh API answer clears it
 *    ({type: "aqualens-fresh"}).
 * The API origin comes from the registration URL (?api=...). Caches are versioned; old ones are
 * deleted on activation.
 */
const VERSION = "aqualens-v1";
const STATIC = `${VERSION}-static`;
const PAGES = `${VERSION}-pages`;
const DATA = `${VERSION}-data`;
const OFFLINE_URL = "/offline.html";
const MAX_ENTRIES = 80;
const SLOW_MS = 10_000; // a server that has not answered by then is treated as unreachable
const API_ORIGIN = (() => {
  try {
    return new URL(new URL(self.location.href).searchParams.get("api") || "").origin;
  } catch {
    return null;
  }
})();

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(PAGES)
      .then((cache) => cache.add(OFFLINE_URL))
      .catch(() => undefined)
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k))),
      )
      .then(() => self.clients.claim()),
  );
});

async function trim(cacheName) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  const excess = keys.slice(0, Math.max(0, keys.length - MAX_ENTRIES));
  await Promise.all(excess.map((k) => cache.delete(k)));
}

async function save(cacheName, request, response) {
  const cache = await caches.open(cacheName);
  await cache.put(request, response.clone());
  trim(cacheName);
  if (cacheName === DATA) tellPages("aqualens-fresh");
}

/**
 * Network first, with the saved copy when the network fails, the server answers 5xx, or nothing
 * arrives within SLOW_MS (a hung server). A slow request is never aborted: it keeps running and
 * refreshes the saved copy when it lands, so long reads (a cold 12-month view) still complete.
 */
async function networkFirst(event, cacheName, fallbackUrl) {
  const { request } = event;
  const network = fetch(request).then(async (response) => {
    if (response.ok) await save(cacheName, request, response);
    return response;
  });
  // Keep the worker alive until a slow request lands and refreshes the copy; never unhandled.
  event.waitUntil(network.catch(() => undefined));
  const savedCopy = () =>
    caches.match(request).then((cached) => {
      if (cached) tellPages("aqualens-saved-copy");
      return cached;
    });
  const slow = new Promise((resolve) => setTimeout(() => resolve("slow"), SLOW_MS));
  try {
    const first = await Promise.race([network, slow]);
    if (first === "slow") {
      const cached = await savedCopy();
      return cached || (await network);
    }
    if (first.status >= 500) return (await savedCopy()) || first;
    return first;
  } catch (error) {
    const cached = await savedCopy();
    if (cached) return cached;
    if (fallbackUrl) {
      const fallback = await caches.match(fallbackUrl);
      if (fallback) return fallback;
    }
    throw error;
  }
}

function tellPages(type) {
  self.clients
    .matchAll({ type: "window" })
    .then((pages) => pages.forEach((p) => p.postMessage({ type })));
}

async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) (await caches.open(STATIC)).put(request, response.clone());
  return response;
}

function isApiRead(url) {
  return (
    API_ORIGIN !== null &&
    url.origin === API_ORIGIN &&
    url.pathname.startsWith("/api/v1/") &&
    !url.pathname.startsWith("/api/v1/mcp") &&
    !url.pathname.endsWith("/report")
  );
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin === self.location.origin && url.pathname.startsWith("/_next/static/")) {
    event.respondWith(cacheFirst(request));
  } else if (request.mode === "navigate" && url.origin === self.location.origin) {
    event.respondWith(networkFirst(event, PAGES, OFFLINE_URL));
  } else if (isApiRead(url)) {
    event.respondWith(networkFirst(event, DATA));
  }
});

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { title: "AquaLens", body: event.data ? event.data.text() : "" };
  }
  event.waitUntil(
    self.registration.showNotification(data.title || "AquaLens", {
      body: data.body || "",
      tag: data.tag,
      icon: "/icons/icon-192.png",
      requireInteraction: Boolean(data.requireInteraction),
      data: { url: data.url || "/" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      const open = windows.find((w) => w.url === url);
      return open ? open.focus() : self.clients.openWindow(url);
    }),
  );
});
