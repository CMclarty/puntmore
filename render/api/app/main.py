import logging
import os
import time
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from .database import engine, SessionLocal
from .models import Base, User
from .seed import seed
from .schemas import HealthOut, ReadyOut
from .config import settings
from .security import (
    require_any_grant,
    require_tool,
    seed_users,
    ensure_schema,
    weak_seed_passwords,
    MIN_PASSWORD_LENGTH,
    SESSION_SECRET,
)
from . import coupon_types
from .providers.oddspapi_coupon import OddsPapiCouponProvider
from .providers.mock_odds import MockOddsProvider
from .providers.claude_ocr import ClaudeOCRProvider
from .providers.gemini_ocr import GeminiOCRProvider
from .providers.mock_ocr import MockOCRProvider
from .providers.verified_ocr import VerifiedOCRProvider, describe_ocr
from .notifications.discord import NullNotificationProvider
from .notifications.routes import RoutedNotifier
from .scheduler import cleanup_kicked_off_legs, cleanup_old_coupons, start_scheduler
from .routers import coupons
from .routers.upload import router as upload_router
from .routers import cards as cards_router
from .routers import saves_ingest as saves_ingest_router
from .routers import goalscorers as goalscorers_router
from .routers import hills as hills_router
from .routers import pnl as pnl_router
from .routers import shop as shop_router
from .routers import aw26 as aw26_router
from .routers import auth as auth_router
from .routers import admin as admin_router
from .routers import state as state_router
from .routers import diagnostics as diagnostics_router
from .routers import value as value_router
from .routers import twoup as twoup_router
from .routers import finder as finder_router
from .routers import props as props_router
from .routers import dogslive as dogslive_router
from . import diagnostics

logger = logging.getLogger("uvicorn.error")

# A request slower than this is recorded. Render returns 502 when its own
# timeout is hit, and the app never sees that, so the run-up is the only
# warning available. OCR uploads are legitimately slow, so this sits well above
# a normal page load rather than at it.
SLOW_REQUEST_MS = 8000


