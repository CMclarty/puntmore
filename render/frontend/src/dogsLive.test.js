import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  POLL_MS, REOPEN_MS, STALE_AFTER_MS, STREAM_URL, ageText, connectLive, fairText, markResumed,
  offText, priceText, raceKey, receive, trapRows, view, watchResume,
} from './dogsLive'

const NOW = Date.UTC(2026, 11, 1, 19, 0, 0)
const iso = (msAgo, from = NOW) => new Date(from - msAgo).toISOString()

const state = (over = {}) => ({
  source: 'dummy',
  race: { track: 'Dummy Park', off: '2026-12-01T19:04:00+00:00' },
  traps: [{ trap: 1, back: 8.2, lay: 8.8 }, { trap: 2, back: 5.6, lay: 5.8 },
    { trap: 3, back: 9.6, lay: 11 }, { trap: 5, back: 17.5, lay: null }, { trap: 6, back: 3.05, lay: 3.15 }],
  fair: { inside: 2.52, outside: 1.66, odds: 3.67, evens: 1.37 },
  priced_at: iso(800),
  received_at: iso(600),
  ...over,
})

const msg = (s = state(), serverNow = NOW) => ({ state: s, server_time: new Date(serverNow).toISOString() })

describe('the fresh state', () => {
  it('is live while prices arrived within 5 s and are under 5 s old', () => {
    const v = view(receive(msg(), NOW), { connected: true, now: NOW + 1000 })
    expect(v.stale).toBe(false)
    expect(v.ageMs).toBe(1800)               // priced 0.8 s before Render's now, plus 1 s since
    expect(ageText(v.ageMs)).toBe('1s')
    expect(v.state.race.track).toBe('Dummy Park')
  })

  it("measures age on Render's clock, not the phone's", () => {
    // The phone is 90 s fast: its clock says NOW + 90 s when Render's says NOW.
    const held = receive(msg(), NOW + 90_000)
    const v = view(held, { connected: true, now: NOW + 90_000 + 500 })
    expect(v.ageMs).toBe(1300)
    expect(v.stale).toBe(false)
  })
})

describe('the stale state', () => {
  it('is old once nothing has arrived for more than 5 s', () => {
    const held = receive(msg(), NOW)
    expect(view(held, { connected: true, now: NOW + STALE_AFTER_MS - 1000 }).stale).toBe(false)
    expect(view(held, { connected: true, now: NOW + STALE_AFTER_MS + 1 }).stale).toBe(true)
  })

  it('is old when the connection is down, however new the prices', () => {
    expect(view(receive(msg(), NOW), { connected: false, now: NOW }).stale).toBe(true)
  })

  it('is old when the prices just arrived but were priced long ago (the Hub stopped)', () => {
    const v = view(receive(msg(state({ priced_at: iso(600_000), received_at: iso(600_000) })), NOW),
      { connected: true, now: NOW })
    expect(v.stale).toBe(true)
    expect(ageText(v.ageMs)).toBe('10m')
  })

  it('is old with no state at all', () => {
    expect(view(receive({ state: null, server_time: iso(0) }, NOW), { connected: true, now: NOW }).stale).toBe(true)
    expect(view(null, { connected: true, now: NOW })).toEqual({
      state: null, dummy: false, ageMs: null, stale: true, focus: null, waiting: false, prices: null, races: [],
    })
  })

  it('takes nothing from a response that is not a message', () => {
    expect(receive([])).toBeNull()                 // the service worker's answer to a failed fetch
    expect(receive(null)).toBeNull()
    expect(receive({ detail: 'x' })).toBeNull()
  })
})

