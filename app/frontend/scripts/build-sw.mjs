#!/usr/bin/env node
// Erzeugt sw.js mit versionierter Precache-Liste aller Build-Dateien.
import { readdirSync, statSync, writeFileSync, existsSync } from "node:fs";
import path from "node:path";

const dist = path.resolve("dist");
if (!existsSync(dist)) {
  console.error("dist/ fehlt – zuerst vite build ausführen.");
  process.exit(1);
}

function walk(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = path.join(dir, name);
    if (statSync(p).isDirectory()) out.push(...walk(p));
    else out.push(p);
  }
  return out;
}

const files = walk(dist)
  .map((f) => "/" + path.relative(dist, f).split(path.sep).join("/"))
  .filter((f) => f !== "/sw.js")
  .sort();

const version = "pw-" + Date.now();
const sw = `/* PreisWacht Service Worker – automatisch erzeugt */
const VERSION = ${JSON.stringify(version)};
const PRECACHE = ${JSON.stringify(files)};
const API_CACHE = "pw-api-v1";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(VERSION)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
      .catch(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => k !== VERSION && k !== API_CACHE).map((k) => caches.delete(k))
      ))
      .then(() => self.clients.claim())
  );
});

async function networkFirstApi(request) {
  try {
    const response = await fetch(request);
    if (response && response.ok) {
      const cache = await caches.open(API_CACHE);
      await cache.put(request, response.clone());
    }
    return response;
  } catch (err) {
    const cache = await caches.open(API_CACHE);
    let cached = await cache.match(request);
    if (!cached) {
      const url = new URL(request.url);
      const noQueryFallback = ["/api/overview", "/api/meta", "/api/products", "/api/forecasts", "/api/outlook", "/api/sources"];
      if (noQueryFallback.includes(url.pathname)) cached = await cache.match(request, { ignoreSearch: true });
    }
    if (cached) return cached;
    return new Response(JSON.stringify({ detail: "Offline – keine zwischengespeicherten Daten" }), {
      status: 503,
      headers: { "Content-Type": "application/json" },
    });
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === "/api/export.csv") {
    // CSV-Export nie im Cache halten (groß, immer aktuell gewünscht)
    event.respondWith(fetch(request).catch(() => new Response(
      "Offline – CSV-Export ist ohne Netzwerk nicht verfügbar.",
      { status: 503, headers: { "Content-Type": "text/plain; charset=utf-8" } }
    )));
    return;
  }
  if (url.pathname.startsWith("/api/") || url.pathname === "/health") {
    event.respondWith(networkFirstApi(request));
    return;
  }
  if (request.mode === "navigate") {
    event.respondWith((async () => {
      try {
        const response = await fetch(request);
        if (response && response.ok) {
          const cache = await caches.open(VERSION);
          await cache.put("/index.html", response.clone());
        }
        return response;
      } catch (err) {
        const cache = await caches.open(VERSION);
        const cached = (await cache.match("/index.html")) || (await cache.match("/"));
        return cached || new Response("Offline", { status: 503, headers: { "Content-Type": "text/plain" } });
      }
    })());
    return;
  }
  event.respondWith((async () => {
    const cache = await caches.open(VERSION);
    const cached = await cache.match(request, { ignoreSearch: true });
    if (cached) return cached;
    try {
      const response = await fetch(request);
      if (response && response.ok) await cache.put(request, response.clone());
      return response;
    } catch (err) {
      return new Response("", { status: 503 });
    }
  })());
});
`;

writeFileSync(path.join(dist, "sw.js"), sw, "utf8");
console.log(`sw.js geschrieben (${files.length} Dateien, Version ${version})`);