def _warmable(hills_source):
    """The Hills source the scheduler pre-loads: odds-api.net's only (its slow
    `hills_warm` job). On OddsPapi Hills shares Paddy's budget and is not
    warmed."""
    from .cards.oddsapinet import OddsApiNetHillsSource
    return hills_source if isinstance(hills_source, OddsApiNetHillsSource) else None


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    db = SessionLocal()
    try:
        seed(db)
        # The database is the source of truth for accounts (the register,
        # 25 Nov 2026): they are managed on the Users page. AUTH_USERS only
        # bootstraps an EMPTY users table, and never regrants an existing row.
        created = seed_users(db, settings.auth_users)
        if created:
            logger.info("Seeded %d user(s) from AUTH_USERS (empty users table)", created)
        # Login is reachable from the public internet, so a guessable password
        # is the whole attack. Warn every startup until it is fixed. Seeding
        # never rewrites a PASSWORD, so changing AUTH_USERS changes nothing live:
        # a "*" account's is set by hand in Render's shell, any other account is
        # removed on the Users page and added again (render/api/AGENTS.md).
        weak = weak_seed_passwords(settings.auth_users)
        if weak:
            logger.warning(
                "WEAK PASSWORD in AUTH_USERS for user(s): %s — guessable or under %d chars. "
                "Editing AUTH_USERS changes no live password; to change one, see "
                "render/api/AGENTS.md, Accounts.",
                ", ".join(weak), MIN_PASSWORD_LENGTH,
            )
        # AW 26 counts cash only since 10 Nov 2026: refund slips stored before
        # are re-valued and re-settled once (a no-op after). Never blocks boot.
        try:
            from .aw26.service import reprice_refund_slips
            n = reprice_refund_slips(db)
            if n:
                logger.info("aw26: %d refund or free bet slip(s) re-valued", n)
        except Exception:
            db.rollback()
            logger.exception("aw26: re-valuing refund slips failed")
    finally:
        db.close()

    # Goalscorers is PARKED (5 Nov 2026): its odds vendor is gone and it
    # returns on OddsPapi only. The pipeline stays in the tree behind
    # ENABLE_GOALSCORERS=false and gets no client until it is rebuilt on
    # OddsPapi (PLAN.md, Parked).
    odds_client = None
    app.state.cards_client = None
    app.state.hills_client = None
    # Paddy Power's corners/cards come from OddsPapi when it is configured:
    # no other vendor carries them (cards/oddspapi.py). Pinnacle's side comes
    # from OddsPapi too (`oddspapi_fair_book`).
    # ONE OddsPapi client for both the Paddy source and the coupon provider: its
    # rate-limit lock, daily budget and caches are per instance, so two of them
    # doubled the effective daily cap and fetched the same Pinnacle chunks twice.
    oddspapi_client = None
    if settings.oddspapi_api_key:
        from .cards.oddspapi import DOMESTIC_CUPS, OddsPapiClient, OddsPapiPaddySource
        oddspapi_client = OddsPapiClient(settings.oddspapi_api_key)
        app.state.cards_client = OddsPapiPaddySource(oddspapi_client,
                                                     extra_tournaments=DOMESTIC_CUPS)
        logger.info("Cards: Paddy Power side from OddsPapi, fair side from %s",
                    f"OddsPapi {settings.oddspapi_fair_book}"
                    if settings.oddspapi_fair_book else "none (set ODDSPAPI_FAIR_BOOK)")

    # The fits from before the restart, read back before anything prices
    # (cards/fit_store.py). FIT_CACHE_PATH names the file, on the disk; blank
    # (tests, a dev box) keeps the fits in memory only.
    from .cards import fit_store
    fit_store.PATH = settings.fit_cache_path or None
    fit_store.load()

    # Hills: on odds-api.net when ODDSAPINET_API_KEY is set, else the same
    # pipeline against William Hill on the SAME OddsPapi client (one budget,
    # one rate limit, Pinnacle's chunks cached once) — hills/vendor.py. On
    # OddsPapi it fetches only when its page asks; on odds-api.net the
    # `hills_warm` job also pre-loads it slowly (scheduler.warm_hills).
    # odds-api.net's daily count is stored (table `oddsapinet_usage`), so a
    # deploy does not zero the cap.
    from .hills.vendor import build_hills_source
    from .cards.oddsapinet_usage import SqlUsageStore
    app.state.hills_client = build_hills_source(settings.oddsapinet_api_key, oddspapi_client,
                                                usage_store=SqlUsageStore())
    if app.state.hills_client is None:
        logger.warning("Hills: no odds source (set ODDSAPINET_API_KEY or ODDSPAPI_API_KEY)")
    else:
        logger.info("Hills: William Hill and Pinnacle from %s", app.state.hills_client.vendor)
        if hasattr(app.state.hills_client, "on_pass"):
            # Hills' board is priced after each fetch pass, off the page.
            from .cards.feed import prime_fits
            _hills = app.state.hills_client
            _hills.on_pass = lambda events: prime_fits(events, _hills.book)

    # The 2-Up engine's feed: Pinnacle's 1X2 on the SAME OddsPapi client (one
    # budget, one rate limit; Pinnacle's chunks shared with the coupon tracker
    # and Paddy), bet365's price from Bookie Bashing's tracker as the Hub posts
    # it (`app.state.twoup_tracker`, in memory) or, with
    # TWOUP_BET365_SOURCE=oddspapi, from OddsPapi. No key = no feed, and
    # /api/ready says so.
    from .twoup.tracker import TrackerStore
    app.state.twoup_tracker = TrackerStore()
    # Live dogs fair prices: the newest state the Hub posted, in memory only.
    from .dogslive.store import LiveStore
    app.state.dogslive = LiveStore()
    app.state.twoup_feed = None
    if settings.enable_twoup and oddspapi_client is not None:
        from .twoup.feed import TwoUpFeed
        app.state.twoup_feed = TwoUpFeed(oddspapi_client, tracker=app.state.twoup_tracker)

    # Coupon odds provider (behind the OddsProvider seam).
    #
    # OddsPapi is the live source: Pinnacle's 1X2 + goal totals + team goal
    # totals come back in one bulk request per tournament chunk, which the
    # provider-agnostic GridCouponProvider fits the score grid from and derives
    # GG / GG-No-Draw / TTS / Win-and-Over / Win-to-Nil off. Without a key the
    # tracker runs on the mock and says so loudly — there is no other source.
    # "bettingiscool" is accepted as a LEGACY alias for "oddspapi": bettingiscool
    # is gone, but a stale COUPON_ODDS_SOURCE=bettingiscool on Render must route
    # to OddsPapi rather than silently drop the tracker to the mock.
    source = settings.coupon_odds_source
    provider = None

    if source in ("oddspapi", "bettingiscool"):
        if oddspapi_client is not None:
            provider = OddsPapiCouponProvider(
                oddspapi_client, cache_ttl=settings.coupon_odds_cache_ttl,
            )
        else:
            logger.warning(
                "COUPON_ODDS_SOURCE=%s but ODDSPAPI_API_KEY is unset — "
                "coupon pricing will be MOCKED (every selection blank).", source
            )

    app.state.odds_provider = provider or MockOddsProvider()
    logger.info(
        "Coupon odds provider: %s (source=%s, cache_ttl=%ss)",
        type(app.state.odds_provider).__name__, source,
        settings.coupon_odds_cache_ttl,
    )
    if isinstance(app.state.odds_provider, MockOddsProvider):
        logger.warning(
            "COUPON PRICING IS MOCKED — no odds provider is configured, so "
            "EVERY selection will show blank fair odds. Set "
            "ODDSPAPI_API_KEY to price real legs."
        )
    # A real provider is always WRAPPED: every price on a priced grid is read
    # twice, by separate calls over separate pieces of the page, and kept only
    # where the reads agree. Not a dial — a switch to turn the check off is a
    # switch that ends up off, and the failure it catches (a whole column of
    # prices one row out) is invisible on screen. The mock is not wrapped: it
    # returns canned rows whatever it is shown, so there is nothing to compare.
    if settings.google_api_key:
        app.state.ocr_provider = VerifiedOCRProvider(
            GeminiOCRProvider(settings.google_api_key)
        )
    elif settings.anthropic_api_key:
        app.state.ocr_provider = VerifiedOCRProvider(
            ClaudeOCRProvider(settings.anthropic_api_key)
        )
    else:
        # Falling back to the mock in a deployment means every upload silently
        # returns canned rows and the user's photo is never read. That has
        # happened; make it impossible to miss.
        app.state.ocr_provider = MockOCRProvider()
        logger.error(
            "NO OCR KEY SET — using MockOCRProvider. Uploads will return "
            "hard-coded test rows and your coupon image will NOT be read. "
            "Set ANTHROPIC_API_KEY (or GOOGLE_API_KEY) and restart."
        )
    logger.info("OCR provider: %s", describe_ocr(app.state.ocr_provider))

    # Per-tool / per-edge channels (DISCORD_ROUTES) over the default webhook.
    routed = RoutedNotifier(settings.discord_webhook_url, settings.discord_routes)
    app.state.notifier = routed if routed.configured else NullNotificationProvider()

    # Startup cleanup (catches anything missed while container was down) — the
    # kicked-off sweep especially, since a redeploy is exactly when a coupon
    # sits unattended through a round of fixtures.
    cleanup_old_coupons(notifier=app.state.notifier)
    cleanup_kicked_off_legs()

    scheduler = start_scheduler(
        odds_provider=app.state.odds_provider,
        notifier=app.state.notifier,
        odds_client=odds_client,
        cards_client=app.state.cards_client,
        twoup_feed=app.state.twoup_feed,
        hills_source=_warmable(app.state.hills_client),
    )
    app.state.scheduler = scheduler

    diagnostics.record(
        "boot",
        note="startup complete",
        ocr=describe_ocr(app.state.ocr_provider) if hasattr(app.state, "ocr_provider") else None,
        odds=type(app.state.odds_provider).__name__ if hasattr(app.state, "odds_provider") else None,
    )

    yield

    # A clean shutdown is itself evidence: if the boot log has no matching
    # "shutting down", the process was killed rather than redeployed — which is
    # what an OOM or a crash behind a 502 looks like from the outside.
    diagnostics.record("shutdown", note="lifespan exit, scheduler stopping")
    fit_store.save()
    scheduler.shutdown(wait=False)