describe('the race list and the race in focus', () => {
  // NOW is 19:00:00. Three races ahead, sent out of order; one already gone off.
  const R1 = { id: 'r1', track: 'Dummy Park', off: '2026-12-01T19:04:00Z' }
  const R2 = { id: 'r2', track: 'Pretend Lane', off: '2026-12-01T19:08:00Z' }
  const R3 = { id: 'r3', track: 'Madeup Meadows', off: '2026-12-01T19:12:00Z' }
  const GONE = { id: 'r0', track: 'Madeup Meadows', off: '2026-12-01T18:59:00Z' }
  const onCard = (over = {}) => state({ races: [R3, GONE, R1, R2], race: R1, ...over })

  it('lists the upcoming races in off-time order, gone-off ones dropped, the focus marked', () => {
    const v = view(receive(msg(onCard()), NOW), { connected: true, now: NOW })
    expect(v.races.map(r => r.id)).toEqual(['r1', 'r2', 'r3'])
    expect(v.races.map(r => r.inFocus)).toEqual([true, false, false])
    expect(v.focus.id).toBe('r1')
    expect(v.waiting).toBe(false)
    expect(v.prices.fair.inside).toBe(2.52)
  })

  it("never shows the last race's prices under the next race's name: it waits", () => {
    const held = receive(msg(onCard()), NOW)
    // 19:04:00 on Render's clock: r1 is off, r2 in focus, and no state for r2 has arrived.
    const at = NOW + 4 * 60_000
    const v = view(held, { connected: true, now: at })
    expect(v.focus.id).toBe('r2')
    expect(v.waiting).toBe(true)
    expect(v.prices).toBeNull()
    expect(trapRows(v.prices).every(r => r.back === null && r.lay === null)).toBe(true)
    expect(v.races.map(r => r.id)).toEqual(['r2', 'r3'])
    expect(v.races[0].inFocus).toBe(true)
    // The Hub's state for r2 arrives: its prices show.
    const next = receive(msg(onCard({ race: R2, races: [R2, R3], priced_at: iso(300, at), received_at: iso(200, at) }), at), at)
    const w = view(next, { connected: true, now: at + 100 })
    expect(w.waiting).toBe(false)
    expect(w.focus.id).toBe('r2')
    expect(w.prices.race.id).toBe('r2')
  })

  it('goes by off time to the second, on the page as on the Hub', () => {
    const held = receive(msg(onCard()), NOW)
    expect(view(held, { connected: true, now: NOW + 4 * 60_000 - 1 }).focus.id).toBe('r1')
    expect(view(held, { connected: true, now: NOW + 4 * 60_000 }).focus.id).toBe('r2')
  })

  it("uses Render's clock for the off, not the phone's", () => {
    // The phone is 5 minutes slow: by its own clock r1 has not gone off, by Render's it has.
    const phone = NOW - 5 * 60_000
    const held = receive(msg(onCard(), NOW + 4 * 60_000), phone + 4 * 60_000)
    expect(view(held, { connected: true, now: phone + 4 * 60_000 }).focus.id).toBe('r2')
  })

  it('waits with nothing in focus once every race on the card has gone off', () => {
    const v = view(receive(msg(onCard()), NOW), { connected: true, now: NOW + 13 * 60_000 })
    expect(v.races).toEqual([])
    expect(v.focus).toBeNull()
    expect(v.waiting).toBe(true)
    expect(v.prices).toBeNull()
  })

  it('a state from a Hub before the race list shows its race and no list', () => {
    const v = view(receive(msg(), NOW), { connected: true, now: NOW })
    expect(v.races).toEqual([])
    expect(v.focus.track).toBe('Dummy Park')
    expect(v.waiting).toBe(false)
    expect(v.prices.fair.inside).toBe(2.52)
  })

  it('names a race without an id by its track and off', () => {
    expect(raceKey({ track: 'Dummy Park', off: 'x' })).toBe('Dummy Park|x')
    expect(raceKey({ id: 'r1', track: 'Dummy Park', off: 'x' })).toBe('r1')
    expect(raceKey(null)).toBeNull()
  })
})

