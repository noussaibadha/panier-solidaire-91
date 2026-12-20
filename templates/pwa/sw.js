// Service worker du Panier Solidaire 91.
// Règle de confidentialité : aucune page connectée n'est mise en cache, seulement
// les fichiers statiques et la page hors ligne. Les données restent sur le serveur.
const CACHE = "panier-v1";
const OFFLINE_URL = "{% url 'offline' %}";
const ASSETS = [OFFLINE_URL, "{{ css }}", "{{ icon }}"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(ASSETS)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
    return;
  }
  if (ASSETS.includes(new URL(request.url).pathname)) {
    event.respondWith(caches.match(request).then((hit) => hit || fetch(request)));
  }
});
