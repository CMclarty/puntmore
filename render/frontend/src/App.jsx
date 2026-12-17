import { useState, useEffect, lazy, Suspense } from 'react'
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import { getMe, getSite, logout as apiLogout } from './api'
import BottomNav, { landingFor } from './components/BottomNav'
import PageIdentity from './components/PageIdentity'
import TrackerPage from './pages/TrackerPage'
import LoginPage from './pages/LoginPage'
import { PUNTMORE, SITE, SITE_NAME, otherSiteUrl, setMeHost, siteTools, toolSite } from './site'
import styles from './App.module.css'

// The tracker and login are the entry points, so they stay in the main bundle.
// Everything else is a separate chunk fetched on first visit — a phone opening
// the tracker no longer downloads and parses the P&L chart code, the upload
// page or the two gated tools. They are small and same-origin, so the fetch is
// unnoticeable; Suspense covers it with the same wording as the boot state.
const UploadPage = lazy(() => import('./pages/UploadPage'))
const GoalscorersPage = lazy(() => import('./pages/GoalscorersPage'))
const PnlPage = lazy(() => import('./pages/PnlPage'))
const KellyPage = lazy(() => import('./pages/KellyPage'))
const BoostPage = lazy(() => import('./pages/BoostPage'))
const ShopPage = lazy(() => import('./pages/ShopPage'))
const Aw26Page = lazy(() => import('./pages/Aw26Page'))
const Three65Page = lazy(() => import('./pages/Three65Page'))
const TwoUpPage = lazy(() => import('./pages/TwoUpPage'))
const FinderPage = lazy(() => import('./pages/FinderPage'))
const CardsPage = lazy(() => import('./pages/CardsPage'))
const PropsPage = lazy(() => import('./pages/PropsPage'))
const DogsLivePage = lazy(() => import('./pages/DogsLivePage'))
const UsersPage = lazy(() => import('./pages/UsersPage'))

// The path the app was FIRST loaded at, captured once before the router starts
// navigating. A direct (hard) load of a focused route — e.g. saving /pnl to the
// home screen as a standalone ledger — shows just that tool with no switcher
// fan. Opening the app normally at / keeps the fan; reaching P&L via the fan is
// not a direct load, so this module-level capture stays on the entry URL.
const ENTRY_PATH = window.location.pathname
const FOCUSED_ROOTS = ['/pnl', '/virtuals']
const IS_FOCUSED = FOCUSED_ROOTS.some(r => ENTRY_PATH === r || ENTRY_PATH.startsWith(r + '/'))

// CardsPage is surfaced only to a grant that includes it (i.e. "*"), reached
// via the nav's "More" sheet. The acca boost returns as a 365 tab on OddsPapi.

// Each site shows only its own tools (site.js): Callum's personal tools on Me,
// every public tool on the main domain; with no Me (ME_HOST blank) the main
// domain shows them all. The grant itself is shared by both.
// `owner`: the grant holds `admin` ("*", Callum's alone), on either site.
const forSite = u => u && { ...u, tools: siteTools(u.tools), owner: !!u.tools?.includes('admin') }