describe('a late message', () => {
  it('is stale at once when handled long after Render sent it', () => {
    // Connected at NOW, the phone's clock and Render's agreeing.
    const first = receive(msg(), NOW)
    expect(first.offsetMs).toBe(0)
    // Render sent this one at NOW + 1 s; the phone handles it 600 s later.
    const sentAt = NOW + 1000
    const late = msg(state({ priced_at: iso(200, sentAt), received_at: iso(100, sentAt) }), sentAt)
    const handled = sentAt + 600_000
    const held = receive(late, handled, first.offsetMs)
    expect(held.offsetMs).toBe(0)                          // the delay is not taken as clock skew
    const v = view(held, { connected: true, now: handled })
    expect(v.stale).toBe(true)
    expect(ageText(v.ageMs)).toBe('10m')
  })

  it('keeps the largest offset seen, which a delay can only lower', () => {
    const a = receive(msg(), NOW + 50)                     // 50 ms in transit
    const b = receive(msg(msg().state, NOW + 1000), NOW + 1010, a.offsetMs)   // 10 ms
    expect(b.offsetMs).toBe(-10)
    const c = receive(msg(msg().state, NOW + 2000), NOW + 2400, b.offsetMs)   // 400 ms
    expect(c.offsetMs).toBe(-10)
  })

  it('measures afresh after a reset (no best offset passed)', () => {
    expect(receive(msg(), NOW + 90_000, null).offsetMs).toBe(-90_000)
  })
})

describe('coming back to the screen', () => {
  it('shows the held prices as old at once, until a new message arrives', () => {
    const held = receive(msg(), NOW)
    expect(view(held, { connected: true, now: NOW + 100 }).stale).toBe(false)
    expect(view(markResumed(held), { connected: true, now: NOW + 100 }).stale).toBe(true)
    expect(view(receive(msg(), NOW + 100), { connected: true, now: NOW + 100 }).stale).toBe(false)
    expect(markResumed(null)).toBeNull()
  })

  it('hears visibilitychange to visible and pageshow, and stops when asked', () => {
    const doc = new EventTarget()
    const win = new EventTarget()
    const calls = []
    const stop = watchResume(() => calls.push(doc.visibilityState), doc, win)
    doc.visibilityState = 'hidden'
    doc.dispatchEvent(new Event('visibilitychange'))
    expect(calls).toEqual([])
    doc.visibilityState = 'visible'
    doc.dispatchEvent(new Event('visibilitychange'))
    win.dispatchEvent(new Event('pageshow'))
    expect(calls).toEqual(['visible', 'visible'])
    stop()
    doc.dispatchEvent(new Event('visibilitychange'))
    win.dispatchEvent(new Event('pageshow'))
    expect(calls).toHaveLength(2)
  })
})

describe('the dummy label', () => {
  it('shows whenever the source is dummy, fresh or stale', () => {
    const held = receive(msg(), NOW)
    expect(view(held, { connected: true, now: NOW }).dummy).toBe(true)
    expect(view(held, { connected: false, now: NOW + 60_000 }).dummy).toBe(true)
  })

  it('does not show for another source', () => {
    expect(view(receive(msg(state({ source: 'betfair' })), NOW), { connected: true, now: NOW }).dummy).toBe(false)
  })
})

describe('formatting', () => {
  it('writes the off in London time', () => {
    expect(offText('2026-12-01T19:04:00+00:00')).toBe('19:04')
    expect(offText('2026-07-01T19:04:00+00:00')).toBe('20:04')
    expect(offText(null)).toBe('—')
  })

  it('writes the fair prices in decimal only, two places', () => {
    expect(fairText(2.5)).toBe('2.50')
    expect(fairText(1.37)).toBe('1.37')
    expect(fairText(null)).toBe('—')
    expect(fairText({ decimal: 2.5 })).toBe('—')
  })

  it('writes prices as the exchange does, and a missing one as a dash', () => {
    expect(priceText(8.2)).toBe('8.2')
    expect(priceText(3.05)).toBe('3.05')
    expect(priceText(null)).toBe('—')
  })

  it('lists six traps, a missing one with no prices', () => {
    const rows = trapRows(state())
    expect(rows.map(r => r.trap)).toEqual([1, 2, 3, 4, 5, 6])
    expect(rows[3]).toEqual({ trap: 4, back: null, lay: null })
    expect(rows[4]).toEqual({ trap: 5, back: 17.5, lay: null })
    expect(trapRows(null)).toHaveLength(6)
  })

  it('ages read in seconds, then minutes, then hours', () => {
    expect(ageText(null)).toBe('—')
    expect(ageText(4999)).toBe('4s')
    expect(ageText(65_000)).toBe('1m')
    expect(ageText(7_200_000)).toBe('2h')
  })
})