# The API's contract version. Additive changes keep it; a breaking change
# moves the path to /api/v2/... (docs/api.md, "Versioning"). The deploy's commit
# is appended when Render provides it, so /api/docs names exactly what runs.
API_VERSION = "1.0.0"
_commit = os.environ.get("RENDER_GIT_COMMIT", "")[:8]

API_DESCRIPTION = """Every Puntmore tool as a key-authenticated API.

**Auth** — a browser session (log in on the site), or an API client key sent as
`Authorization: Bearer <key>` (preferred) or `X-API-Key: <key>`. Keys are made
with `python -m app.apikeys create <name> --tools ...` and carry the same
per-tool grants as users. Each tag below is one tool; its routes need that
tool's grant.

**Value** — `GET /api/value` answers "what value is on offer right now, across
every tool" in one row shape (`ValueSelection`).

Read, record, report: nothing here places a bet. Full guide: `docs/api.md` in
the repository.
"""

app = FastAPI(
    title="Puntmore API",
    version=API_VERSION + (f"+{_commit}" if _commit else ""),
    description=API_DESCRIPTION,
    lifespan=lifespan,
    # Served below behind auth instead — the schema is never public.
    openapi_url=None, docs_url=None, redoc_url=None,
)

# Session signing key. A fixed SECRET_KEY in prod keeps sessions alive across
# restarts; a random one (dev default) resets them on every restart.
# security.SESSION_SECRET: the same key fingerprints each session's account
# (security.account_mark), so the two must never differ.
_secret_key = SESSION_SECRET
if not settings.secret_key:
    logger.warning(
        "SECRET_KEY not set — using a random key; sessions reset on restart."
    )

