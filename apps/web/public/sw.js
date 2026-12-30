/* Colonizers service worker: keeps the app working offline and shows "your turn" pushes. */
// Bump this to throw away every saved file on every device. v5 clears copies
// that v4 could have saved wrong (see goodCopy below).
const CACHE = 'colonizers-v5';
const SHELL = [
  '/',
  '/manifest.webmanifest',
  '/icon.svg',
  '/icon-192.png',
  '/favicon.svg',
  '/favicon-48.png',
  '/logo.svg',
];

/**
 * Every built file, from the manifest the build writes. The app is split into
 * chunks that are fetched when a screen is opened, so saving only the page
 * left the app working offline on the second visit at best, and unable to
 * open a game at worst.
 */
async function builtFiles() {
  const res = await fetch('/asset-manifest.json', { cache: 'reload' });
  if (!res.ok) throw new Error('no manifest');
  const manifest = await res.json();
  const files = new Set();
  for (const entry of Object.values(manifest)) {
    if (entry.file) files.add(`/${entry.file}`);
    for (const css of entry.css || []) files.add(`/${css}`);
    for (const asset of entry.assets || []) files.add(`/${asset}`);
  }
  return [...files];
}

/**
 * Whether a response is the real file and safe to keep. A missing file under
 * /assets/ does not 404: the host answers with the app's page (200, text/html)
 * so links like /r/CODE work. Saving that page under an image's name left a
 * broken picture for good, so only a page may be saved as a page.
 */
function goodCopy(path, res) {
  if (!res || !res.ok) return false;
  const html = (res.headers.get('content-type') || '').includes('text/html');
  return html === (path === '/');
}

/** Saves the files one by one, skipping any the host did not really send. */
async function saveAll(cache, paths) {
  await Promise.all(
    paths.map(async (path) => {
      try {
        const res = await fetch(path, { cache: 'reload' });
        if (goodCopy(path, res)) await cache.put(path, res);
      } catch {
        // Offline: the fetch handler saves it when it is next used.
      }
    }),
  );
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      await saveAll(cache, SHELL);
      try {
        await saveAll(cache, await builtFiles());
      } catch {
        // Offline while installing, or an older build: the fetch handler
        // saves each file as it is used instead.
      }
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  const url = new URL(req.url);
  // Only our own GETs; the API and rooms always go to the network.
  if (
    req.method !== 'GET' ||
    url.origin !== self.location.origin ||
    url.pathname.startsWith('/api/')
  )
    return;
  if (req.mode === 'navigate') {
    // Pages: fresh when online, the saved app when not.
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (goodCopy('/', res)) {
            const copy = res.clone();
            caches.open(CACHE).then((c) => c.put('/', copy));
          }
          return res;
        })
        .catch(() => caches.match('/').then((r) => r || Response.error())),
    );
    return;
  }
  // Built files have a hash in their name, so a good saved copy is always right.
  event.respondWith(
    caches.match(req).then(
      (hit) =>
        (goodCopy(url.pathname, hit) && hit) ||
        fetch(req).then((res) => {
          if (
            goodCopy(url.pathname, res) &&
            (url.pathname.startsWith('/assets/') || SHELL.includes(url.pathname))
          ) {
            const copy = res.clone();
            caches.open(CACHE).then((c) => c.put(req, copy));
          }
          return res;
        }),
    ),
  );
});

self.addEventListener('push', (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { body: event.data ? event.data.text() : '' };
  }
  event.waitUntil(
    self.registration.showNotification(data.title || 'Colonizers', {
      body: data.body || 'Your turn',
      icon: '/icon-192.png',
      badge: '/icon-192.png',
      tag: data.tag || 'turn',
      renotify: true,
      data: { url: data.url || '/' },
    }),
  );
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || '/';
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
      for (const c of list) {
        if (new URL(c.url).pathname === url && 'focus' in c) return c.focus();
      }
      return self.clients.openWindow(url);
    }),
  );
});