describe('connectLive', () => {
  class FakeES {
    static all = []
    constructor(url) { this.url = url; this.readyState = 0; this.closed = false; FakeES.all.push(this) }
    close() { this.closed = true; this.readyState = 2 }
  }

  beforeEach(() => { FakeES.all = []; vi.useFakeTimers() })
  afterEach(() => { vi.useRealTimers() })

  const setup = (poll = vi.fn(async () => msg())) => {
    const got = [], status = [], resets = []
    const stop = connectLive({
      EventSourceImpl: FakeES, poll, onMessage: m => got.push(m), onConnected: c => status.push(c),
      onReset: () => resets.push(got.length),
    })
    return { got, status, resets, stop, poll, es: () => FakeES.all.at(-1) }
  }

  it('resets the clock offset whenever a connection opens', async () => {
    const { resets, es, stop } = setup()
    es().onopen()
    expect(resets).toEqual([0])
    es().onerror()                       // falls back to polling: a new way in
    expect(resets).toEqual([0, 0])
    await vi.advanceTimersByTimeAsync(0)
    es().onopen()                        // the browser reconnected the stream
    expect(resets).toHaveLength(3)
    stop()
  })

  it('reads the stream and does not poll while it works', async () => {
    const { got, status, poll, es, stop } = setup()
    expect(es().url).toBe(STREAM_URL)
    es().onopen()
    es().onmessage({ data: JSON.stringify(msg()) })
    await vi.advanceTimersByTimeAsync(POLL_MS * 3)
    expect(poll).not.toHaveBeenCalled()
    expect(got).toHaveLength(1)
    expect(status.at(-1)).toBe(true)
    stop()
    expect(es().closed).toBe(true)
  })

  it('falls back to polling every 2 s when the stream fails, and stops once it is back', async () => {
    const { got, status, poll, es, stop } = setup()
    es().readyState = 0                 // the browser is reconnecting
    es().onerror()
    expect(status.at(-1)).toBe(false)
    await vi.advanceTimersByTimeAsync(0)
    expect(poll).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(POLL_MS)
    expect(poll).toHaveBeenCalledTimes(2)
    expect(got).toHaveLength(2)
    expect(status.at(-1)).toBe(true)
    es().onmessage({ data: JSON.stringify(msg()) })
    await vi.advanceTimersByTimeAsync(POLL_MS * 3)
    expect(poll).toHaveBeenCalledTimes(2)
    stop()
  })

  it('says the connection is down when a poll fails too', async () => {
    const { status, es, stop } = setup(vi.fn(async () => { throw new Error('offline') }))
    es().onerror()
    await vi.advanceTimersByTimeAsync(0)
    expect(status.at(-1)).toBe(false)
    stop()
  })

  it('opens a closed stream again later', async () => {
    const { es, stop } = setup()
    es().readyState = 2
    es().onerror()
    expect(FakeES.all).toHaveLength(1)
    await vi.advanceTimersByTimeAsync(REOPEN_MS)
    expect(FakeES.all).toHaveLength(2)
    stop()
  })

  it('polls from the start with no EventSource', async () => {
    const poll = vi.fn(async () => msg())
    const stop = connectLive({ EventSourceImpl: null, poll, onMessage: () => {}, onConnected: () => {} })
    await vi.advanceTimersByTimeAsync(POLL_MS)
    expect(poll).toHaveBeenCalledTimes(2)
    stop()
  })
})
