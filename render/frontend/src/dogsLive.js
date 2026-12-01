// Live dogs fair prices (pages/DogsLivePage.jsx): what the page shows from Render's messages.
//
// Render relays the Hub's latest state (the race, each trap's back and lay, the four fair
// prices the Hub worked) over a Server-Sent Events stream, GET /api/dogs-live/stream, and the
// same message as JSON, GET /api/dogs-live/state, polled every 2 s when the stream fails. Each
// message carries Render's clock (`server_time`), so a price's age is measured on Render's
// clock, not the phone's. Prices are old (greyed and marked, never shown as live) once nothing
// has arrived for more than 5 s, the newest prices are more than 5 s old, or the connection is
// down.
export const STALE_AFTER_MS = 5000
export const POLL_MS = 2000
export const REOPEN_MS = 10_000
export const STREAM_URL = '/api/dogs-live/stream'

export const GROUPS = [
  ['inside', 'Inside'],
  ['outside', 'Outside'],
  ['odds', 'Odds'],
  ['evens', 'Evens'],
]

const ms = (iso) => {
  const t = iso ? new Date(iso).getTime() : NaN
  return Number.isNaN(t) ? null : t
}

// A message as the page keeps it, or null when it is not one (a failed fetch that the
// service worker answered with "[]", an older API).
export function receive(msg, clientNow = Date.now()) {
  if (!msg || typeof msg !== 'object' || Array.isArray(msg) || !('state' in msg)) return null
  const server = ms(msg.server_time)
  return {
    state: msg.state && typeof msg.state === 'object' ? msg.state : null,
    offsetMs: server === null ? 0 : server - clientNow,
    arrivedAt: clientNow,
  }
}

// What the page shows now: the state, whether it is dummy, the prices' age and whether they
// are old.
export function view(held, { connected, now = Date.now() } = {}) {
  const state = held?.state ?? null
  let ageMs = null
  if (state) {
    const serverNow = now + held.offsetMs
    const times = [ms(state.priced_at), ms(state.received_at)].filter(t => t !== null)
    if (times.length) ageMs = Math.max(0, ...times.map(t => serverNow - t))
  }
  const stale = !connected || !state || ageMs === null
    || now - held.arrivedAt > STALE_AFTER_MS || ageMs > STALE_AFTER_MS
  return { state, dummy: state?.source === 'dummy', ageMs, stale }
}

export function ageText(ageMs) {
  if (ageMs === null || ageMs === undefined) return '—'
  const s = Math.floor(ageMs / 1000)
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.floor(s / 60)}m`
  return `${Math.floor(s / 3600)}h`
}

// The off, London time (the race's own clock), "19:04".
export function offText(iso) {
  const t = ms(iso)
  if (t === null) return '—'
  return new Date(t).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'Europe/London' })
}

// A Betfair price as the exchange writes it: 8.2, 3.05, 21.
export const priceText = (p) => (typeof p === 'number' && Number.isFinite(p) ? String(p) : '—')

// Six rows, traps 1 to 6; a trap not in the market shows no prices.
export function trapRows(state) {
  const byTrap = new Map((state?.traps || []).map(t => [t.trap, t]))
  return [1, 2, 3, 4, 5, 6].map(trap => ({
    trap, back: byTrap.get(trap)?.back ?? null, lay: byTrap.get(trap)?.lay ?? null,
  }))
}

// Keep the page fed: the stream first; while it is failing, the JSON route every POLL_MS.
// A stream the browser has given up on (closed) is opened again every REOPEN_MS. `onMessage`
// gets each message Render sends; `onConnected` whether the last way of reading worked.
// Returns a function that stops it all.
export function connectLive({ EventSourceImpl = globalThis.EventSource, poll, onMessage, onConnected }) {
  let es = null
  let pollTimer = null
  let reopenTimer = null
  let stopped = false

  const stopPolling = () => { if (pollTimer) { clearInterval(pollTimer); pollTimer = null } }
  const pollOnce = async () => {
    try {
      const msg = await poll()
      if (stopped) return
      if (receive(msg) === null) { onConnected(false); return }
      onMessage(msg)
      onConnected(true)
    } catch {
      if (!stopped) onConnected(false)
    }
  }
  const startPolling = () => {
    if (pollTimer || stopped) return
    pollOnce()
    pollTimer = setInterval(pollOnce, POLL_MS)
  }

  const open = () => {
    if (stopped) return
    if (!EventSourceImpl) { startPolling(); return }
    try {
      es = new EventSourceImpl(STREAM_URL)
    } catch {
      startPolling()
      return
    }
    es.onopen = () => { if (!stopped) onConnected(true) }
    es.onmessage = (e) => {
      if (stopped) return
      let msg
      try { msg = JSON.parse(e.data) } catch { return }
      stopPolling()
      onMessage(msg)
      onConnected(true)
    }
    es.onerror = () => {
      if (stopped) return
      onConnected(false)
      startPolling()
      // 2 = CLOSED: the browser will not reconnect this one by itself.
      if (es && es.readyState === 2 && !reopenTimer) {
        reopenTimer = setTimeout(() => { reopenTimer = null; open() }, REOPEN_MS)
      }
    }
  }

  open()
  return () => {
    stopped = true
    stopPolling()
    if (reopenTimer) clearTimeout(reopenTimer)
    if (es) es.close()
  }
}