# CORS must allow credentials for the session cookie to round-trip in dev.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(
    SessionMiddleware,
    secret_key=_secret_key,
    same_site="lax",
    # Sets the cookie's Secure flag, i.e. whether the BROWSER will send it over
    # plain HTTP. Independent of the proxy hop: TLS still terminates at Caddy and
    # the cookie still travels http internally, which is fine. Off only when
    # SESSION_COOKIE_INSECURE=1 for local dev over http://localhost.
    https_only=not settings.session_cookie_insecure,
    max_age=30 * 24 * 60 * 60,  # 30 days
)

# Auth router is open (login/logout); /auth/me self-guards.
app.include_router(auth_router.router)
# The Users page's API (/admin/users): a session whose raw grant is "*", never
# a key; the guard is on the router itself (routers/admin.py).
app.include_router(admin_router.router)

# Each data router is gated on its tool. require_tool enforces both a logged-in
# session and the per-user grant (seeing a tool = full use of it). Upload is
# part of the coupon tracker, so it shares the "coupons" grant.
app.include_router(coupons.router, dependencies=[Depends(require_tool("coupons"))])
app.include_router(upload_router, dependencies=[Depends(require_tool("coupons"))])
# Paddy (the old Cards/Corners) is mounted on ENABLE_CARDS. (The AccaBonus
# package and ENABLE_ACCABONUS were removed 5 Nov 2026; docs/decisions.md.)
if settings.enable_cards:
    # The tool is "Paddy" now — corners, cards, goals and saves — so it lives
    # under /paddy. /cards stays as an alias for installed app shells and
    # scripts still pointing there, the same arrangement as /tennis.
    # (The permission and the flag keep the name "cards": renaming them would
    # revoke access for existing accounts and break the Render config.)
    for prefix, listed in (("/paddy", True), ("/cards", False)):
        app.include_router(cards_router.router, prefix=prefix, include_in_schema=listed,
                           tags=["paddy"], dependencies=[Depends(require_tool("cards"))])
        # The local Bookie Bashing script's way in: key-guarded, not session-guarded.
        app.include_router(saves_ingest_router.router, prefix=prefix, include_in_schema=listed,
                           tags=["paddy"])
# Hills — the Paddy tool against William Hill. Same router, its own client
# (app.state.hills_client); no flag: the grant gates it. No saves ingest:
# Bookie Bashing's saves fairs arrive through Paddy's and are shared.
app.include_router(cards_router.make_router("hills_client"), prefix="/hills",
                   tags=["hills"], dependencies=[Depends(require_tool("hills"))])
# Its target match and BB Boost (routers/hills.py), same grant.
app.include_router(hills_router.router, dependencies=[Depends(require_tool("hills"))])
if settings.enable_goalscorers:
    app.include_router(
        goalscorers_router.router, tags=["goalscorers"],
        dependencies=[Depends(require_tool("goalscorers"))],
    )
if settings.enable_pnl:
    app.include_router(pnl_router.router, dependencies=[Depends(require_tool("pnl"))])
