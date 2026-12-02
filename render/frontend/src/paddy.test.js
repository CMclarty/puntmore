import { describe, expect, it } from 'vitest'
import { age, kickoff, savedMarkets, snapOdds } from './paddy'

describe('age', () => {
  const now = Date.parse('2026-11-08T15:05:00Z')
  it('counts minutes, then hours', () => {
    expect(age('2026-11-08T15:04:40Z', now)).toBe('now')
    expect(age('2026-11-08T15:02:00Z', now)).toBe('3m')
    expect(age('2026-11-08T13:01:00Z', now)).toBe('2h')
  })
  it('says nothing without a time', () => {
    expect(age(null, now)).toBe(null)
    expect(age(undefined, now)).toBe(null)
  })
})

describe('kickoff', () => {
  const now = new Date(2026, 10, 8, 12, 0).getTime()   // Sun 8 Nov, local
  it('is the time alone today', () => {
    expect(kickoff(new Date(2026, 10, 8, 16, 30).toISOString(), now)).toEqual({ day: null, time: '16:30' })
  })
  it('puts the day above another day', () => {
    expect(kickoff(new Date(2026, 10, 9, 20, 0).toISOString(), now)).toEqual({ day: 'Mon', time: '20:00' })
  })
})

describe('snapOdds', () => {
  it('catches a drag near the price and leaves the rest alone', () => {
    expect(snapOdds(2.4, 2.5)).toBe(2.5)
    expect(snapOdds(2.65, 2.5)).toBe(2.5)
    expect(snapOdds(2.3, 2.5)).toBe(2.3)
    expect(snapOdds(2.7, 2.5)).toBe(2.7)
    expect(snapOdds(8, 2.5)).toBe(8)
  })
})

describe('savedMarkets', () => {
  const offered = ['corners', 'saves', 'fouls', 'most_cards']
  const defaults = ['corners', 'saves', 'fouls']
  it('keeps what was saved, less what is no longer offered', () => {
    expect(savedMarkets(['saves', 'gone'], offered, defaults, offered)).toEqual(['saves'])
  })
  it('turns on a default market the saved filter never knew', () => {
    // saved before team fouls existed: fouls is on, a market turned off stays off
    expect(savedMarkets(['saves'], offered, defaults, ['corners', 'saves', 'most_cards']))
      .toEqual(['saves', 'fouls'])
  })
  it('leaves a known market off when it was turned off', () => {
    expect(savedMarkets(['corners'], offered, defaults, offered)).toEqual(['corners'])
  })
  it('never turns on a market that is off by default', () => {
    expect(savedMarkets([], offered, defaults, ['corners', 'saves', 'fouls'])).toEqual([])
  })
})