export default function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)
  const [bootError, setBootError] = useState(null)

  const adopt = u => setUser(forSite(u))

  useEffect(() => {
    // Which host is Me, if any (ME_HOST), is settled before the user: it
    // decides which of the user's tools this site shows (site.js).
    Promise.all([getSite(), getMe()])
      .then(([s, u]) => { setMeHost(s?.me_host); setUser(forSite(u)); setBootError(null) })
      .catch(e => {
        // A 401 is not an error — getMe returns null for it and we fall through
        // to the login route. Anything reaching here is the API being reachable
        // but unhealthy (502 mid-deploy) or the fetch failing outright, and it
        // must be said out loud: this used to render as a blank page, which is
        // indistinguishable from a bundle that never booted.
        setUser(null)
        setBootError(e?.message || 'Could not reach the server')
      })
      .finally(() => setLoading(false))
  }, [])

  async function handleLogout() {
    try { await apiLogout() } catch { /* ignore */ }
    setUser(null)
  }

  if (loading) return <div className={styles.boot}>Loading…</div>
  if (bootError) return <BootError detail={bootError} />

  // Keyed by tool: Paddy and Hills are the same page component, and without
  // a key React kept the one instance across the switch, so the other book's
  // matches (and its offer and filter choices) stayed up until the new feed
  // landed. A different tool is always a fresh page.
  const protectTool = (el, tool) => (
    <Protected key={tool} user={user} tool={tool} onLogout={handleLogout}>{el}</Protected>
  )

  return (
    <BrowserRouter>
      <PageIdentity />
      <main className={`${styles.main} ${IS_FOCUSED ? styles.focused : ''}`}>
        <Suspense fallback={<div className={styles.boot}>Loading…</div>}>
        <Routes>
          <Route path="/login" element={<LoginRoute user={user} onLogin={adopt} />} />
          {/* The tracker opens on its landing page; /t/<code> is one coupon.
              Me has no tracker, and an account without the tracker (Paddy and
              Hills only) has none either: "/" lands on the first tool granted. */}
          <Route path="/" element={SITE === PUNTMORE && (!user || user.tools?.includes('coupons'))
            ? protectTool(<TrackerPage />, 'coupons')
            : <SiteHome user={user} onLogout={handleLogout} />} />
          <Route path="/t/:code" element={protectTool(<TrackerPage />, 'coupons')} />
          {/* One ISSUE of a type — the midweek GG Bonus while the weekend one
              is also up. Without this every issue of a type shared one page
              and one combination, so only the newest was readable. */}
          <Route path="/t/:code/:couponId" element={protectTool(<TrackerPage />, 'coupons')} />
          <Route path="/upload" element={protectTool(<UploadPage user={user} />, 'coupons')} />
          {/* Goalscorers lives under 365 now (Oct 2026); old links land there. */}
          <Route path="/goalscorers" element={<Navigate to="/365/scorers" replace />} />
          {/* Two independent ledgers, one per racing category. Bare /pnl lands
              on dogs, the ledger that existed before the split. */}
          <Route path="/pnl" element={<Navigate to="/pnl/dogs" replace />} />
          <Route path="/pnl/dogs" element={protectTool(<PnlPage category="dogs" />, 'pnl')} />
          {/* Virtuals (Oct 2026): the boost priced inside its ledger, one page.
              An account with the boost but no ledger gets the calculator
              alone. The old addresses of both halves land here. */}
          <Route path="/virtuals" element={protectTool(
            user?.tools?.includes('pnl') ? <PnlPage category="virtuals" /> : <BoostPage />,
            ['pnl', 'boost'],
          )} />
          <Route path="/pnl/virtuals" element={<Navigate to="/virtuals" replace />} />
          {/* The Game Boy battle skin is GONE (Aug 2026) — see PLAN.md, it comes
              back once the tracker itself is finished. Its paths stay as
              redirects, not 404s: the skin was installable to a phone's home
              screen, so an already-installed shortcut still opens the ledger it
              was a skin OF rather than a dead page. */}
          <Route path="/pnl/battle" element={<Navigate to="/pnl/dogs" replace />} />
          <Route path="/pnl/dogs/battle" element={<Navigate to="/pnl/dogs" replace />} />
          <Route path="/pnl/virtuals/battle" element={<Navigate to="/virtuals" replace />} />
          <Route path="/kelly" element={protectTool(<KellyPage />, 'kelly')} />
          <Route path="/boost" element={<Navigate to="/virtuals" replace />} />
          <Route path="/shop" element={protectTool(<ShopPage />, 'shop')} />
          {/* Finder, Callum's tips: on me, or the main domain while there is no me (site.js). */}
          <Route path="/finder" element={protectTool(<FinderPage />, 'finder')} />
          {/* AW 26, Callum's slips: on me, or the main domain while there is no me (site.js). */}
          <Route path="/aw26" element={protectTool(<Aw26Page />, 'aw26')} />
          {/* Props, Paddy's player props: on me, or the main domain while there is no me (site.js). */}
          <Route path="/props" element={protectTool(<PropsPage />, 'props')} />
          {/* Live dogs fair prices: on me, or the main domain while there is no me (site.js).
              Its own path, apart from the Dogs P&L ledger's /pnl/dogs. */}
          <Route path="/dogs-live" element={protectTool(<DogsLivePage />, 'dogslive')} />
          {/* Users, the accounts: on me, held only by a "*" account (the register, 25 Nov 2026). */}
          <Route path="/users" element={protectTool(<UsersPage />, 'admin')} />
          {/* 365: the bet365 offers, a tab each. The acca boost tab returns on
              OddsPapi (PLAN.md item 11); its old addresses land on the tool. */}
          <Route path="/365" element={<Three65Page tools={user?.tools} />}>
            <Route path="2up" element={protectTool(<TwoUpPage />, 'accabonus')} />
            <Route path="acca" element={<Navigate to="/365" replace />} />
            <Route path="scorers" element={protectTool(<GoalscorersPage />, 'goalscorers')} />
          </Route>
          <Route path="/accabonus" element={<Navigate to="/365" replace />} />
          <Route path="/tennis" element={<Navigate to="/365" replace />} />
          <Route path="/paddy" element={protectTool(<CardsPage owner={user?.owner} />, 'cards')} />
          <Route path="/paddy/acca" element={<Navigate to="/paddy" replace />} />
          {/* Renamed from Cards (Oct 2026): installed shells and bookmarks
              still open /cards. */}
          <Route path="/cards" element={<Navigate to="/paddy" replace />} />
          {/* Hills: the Paddy page priced against William Hill. */}
          <Route path="/hills" element={protectTool(<CardsPage book="hills" />, 'hills')} />
        </Routes>
        </Suspense>
      </main>
      {user && !IS_FOCUSED && <BottomNav onLogout={handleLogout} username={user.username} tools={user.tools} />}
    </BrowserRouter>
  )
}