# The shop tracker reads and writes only its own rows and calls no vendor API,
# so there is no flag to gate it on — access is per-user via the grant alone.
app.include_router(shop_router.router, dependencies=[Depends(require_tool("shop"))])
# AW 26 — Callum's slips, a page over the stored rows. No vendor API and no
# background work, so no flag: the grant alone gates it, for the page's session
# and for HubAI's API client key alike.
app.include_router(aw26_router.router, dependencies=[Depends(require_tool("aw26"))])
# The 2-Up engine is part of the 365 tool, so it sits behind the same grant as
# the acca boost (`accabonus` — grants keep their old names). Its own flag,
# not ENABLE_ACCABONUS: the acca page can stay hidden while 2-Up runs dry.
if settings.enable_twoup:
    app.include_router(twoup_router.router, dependencies=[Depends(require_tool("accabonus"))])
    # The tracker's ingest: the `ingest` grant on the route, like /paddy/saves-fair.
    app.include_router(twoup_router.ingest_router)
# Finder, Callum's tips board (docs/finder-spec.md). No router-level
# grant: its POSTs take the ingest key (HubAI, the Bet Placer) and its GETs the
# `finder` grant, each on the route itself.
if settings.enable_finder:
    app.include_router(finder_router.router)
# Props, Callum's player props (app/props/): Paddy's boards read again for
# player markets, no odds request of its own. Grant and flag both gate it.
if settings.enable_props:
    app.include_router(props_router.router, dependencies=[Depends(require_tool("props"))])
# Live dogs fair prices (app/dogslive/): relayed from the Hub, in memory. The page's two reads
# take the `dogslive` grant and the Hub's post `ingest`, each on the route itself (the stream's
# guard lets go of its database session before streaming: routers/dogslive.py).
if settings.enable_dogslive:
    app.include_router(dogslive_router.router)
    app.include_router(dogslive_router.ingest_router)

# The cross-tool value feed: `value` grant sees every source, a tool grant its
# own rows (routers/value.py resolves that itself, through user_permissions).
app.include_router(value_router.router)

# /state self-guards with a static API key (machine consumers, no session).
app.include_router(state_router.router, tags=["state"])

# /diagnostics self-guards too (admin session OR the state key).
app.include_router(diagnostics_router.router)


# OpenAPI + Swagger UI, at /api/openapi.json and /api/docs under the asgi mount.
# NEVER public: a session or an API client with any grant. The docs page fetches
# the schema relative to itself, so it works under the /api mount unchanged.
@app.get("/openapi.json", include_in_schema=False,
         dependencies=[Depends(require_any_grant)])
def openapi_schema() -> JSONResponse:
    return JSONResponse(app.openapi())


@app.get("/docs", include_in_schema=False, dependencies=[Depends(require_any_grant)])
def api_docs() -> HTMLResponse:
    return get_swagger_ui_html(openapi_url="openapi.json", title="Puntmore API")


# Every request is timed, and anything that fails or drags is recorded. This is
# the only view into a deploy that has no shell, so it errs toward capturing.
@app.middleware("http")
async def observe_requests(request: Request, call_next):
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        # An exception that escapes the routers reaches here. Record it with the
        # request that caused it and hand the caller a reference, so a screenshot
        # of the error is enough to find the traceback.
        ms = round((time.perf_counter() - started) * 1000, 1)
        ref = diagnostics.record_exception(
            exc,
            method=request.method,
            path=request.url.path,
            user=request.session.get("user") if "session" in request.scope else None,
        )
        diagnostics.record(
            "server_error_timing", ref=ref, path=request.url.path, duration_ms=ms
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "error_id": ref},
        )

    ms = round((time.perf_counter() - started) * 1000, 1)
    # 5xx that a handler produced itself (rather than raising) still matters.
    if response.status_code >= 500:
        diagnostics.record(
            "server_error",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=ms,
            user=request.session.get("user") if "session" in request.scope else None,
        )
    # Render cuts a request off after its own timeout and returns 502 — the app
    # never sees that, so a request creeping up on it is the closest thing to a
    # warning we get. Uploads legitimately take seconds (OCR), hence a threshold
    # rather than an alarm on anything slow.
    elif ms >= SLOW_REQUEST_MS:
        diagnostics.record(
            "slow_request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=ms,
        )
    response.headers["X-Request-Ms"] = str(ms)
    return response


@app.get("/health", include_in_schema=False, response_model=HealthOut, tags=["health"])
def health():
    """Liveness probe.

    Deliberately does NOT touch the database or any vendor API: this answers
    "is the process up", and a slow upstream must not cause the host to kill an
    otherwise healthy container. Unauthenticated by design — it leaks nothing.

    Because it has no dependencies it will answer 200 on a process that cannot
    serve a single real request. Do NOT use it to gate deploys — that is what
    /ready below is for.
    """
    return {"status": "ok"}


