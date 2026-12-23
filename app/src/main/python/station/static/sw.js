/* Keeps the app fast and shows a friendly page when the phone has no signal. Tickets and sales always use the live system. */
var V = "station-v1";
var SHELL = ["/offline", "/static/style.css", "/static/app.js", "/static/icons/icon-192.png"];
self.addEventListener("install", function (e) { e.waitUntil(caches.open(V).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); })); });
self.addEventListener("activate", function (e) { e.waitUntil(caches.keys().then(function (ks) { return Promise.all(ks.filter(function (k) { return k !== V; }).map(function (k) { return caches.delete(k); })); }).then(function () { return self.clients.claim(); })); });
self.addEventListener("fetch", function (e) {
  var r = e.request; if (r.method !== "GET") return;
  var u = new URL(r.url); if (u.origin !== location.origin) return;
  if (u.pathname.indexOf("/static/") === 0) { e.respondWith(caches.match(r).then(function (m) { return m || fetch(r).then(function (x) { var cp = x.clone(); caches.open(V).then(function (c) { c.put(r, cp); }); return x; }); })); return; }
  if (r.mode === "navigate") e.respondWith(fetch(r).catch(function () { return caches.match("/offline"); }));
});
