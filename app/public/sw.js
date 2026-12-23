// Eterland service worker. Pages: network first, last copy offline. API: never cached.
const CACHE = 'eterland-v3';

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(['/'])).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

// Files whose name changes with their content (/assets/) are read from the cache: the app opens at once, even on a
// weak network. Pictures of the QG and of the body are shown from the cache and refreshed behind.
const KEEP = 400;       // files kept at most: the oldest ones (former versions) leave first
async function store(request, response) {
  const cache = await caches.open(CACHE);
  await cache.put(request, response);
  const keys = await cache.keys();
  if (keys.length > KEEP) await Promise.all(keys.filter((k) => new URL(k.url).pathname !== '/').slice(0, keys.length - KEEP).map((k) => cache.delete(k)));
}
function fromNetwork(event) {
  return fetch(event.request).then((response) => {
    if (response.status === 200) event.waitUntil(store(event.request, response.clone()));
    return response;
  });
}

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return;
  if (event.request.headers.has('range')) return;
  if (url.pathname.startsWith('/assets/')) {
    event.respondWith(caches.match(event.request).then((hit) => hit || fromNetwork(event)));
  } else if (/^\/(qg|health|icons)\//.test(url.pathname)) {
    event.respondWith(caches.match(event.request).then((hit) => {
      const fresh = fromNetwork(event);
      if (hit) { event.waitUntil(fresh.catch(() => {})); return hit; }
      return fresh;
    }));
  } else {
    event.respondWith(fromNetwork(event).catch(() => caches.match(event.request).then((hit) => hit || caches.match('/'))));
  }
});

// Web Push: { title, body, url, tag, urgent } sent by server/push.py.
self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : '' };
  }
  event.waitUntil(
    Promise.all([
      self.registration.showNotification(data.title || 'Eterland', {
        body: data.body || '',
        tag: data.tag || 'eterland',
        icon: '/icons/icon-192.png',
        data: { url: data.url || '/' },
        // urgent: rings again even if it replaces an earlier one, and stays until touched (where supported)
        ...(data.urgent ? { requireInteraction: true, renotify: true, vibrate: [200, 80, 200, 80, 400] } : {}),
      }),
      // An open app reloads its chat right away.
      self.clients.matchAll({ type: 'window' }).then((clients) => clients.forEach((c) => c.postMessage({ type: 'push' }))),
    ]),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = new URL(event.notification.data?.url || '/', self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ('focus' in client) {
          client.navigate(url).catch(() => {});
          return client.focus();
        }
      }
      return self.clients.openWindow(url);
    }),
  );
});
