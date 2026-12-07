const CACHE = 'gangertabell-v36';
const FILES = ['./', 'index.html', 'style.css', 'app.js', 'manifest.webmanifest',
  'icons/icon-192.png', 'icons/apple-touch-icon.png', 'icons/icon-512.png', 'icons/maskable-512.png'];

self.addEventListener('install', (e) => {
  // cache: 'reload' = hämta förbi webbläsarens HTTP-cache så vi aldrig sparar gamla filer
  e.waitUntil(caches.open(CACHE)
    .then((c) => c.addAll(FILES.map((f) => new Request(f, { cache: 'reload' }))))
    .then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
// Nätet först (alltid senaste versionen), cachen som reserv när man är offline
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET' || new URL(e.request.url).pathname.includes('/api/')) return; // familjens statistik: alltid från servern
  e.respondWith(
    fetch(e.request, { cache: 'no-cache' })
      .then((res) => {
        if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return res; }
        // Felsvar (t.ex. 404/502 när servern krånglar): visa den sparade versionen om den finns
        return caches.match(e.request, { ignoreSearch: true }).then((hit) => hit || res);
      })
      .catch(() => caches.match(e.request, { ignoreSearch: true }))
  );
});
