// Live dogs fair prices (pages/DogsLivePage.jsx): what the page shows from Render's messages.
//
// Render relays the Hub's latest state (the race, each trap's back and lay, the four fair
// prices the Hub worked) over a Server-Sent Events stream, GET /api/dogs-live/stream, and the
// same message as JSON, GET /api/dogs-live/state, polled every 2 s when the stream fails. Each
// message carries Render's clock (`server_time`), so a price's age is measured on Render's
// clock, not the phone's. Prices are old (greyed and marked, never shown as live) once nothing
// has arrived for more than 5 s, the newest prices are more than 5 s old, the connection is
// down, or the app has just come back to the screen and nothing new has arrived since. The fair
// prices are decimal only (Callum, 1 Dec 2026: "give numbers in decimel on the dog tool").
//
// The state carries the upcoming races (`races`) and the race in focus (`race`), always the next
// to go off; the phone chooses nothing (the register, 1 Dec 2026). The page works the focus out
// by Render's clock too: the moment the race's off passes, the next race is in focus and its
// prices show as waiting until a state for it arrives, never the last race's prices under its
// name. A race has gone off at its off time to the second, as on the Hub.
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
//
// `offsetMs` is Render's clock less the phone's. Each message measures it as `server_time` less
// the moment it was handled, which is short by however long the message took to arrive; so it
// is never re-estimated from one message alone. The largest seen since the connection opened
// (`bestOffsetMs`; a delay can only lower a measurement) is kept, and the page drops it when a
// connection opens. Otherwise a message handled ten minutes after Render sent it would carry
// those ten minutes in its offset and read as fresh.
export function receive(msg, clientNow = Date.now(), bestOffsetMs = null) {
  if (!msg || typeof msg !== 'object' || Array.isArray(msg) || !('state' in msg)) return null
  const server = ms(msg.server_time)
  const measured = server === null ? null : server - clientNow
  const known = [bestOffsetMs, measured].filter(v => typeof v === 'number' && Number.isFinite(v))
  return {
    state: msg.state && typeof msg.state === 'object' ? msg.state : null,
    offsetMs: known.length ? Math.max(...known) : 0,
    arrivedAt: clientNow,
  }
}

// The held message after the app comes back to the screen: old until a new one arrives, since
// whatever it shows was true when the phone put the page away.
export const markResumed = (held) => (held ? { ...held, resumed: true } : held)

// Call `onResume` when the page comes back on screen (visibilitychange to visible, or pageshow,
// iOS's return from its page cache). Returns a function that stops listening.
export function watchResume(onResume, doc = globalThis.document, win = globalThis.window) {
  const onVisible = () => { if (doc.visibilityState === 'visible') onResume() }
  doc.addEventListener('visibilitychange', onVisible)
  win.addEventListener('pageshow', onResume)
  return () => {
    doc.removeEventListener('visibilitychange', onVisible)
    win.removeEventListener('pageshow', onResume)
  }
}

// A race's identity: the Hub's id, or (from a Hub before the race list) its track and off.
export const raceKey = (r) => (r ? (r.id ?? `${r.track}|${r.off}`) : null)

// What the page shows now: the state, whether it is dummy, the prices' age and whether they are
// old; the race in focus (`focus`), whether its prices are still awaited (`waiting`, and then
// `prices` is null) and the upcoming races in off-time order, gone-off ones dropped, the one in
// focus flagged (`races`).
export function view(held, { connected, now = Date.now() } = {}) {
  const state = held?.state ?? null
  const serverNow = now + (held?.offsetMs ?? 0)
  let ageMs = null
  if (state) {
    const times = [ms(state.priced_at), ms(state.received_at)].filter(t => t !== null)
    if (times.length) ageMs = Math.max(0, ...times.map(t => serverNow - t))
  }
  const stale = !connected || !state || ageMs === null || Boolean(held.resumed)
    || now - held.arrivedAt > STALE_AFTER_MS || ageMs > STALE_AFTER_MS

  const card = Array.isArray(state?.races) ? state.races : []
  const ahead = card
    .filter(r => { const t = ms(r?.off); return t !== null && t > serverNow })
    .sort((a, b) => ms(a.off) - ms(b.off) || String(a.track).localeCompare(String(b.track)))
  let focus, waiting
  if (card.length) {
    focus = ahead[0] ?? null
    waiting = !focus || raceKey(focus) !== raceKey(state.race)
  } else {
    focus = state?.race ?? null          // a Hub before the race list: no card, its race as sent
    waiting = false
  }
  const focusKey = raceKey(focus)
  return {
    state,
    dummy: state?.source === 'dummy',
    ageMs,
    stale,
    focus,
    waiting,
    prices: waiting ? null : state,
    races: ahead.map(r => ({ ...r, inFocus: raceKey(r) === focusKey })),
  }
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

// A fair price, decimal to two places: 2.52.
export const fairText = (v) => (typeof v === 'number' && Number.isFinite(v) ? v.toFixed(2) : '—')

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
// gets each message Render sends; `onConnected` whether the last way of reading worked;
// `onReset` that a new connection opened (a stream opened, or polling began), so the clock
// offset is measured afresh. Returns a function that stops it all.
export function connectLive({
  EventSourceImpl = globalThis.EventSource, poll, onMessage, onConnected, onReset = () => {},
}) {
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
    onReset()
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
    es.onopen = () => { if (!stopped) { onReset(); onConnected(true) } }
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