/**
 * Gate a route on a tool grant: not logged in → login; logged in but not
 * granted this tool → the no-access notice (never a redirect to another guarded
 * route, which would loop for a user granted nothing).
 *
 * The redirect to /login carries the page that was asked for, because `replace`
 * drops the history entry it stands on — without this the destination is gone
 * before the password is typed, and every login ended on the tracker's landing
 * page no matter which tool was opened.
 */
function Protected({ user, tool, onLogout, children }) {
  const location = useLocation()
  // Another site's tool: go to the site that owns it, same path (it has its
  // own login).
  if ([].concat(tool).every(t => toolSite(t) !== SITE)) {
    return <OtherSite path={location.pathname + location.search} site={toolSite([].concat(tool)[0])} />
  }
  if (!user) {
    // In the URL rather than router state: state is lost on a reload, and a
    // phone reloads a backgrounded page whenever it feels like it. The API
    // layer's own redirect (api.js) can only use the URL anyway, so one
    // mechanism serves both.
    const next = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/login?next=${next}`} replace />
  }
  // One tool, or any of several (a page two grants can reach).
  if (![].concat(tool).some(t => user.tools?.includes(t))) return <NoAccess onLogout={onLogout} />
  return children
}

function OtherSite({ path, site }) {
  useEffect(() => { window.location.replace(otherSiteUrl(path, site)) }, [path, site])
  return <div className={styles.boot}>Opening…</div>
}

// "/" on Me, or on the main domain for an account without the tracker: the
// first of the site's tools the account has.
function SiteHome({ user, onLogout }) {
  if (!user) return <Navigate to="/login" replace />
  const to = landingFor(user.tools)
  // "/" is this very route: a landing that resolves to it would loop.
  if (!user.tools?.length || to === '/') return <NoAccess onLogout={onLogout} />
  return <Navigate to={to} replace />
}

/**
 * The login page, and where a signed-in visitor to it goes: back to whatever
 * `Protected` was guarding, or — on a direct visit to /login, where there is no
 * such page — the first tool the account can see.
 *
 * The destination rides in `?next=`, set by whichever guard sent you here —
 * the in-app one (Protected) or the API layer's full page load when a session
 * lapses mid-use. Both use the URL, so a reload on the login page keeps it.
 */
function LoginRoute({ user, onLogin }) {
  const location = useLocation()
  if (!user) return <LoginPage onLogin={onLogin} />
  const next = new URLSearchParams(location.search).get('next')
  return <Navigate to={returnTo(next) || landingFor(user.tools)} replace />
}

/**
 * A return path is only honoured if it is a path on this site: one leading
 * slash (`//host` and `https://host` are somewhere else entirely), and not
 * /login itself, which would bounce straight back here.
 */
function returnTo(from) {
  if (typeof from !== 'string' || !from.startsWith('/') || from.startsWith('//')) return null
  return from === '/login' || from.startsWith('/login?') ? null : from
}

// Shown when the app loads but the API doesn't answer healthily — most often
// the ~40s container swap on a deploy. Retry is a hard reload so it also drops
// any service-worker shell that's pinned to a build whose assets are gone.
function BootError({ detail }) {
  return (
    <div className={styles.noAccess}>
      <p>Couldn’t reach {SITE_NAME}. If a deploy is in progress this clears on its own in a minute.</p>
      <p className={styles.bootDetail}>{detail}</p>
      <button type="button" onClick={() => window.location.reload()}>Retry</button>
    </div>
  )
}

function NoAccess({ onLogout }) {
  return (
    <div className={styles.noAccess}>
      <p>Your account has no tools enabled. Ask an admin for access.</p>
      <button type="button" onClick={onLogout}>Log out</button>
    </div>
  )
}
