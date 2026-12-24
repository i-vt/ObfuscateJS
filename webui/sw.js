/* Service worker: runtime cache-first for static assets so the installed app
 * keeps working offline. Navigations and /api/* always go to the network.
 * New versions activate immediately (skipWaiting + clientsClaim). */
const CACHE = "obfuscatejs-v2";
const SHELL = ["./", "index.html", "manifest.webmanifest", "icon-192.png", "icon-512.png", "favicon-32.png", "pipeline.js"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET") return;
  if (url.pathname.startsWith("/api/")) return; // always network
  if (event.request.mode === "navigate") {
    // network-first for pages; fall back to cache when offline
    event.respondWith(
      fetch(event.request).catch(() => caches.match("./index.html"))
    );
    return;
  }
  // hashed build assets: cache-first, populate on miss
  event.respondWith(
    caches.match(event.request).then(
      (hit) => hit || fetch(event.request).then((resp) => {
        if (resp.ok && url.origin === location.origin) {
          const clone = resp.clone();
          caches.open(CACHE).then((cache) => cache.put(event.request, clone));
        }
        return resp;
      })
    )
  );
});
