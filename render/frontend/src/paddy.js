// The Paddy board's small pure helpers (pages/CardsPage.jsx), pinned by paddy.test.js.

// How long ago the prices were fetched: "now", "3m", "2h".
export function age(iso, now) {
  if (!iso) return null
  const m = Math.max(0, Math.floor((now - new Date(iso).getTime()) / 60_000))
  return m < 1 ? 'now' : m < 60 ? `${m}m` : `${Math.floor(m / 60)}h`
}

// Kick-off: the time, with the day above it when the game isn't today.
export function kickoff(iso, now = Date.now()) {
  const d = new Date(iso)
  const day = d.toDateString() === new Date(now).toDateString() ? null
    : d.toLocaleDateString('en-GB', { weekday: 'short' })
  return { day, time: d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }) }
}

// The odds slider catches at one price: a drag that lands within `zone` of
// `at` goes to `at` exactly.
export function snapOdds(o, at, zone = 0.15) {
  return Math.abs(o - at) <= zone + 1e-9 ? at : o
}

// A remembered market filter, read back: what it holds that is still offered,
// plus any market on by default that it never knew (`known`: the markets
// offered when it was saved), so a market added later (team fouls, 2 Dec
// 2026; team shots on target, 10 Dec 2026) shows without a tap, while one
// turned off stays off.
export function savedMarkets(saved, offered, defaults, known) {
  const kept = saved.filter(m => offered.includes(m))
  return [...kept, ...defaults.filter(m => !known.includes(m) && !kept.includes(m))]
}

// The markets on the markets pill (pages/CardsPage.jsx), per book. Team fouls
// (2 Dec 2026) and team shots on target (`sot`, 10 Dec 2026) are Paddy's alone:
// Hills offers what it offered before them.
const MARKETS = ['corners', 'cards', 'goals', 'saves', 'fouls', 'sot', 'team_corners', 'team_cards', 'most_corners',
  'most_cards']
const PADDY_ONLY = ['fouls', 'sot']
// Goalkeeper saves and team fouls are Callum's alone (17 Dec 2026): the API
// serves them to no one else (cards/feed.py), so no one else is offered them.
const OWNER_ONLY = ['saves', 'fouls']
export const paddyMarkets = owner => (owner ? MARKETS : MARKETS.filter(m => !OWNER_ONLY.includes(m)))
// What a filter saved before team fouls was offered: it carries no `known`.
const MARKETS_BEFORE_FOULS = MARKETS.filter(m => !PADDY_ONLY.includes(m))
// "Most corners / cards" rows carry a FAIR price only — the vendor feed has no
// Paddy quote for them; the terminal does. Read against the shop screen, so
// off by default, and Paddy's only.
const FAIR_ONLY = ['most_corners', 'most_cards']
export const BOOK_MARKETS = {
  paddy: MARKETS,
  hills: MARKETS.filter(m => !FAIR_ONLY.includes(m) && !PADDY_ONLY.includes(m)),
}
const MARKET_LABELS = { sot: 'Shots on target', team_corners: 'Team corners', team_cards: 'Team cards',
  most_corners: 'Most corners', most_cards: 'Most cards' }
export const marketLabel = m => MARKET_LABELS[m] || m[0].toUpperCase() + m.slice(1)

// A book's markets on by default: all it offers but the fair-only ones.
export const defaultMarkets = offered => offered.filter(m => !FAIR_ONLY.includes(m))

// Whether a choice is the book's own defaults (the pill then reads "Markets", unmarked).
export function isDefaultMarkets(markets, offered) {
  const d = defaultMarkets(offered)
  return markets.length === d.length && d.every(m => markets.includes(m))
}

// The markets pill's text.
export function marketsLabel(markets, offered) {
  if (isDefaultMarkets(markets, offered)) return 'Markets'
  if (!markets.length) return 'No markets'
  return markets.length === 1 ? marketLabel(markets[0]) : `${markets.length} markets`
}

// The markets of a remembered filter (`saved`, parsed; null when none), for a
// book offering `offered`: its defaults when there is none (savedMarkets).
export function filterMarkets(saved, offered) {
  if (!saved || !Array.isArray(saved.markets)) return defaultMarkets(offered)
  return savedMarkets(saved.markets, offered, defaultMarkets(offered),
    Array.isArray(saved.known) ? saved.known : MARKETS_BEFORE_FOULS)
}

// "N or more" picks ("Brentford keeper 4+ saves", "Liverpool 10+ fouls",
// "Tottenham 5+ shots on target") carry their number as " N+ ".
const N_PLUS = / (\d+\+) /
// A line's label in a selection's ladder: "5+", or "O9.5" / "U9.5".
export const lineLabel = b => b.pick.match(N_PLUS)?.[1] ?? (b.side === 'Over' ? 'O' : 'U') + b.line.toFixed(1)
// A selection = one match · market · side · (team): its lines differ only by the
// number. Drop the line from the pick (always " X.X ", space-padded) to get a
// key shared across the ladder — for plain Over/Under and team picks alike.
export const selKey = b => `${b.matchId}|${b.pick.replace(` ${b.line.toFixed(1)} `, ' ').replace(N_PLUS, ' ')}`
