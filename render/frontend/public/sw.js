// Bump this on any caching-strategy change — activate() purges older caches.
// v3: v2 could pin a device to a dead shell. A deploy swaps containers for
// ~40s, during which every request 502s, and content-hashed assets from the
// outgoing build are deleted. A shell cached before the deploy points at those
// deleted hashes, so it renders a blank page forever. The bump is load-bearing:
// it evicts any already-poisoned v2 cache on the next visit.
// v4: forced eviction so the P&L four-figure guard lands on every device on the
// next visit rather than whenever the old shell happened to be replaced.
// v5: the worker no longer touches non-GET /api/ requests — it was silently
// stripping the body off coupon uploads on iOS (see the fetch handler). Bumped
// so any device still running v4 replaces it on the next visit.
const SHELL_CACHE = 'puntmore-shell-v5'

self.addEventListener('install', e => {
  e.waitUntil(
    caches.open(SHELL_CACHE)
      .then(c => c.addAll(['/']))
      .then(() => self.skipWaiting())
  )
})

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== SHELL_CACHE).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  )
})

self.addEventListener('fetch', e => {
  const req = e.request
  const { pathname } = new URL(req.url)

  // API. Only GETs are handled here, and that exemption is load-bearing.
  //
  // Re-issuing an intercepted request with `fetch(req)` DROPS THE BODY on
  // WebKit/iOS for methods that carry one. A coupon upload then reached the
  // server as a POST with no multipart body at all, and FastAPI answered 422
  // "field required" for type_code, period and file — the three errors that
  // showed on the phone as "[object Object],[object Object],[object Object]".
  // Uploads worked on desktop and in every test, because neither runs this
  // worker. Returning early leaves the browser to make the request itself,
  // body intact.
  //
  // The empty-array fallback is likewise GET-only: answering a FAILED upload
  // or delete with "[]" and a 200 reports success for something that never
  // happened.
  if (pathname.startsWith('/api/')) {
    if (req.method !== 'GET') return
    // A Server-Sent Events stream (live dogs prices, /api/dogs-live/stream) is left to the
    // browser: it never ends, and the "[]" fallback below would read to EventSource as a
    // broken stream rather than a lost one.
    if (pathname === '/api/dogs-live/stream') return
    e.respondWith(
      fetch(req).catch(() =>
        new Response('[]', { headers: { 'Content-Type': 'application/json' } })
      )
    )
    return
  }

  // Content-hashed build assets are immutable — cache-first is safe and fast.
  // Only cache a genuine hit: a 404 (the hash was deleted by a later deploy) or
  // a 502 (mid-deploy) must never be stored, or the miss becomes permanent.
  if (pathname.startsWith('/assets/')) {
    e.respondWith(
      caches.match(req).then(cached =>
        cached || fetch(req).then(resp => {
          if (resp.ok) {
            const copy = resp.clone()
            caches.open(SHELL_CACHE).then(c => c.put(req, copy))
          }
          return resp
        })
      )
    )
    return
  }

  // App shell / navigations: NETWORK-FIRST so a new deploy (and its new nav) is
  // picked up on the very next load; fall back to the cached shell offline.
  // Cache-first here was why new tabs never appeared until the cache expired.
  //
  // A failed response is NOT the same as a failed fetch. Render returns a real
  // 502 while it swaps containers, which resolves the promise — passing that
  // straight through is what put a raw error page (and a blank PWA) on screen
  // during every deploy. Treat a non-ok navigation like an offline one: serve
  // the cached shell if there is one, and only surface the error if there
  // isn't. The shell is still never overwritten with a failure response.
  //
  // A redirect is NOT a failure either. A navigation is fetched with redirect
  // mode "manual", so a 301 (the retired shalgo host sends every path to the
  // main domain) comes back as an `opaqueredirect`: status 0, not ok. Treated
  // as a failure it served the cached shalgo shell and the redirect never
  // reached the browser. It is handed back as it is, and the browser follows it.
  e.respondWith(
    fetch(req).then(resp => {
      if (resp.type === 'opaqueredirect') return resp
      if (resp.ok && req.method === 'GET') {
        const copy = resp.clone()
        caches.open(SHELL_CACHE).then(c => c.put(req, copy))
        return resp
      }
      if (!resp.ok) {
        return caches.match(req).then(c => c || caches.match('/')).then(c => c || resp)
      }
      return resp
    }).catch(() => caches.match(req).then(c => c || caches.match('/')))
  )
})
