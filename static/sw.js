// Minimal service worker: makes the app installable, caches the static shell, shows an offline page when a page can't load.
const V = "sixty-v1";
const SHELL = ["/offline", "/static/style.css", "/static/app.js", "/static/favicon.svg"];
self.addEventListener("install", e => { e.waitUntil(caches.open(V).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== "GET" || u.origin !== location.origin || u.pathname.startsWith("/api/")) return;
  if (u.pathname.startsWith("/static/")) {   // static files: serve from cache, refresh in the background
    e.respondWith(caches.open(V).then(c => c.match(r).then(hit => {
      const net = fetch(r).then(res => { if (res.ok) c.put(r, res.clone()); return res; }).catch(() => hit);
      return hit || net;
    })));
  } else if (r.mode === "navigate") {   // pages always come from the network (scores must be live)
    e.respondWith(fetch(r).catch(() => caches.match("/offline")));
  }
});
