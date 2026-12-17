import { describe, expect, it } from 'vitest'
import {
  age, BOOK_MARKETS, paddyMarkets, defaultMarkets, filterMarkets, isDefaultMarkets, kickoff, lineLabel, marketLabel, marketsLabel,
  savedMarkets, selKey, snapOdds,
} from './paddy'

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

describe('the markets pill, per book', () => {
  // On main before team fouls, Hills offered these, and its pill read "Markets" at its defaults.
  const HILLS_ON_MAIN = ['corners', 'cards', 'goals', 'saves', 'team_corners', 'team_cards']
  const hills = BOOK_MARKETS.hills
  const paddy = BOOK_MARKETS.paddy
  it('leaves Hills its chips as they were: no Fouls', () => {
    expect(hills).toEqual(HILLS_ON_MAIN)
    expect(hills.map(marketLabel)).toEqual(['Corners', 'Cards', 'Goals', 'Saves', 'Team corners', 'Team cards'])
  })
  it('gives Paddy a Fouls chip, on by default', () => {
    expect(paddy.map(marketLabel)).toContain('Fouls')
    expect(defaultMarkets(paddy)).toContain('fouls')
    expect(defaultMarkets(paddy)).not.toContain('most_corners')
  })
  it('reads "Markets" on Hills with no saved filter, a filter saved on main, or one saved now', () => {
    for (const saved of [null, { markets: HILLS_ON_MAIN }, { markets: HILLS_ON_MAIN, known: hills }]) {
      const markets = filterMarkets(saved, hills)
      expect(markets).toEqual(HILLS_ON_MAIN)
      expect(isDefaultMarkets(markets, hills)).toBe(true)
      expect(marketsLabel(markets, hills)).toBe('Markets')
    }
  })
  it('keeps a Hills choice as it was', () => {
    expect(marketsLabel(filterMarkets({ markets: ['saves'] }, hills), hills)).toBe('Saves')
    expect(marketsLabel(filterMarkets({ markets: [] }, hills), hills)).toBe('No markets')
    expect(isDefaultMarkets(filterMarkets({ markets: ['corners', 'cards'] }, hills), hills)).toBe(false)
  })
  it('turns Fouls on for a Paddy filter saved before it, so the pill still reads "Markets"', () => {
    const before = ['corners', 'cards', 'goals', 'saves', 'team_corners', 'team_cards']
    const markets = filterMarkets({ markets: before }, paddy)
    expect(markets).toContain('fouls')
    expect(marketsLabel(markets, paddy)).toBe('Markets')
    expect(marketsLabel(filterMarkets(null, paddy), paddy)).toBe('Markets')
  })
})

describe('team shots on target on the markets pill', () => {
  const paddy = BOOK_MARKETS.paddy
  it('gives Paddy a Shots on target chip, on by default, and Hills none', () => {
    expect(paddy).toContain('sot')
    expect(marketLabel('sot')).toBe('Shots on target')
    expect(defaultMarkets(paddy)).toContain('sot')
    expect(BOOK_MARKETS.hills).not.toContain('sot')
  })
  it('turns SOT on for a Paddy filter saved with fouls but before SOT, a market turned off staying off', () => {
    const known = paddy.filter(m => m !== 'sot')
    const before = defaultMarkets(known)
    const markets = filterMarkets({ markets: before, known }, paddy)
    expect(markets).toContain('sot')
    expect(marketsLabel(markets, paddy)).toBe('Markets')
    const noFouls = filterMarkets({ markets: before.filter(m => m !== 'fouls'), known }, paddy)
    expect(noFouls).toContain('sot')
    expect(noFouls).not.toContain('fouls')
  })
  it('turns fouls and SOT on for a Paddy filter saved before either', () => {
    const markets = filterMarkets({ markets: ['corners', 'cards', 'goals', 'saves', 'team_corners', 'team_cards'] }, paddy)
    expect(markets).toEqual(expect.arrayContaining(['fouls', 'sot']))
    expect(marketsLabel(markets, paddy)).toBe('Markets')
  })
})

describe('the "N or more" ladder', () => {
  const bet = (pick, line) => ({ matchId: 'fx1', pick, line, side: 'Over' })
  it('groups a team\'s SOT lines into one row, as its fouls and a keeper\'s saves', () => {
    for (const [a, b] of [['Tottenham 5+ shots on target', 'Tottenham 7+ shots on target'],
      ['Tottenham 10+ fouls', 'Tottenham 12+ fouls'], ['Fulham keeper 4+ saves', 'Fulham keeper 6+ saves']]) {
      expect(selKey(bet(a, 4.5))).toBe(selKey(bet(b, 6.5)))
    }
  })
  it('keeps each team and each market its own row', () => {
    const keys = ['Tottenham 5+ shots on target', 'Fulham 5+ shots on target', 'Tottenham 5+ fouls']
      .map(p => selKey(bet(p, 4.5)))
    expect(new Set(keys).size).toBe(3)
  })
  it('labels a SOT line by its number, a plain line by its side and line', () => {
    expect(lineLabel(bet('Tottenham 5+ shots on target', 4.5))).toBe('5+')
    expect(lineLabel(bet('Over 9.5 corners', 9.5))).toBe('O9.5')
  })
})

it("offers saves and team fouls to the owner alone", () => {
  expect(paddyMarkets(true)).toEqual(BOOK_MARKETS.paddy)
  expect(paddyMarkets(false)).toEqual(BOOK_MARKETS.paddy.filter(m => m !== 'saves' && m !== 'fouls'))
  // a filter saved with them keeps only what is still offered
  expect(filterMarkets({ markets: ['saves', 'fouls', 'sot'], known: BOOK_MARKETS.paddy }, paddyMarkets(false)))
    .toEqual(['sot'])
})
