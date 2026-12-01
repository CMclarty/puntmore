import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  POLL_MS, REOPEN_MS, STALE_AFTER_MS, STREAM_URL, ageText, connectLive, offText, priceText,
  receive, trapRows, view,
} from './dogsLive'

const NOW = Date.UTC(2026, 11, 1, 19, 0, 0)
const iso = (msAgo, from = NOW) => new Date(from - msAgo).toISOString()

const state = (over = {}) => ({
  source: 'dummy',
  race: { track: 'Dummy Park', off: '2026-12-01T19:04:00+00:00' },
  traps: [{ trap: 1, back: 8.2, lay: 8.8 }, { trap: 2, back: 5.6, lay: 5.8 },
    { trap: 3, back: 9.6, lay: 11 }, { trap: 5, back: 17.5, lay: null }, { trap: 6, back: 3.05, lay: 3.15 }],
  fair: {
    inside: { decimal: 2.52, fraction: '29/19' }, outside: { decimal: 1.66, fraction: '2/3' },
    odds: { decimal: 3.67, fraction: '8/3' }, evens: { decimal: 1.37, fraction: '3/8' },
  },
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
    expect(view(null, { connected: true, now: NOW })).toEqual({ state: null, dummy: false, ageMs: null, stale: true })
  })

  it('takes nothing from a response that is not a message', () => {
    expect(receive([])).toBeNull()                 // the service worker's answer to a failed fetch
    expect(receive(null)).toBeNull()
    expect(receive({ detail: 'x' })).toBeNull()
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
    const got = [], status = []
    const stop = connectLive({ EventSourceImpl: FakeES, poll, onMessage: m => got.push(m), onConnected: c => status.push(c) })
    return { got, status, stop, poll, es: () => FakeES.all.at(-1) }
  }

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