@app.get("/ready", include_in_schema=False, response_model=ReadyOut, tags=["health"])
def ready():
    """Readiness probe — gates deploy promotion.

    Exists because a broken deploy once went live with /health green: the app
    was mounted as a sub-application whose lifespan never ran, so it had no
    tables, no users and no providers, and every real request failed while the
    host believed the service was healthy. This checks the things that startup
    is responsible for, so that failure mode cannot pass again.

    Unauthenticated like /health, and says only whether each check passed —
    no schema, no config, no vendor detail.
    """
    checks: dict[str, bool] = {}

    # The lifespan runs create_all + ensure_schema + seed_users. Querying a
    # table it is responsible for proves all three happened against the same
    # database this process actually reads.
    try:
        db = SessionLocal()
        try:
            db.query(User).limit(1).all()
            checks["database"] = True
        finally:
            db.close()
    except Exception:
        logger.exception("Readiness: database check failed")
        checks["database"] = False

    # Providers are assigned by the lifespan; missing means it did not run.
    checks["providers"] = all(
        getattr(app.state, name, None) is not None
        for name in ("odds_provider", "ocr_provider", "notifier")
    )

    ok = all(checks.values())
    # Not a readiness failure — the app runs fine on mocks in dev — but it is
    # reported, because a deployment on mock OCR looks healthy while silently
    # ignoring every uploaded image.
    #
    # The odds entry NAMES the provider rather than saying "live". "live" was
    # actively misleading: a since-removed fallback vendor reported live while
    # unable to price six of the nine coupon types, so a deploy showing every
    # selection blank looked healthy here. `degraded` is the one-word answer to
    # "why is nothing pricing", and `cannot_price` says exactly which coupons
    # are affected. No secrets — a class name and some coupon labels.
    odds_provider = getattr(app.state, "odds_provider", None)
    odds = {
        "provider": type(odds_provider).__name__ if odds_provider else None,
        "source": settings.coupon_odds_source,
        "degraded": isinstance(odds_provider, MockOddsProvider),
    }
    # The last pricing pass, when the live provider ran one. This is the
    # difference between "the feed is down", "the fixtures aren't matching" and
    # "Pinnacle doesn't post this market" — three different problems that all
    # look like a blank tracker.
    last_pass = getattr(odds_provider, "last_pass", None)
    if last_pass:
        odds["last_pass"] = last_pass
    if isinstance(odds_provider, MockOddsProvider):
        odds["cannot_price"] = ["ALL — no odds provider configured"]
    # The 2-Up feed, the same way: named, `degraded` while it cannot price
    # (no OddsPapi client, every request failing, fixtures on but none priced,
    # or an unreadable rescue table), with the reasons in `cannot_price`.
    if settings.enable_twoup:
        feed = getattr(app.state, "twoup_feed", None)
        twoup = (feed.status() if feed is not None else {
            "provider": None, "degraded": True,
            "cannot_price": ["ALL — no OddsPapi client (ODDSPAPI_API_KEY unset)"]})
    else:
        twoup = None
    providers = {
        "ocr": "mock" if isinstance(
            getattr(app.state, "ocr_provider", None), MockOCRProvider
        ) else "live",
        "odds": "mock" if isinstance(odds_provider, MockOddsProvider) else "live",
        "odds_detail": odds,
    }
    if twoup is not None:
        providers["twoup_detail"] = twoup
    # Hills' vendor (hills/vendor.py), the same way: named, and `degraded`
    # with no source or when the last sweep failed and carried no board.
    hills = getattr(app.state, "hills_client", None)
    sweep = getattr(hills, "last_sweep", None) or {}
    providers["hills_detail"] = {
        "provider": getattr(hills, "vendor", None) or None,
        "degraded": hills is None or bool(sweep.get("failed")
                                          and not sweep.get("carried_paddy_prices")),
        "requests_today": getattr(getattr(hills, "_client", None), "requests_today", None),
    }
    # The process's resident size, object and thread counts ride along: the
    # instance was restarting at its memory cap (Oct 2026) and this is the one
    # unauthenticated place the climb can be watched from outside.
    from .diagnostics import process_stats
    return JSONResponse(
        status_code=200 if ok else 503,
        content={
            "status": "ready" if ok else "not ready",
            "checks": checks,
            "providers": providers,
            "process": process_stats(),
        },
    )
