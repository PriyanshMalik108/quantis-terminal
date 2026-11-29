// Quantis moved to the repository root. This retires the old service worker at this address and clears its cache,
// so returning visitors are sent to the new address instead of an old cached copy.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil((async () => {
  for(const k of await caches.keys()) await caches.delete(k);
  await self.registration.unregister();
  for(const c of await self.clients.matchAll({type:'window'})) c.navigate('../');
})()));
