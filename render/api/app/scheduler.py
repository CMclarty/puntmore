"""APScheduler setup: 10-min odds refresh + daily 30-day cleanup + the daily
first-goalscorer watchlist that schedules each fixture's pre-kickoff scan +
the 2-Up board's refresh + Hills' slow pre-loads on odds-api.net + the 04:00
sweep of files no row points at."""
import logging
import os
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.events import EVENT_JOB_ERROR

from .cards import health, laddered
from .config import settings
from .diagnostics import trim_memory
from .notifications.routes import notify_rows
from .coupon_images import delete_coupon_image
from .database import SessionLocal
from .models import Coupon, Leg
from .comparison import value_tier
from .goalscorers.service import (
    build_watchlist,
    cleanup_stale_alerts,
    scan_and_store,
)
from .pricing.legs import price_legs
from .time_utils import utcnow

logger = logging.getLogger("uvicorn.error")


def cleanup_old_coupons(db=None, *, cutoff_days: int | None = None, notifier=None) -> int:
    """Delete coupons older than cutoff_days (default `Settings.coupon_cleanup_days`),
    including their image files: a row and its file go together, never one alone.

    Returns the number of coupons deleted.
    """
    if cutoff_days is None:
        cutoff_days = settings.coupon_cleanup_days
    close = False
    if db is None:
        db = SessionLocal()
        close = True

    cutoff = utcnow() - timedelta(days=cutoff_days)
    try:
        old = db.query(Coupon).filter(Coupon.created_at < cutoff).all()
        count = len(old)
        files_removed = 0
        for c in old:
            # One photo of a sheet backs a coupon per market block on it, so the
            # file goes with the LAST row that points at it, not the first.
            if delete_coupon_image(db, c):
                files_removed += 1
            db.delete(c)
            # Flushed per coupon so the next one's reference count sees this
            # deletion — otherwise the last sibling still counts the others and
            # the image is never removed at all.
            db.flush()
        db.commit()
    finally:
        if close:
            db.close()

    if notifier and count:
        notifier.send(
            f":wastebasket: Cleanup: removed {count} coupon(s) older than "
            f"{cutoff_days} days ({files_removed} image file(s) deleted)."
        )
    return count


def cleanup_kicked_off_legs(db=None, *, grace_minutes: int | None = None) -> int:
    """Remove selections whose fixture has kicked off.

    A coupon covers a WINDOW, so a Monday fixture on a Mon–Wed coupon stays
    inside a live window for two more days: the coupon reads "active" and the
    row sits in the list long after the match finished, showing "live" because
    its kickoff is in the past. The window says the coupon is current; only the
    kickoff says whether a fixture is still bettable.

    The grace period exists because a kickoff read off a coupon is a printed
    time, not a feed: it can be a few minutes out, and a price is occasionally
    still worth taking right on the whistle. Past that, the row is history.

    A leg with NO kickoff is never touched — unknown is not the same as past,
    and an unparsed kickoff is usually a row worth correcting by hand.

    Returns the number of legs removed.
    """
    grace = settings.leg_kickoff_grace_minutes if grace_minutes is None else grace_minutes
    close = False
    if db is None:
        db = SessionLocal()
        close = True

    cutoff = utcnow() - timedelta(minutes=grace)
    try:
        stale = (
            db.query(Leg)
            .filter(Leg.kickoff.isnot(None), Leg.kickoff < cutoff)
            .all()
        )
        for leg in stale:
            db.delete(leg)
        db.commit()
    finally:
        if close:
            db.close()

    if stale:
        # Logged, never notified: this runs every 10 minutes and would fire a
        # Discord message after every match day. The interesting event is a
        # value bet appearing, not a finished fixture leaving.
        logger.info(
            "Cleared %d leg(s) more than %d min past kickoff", len(stale), grace,
        )
    return len(stale)


def refresh_all_live_coupons(odds_provider, notifier=None, db=None) -> int:
    """Refresh fair odds for all legs in live coupons.

    Notifies only legs whose value tier is new or changed since the last
    notification (tracked in Leg.notified_tier) — the 10-min loop must not
    re-alert the same value bets every cycle.

    Returns the total number of legs updated.
    """
    close = False
    if db is None:
        db = SessionLocal()
        close = True
    total_updated = 0
    try:
        coupons = db.query(Coupon).filter(Coupon.status == "confirmed").all()
        for coupon in coupons:
            legs = db.query(Leg).filter(Leg.coupon_id == coupon.id).all()
            if not legs:
                continue

            try:
                priced = price_legs(legs, odds_provider)
            except Exception:
                continue

            total_updated += len(priced)
            value_legs = []
            for leg in priced:
                tier = value_tier(leg.value)
                if tier and tier != leg.notified_tier:
                    value_legs.append(leg)
                leg.notified_tier = tier

            db.commit()

            notify_rows(notifier, "coupons", ":moneybag: {n} new/changed value leg(s):", [
                (l.value, f"  {l.match_name} ({l.pick}) — your: {l.odds}, "
                          f"fair: {l.fair_odds:.2f}, value: +{l.value:.1%}")
                for l in value_legs
            ])
    finally:
        if close:
            db.close()
    return total_updated


# Which cards/corners bets have already been alerted, and at what tier.
#
# IN MEMORY, unlike the coupon path's Leg.notified_tier. Cards rows are computed
# per sweep and never stored — there is no row to hang a flag off — and they are
# short-lived by nature: a bet exists only inside its fixture's pre-kickoff
# window and is gone once the match starts. A restart re-alerts each live bet
# once, which is the honest trade for not adding a table whose rows would all be
# stale within four hours.
_cards_notified: dict[tuple, str] = {}
# The last cards sweep's failure, if the latest one failed (for diagnostics).
LAST_CARDS_ERROR: dict = {}


def _cards_key(row) -> tuple:
    return (row.event_id, row.market_key, row.line, row.side)


# The per-team "N or more" markets (cards/saves.py, cards/fouls.py, cards/sot.py).
_PER_TEAM = ("keeper_saves_", "team_fouls_", "team_sot_")


def _one_saves_alert_per_keeper(rows: list) -> list:
    """At most one goalkeeper-saves alert per keeper per game per sweep: his
    best edge (cards/saves.py). Paddy prices every N from 1 to 12, so one
    keeper can carry half a dozen value lines at once. The rest are still
    marked notified by the caller, so they do not alert on a later sweep.
    Team fouls (cards/fouls.py, N = 8..16) the same: one per team per game
    (the builder's call, 2 Dec 2026); and team shots on target (cards/sot.py,
    N = 3..15; the builder's call, 10 Dec 2026)."""
    best: dict = {}
    for r in rows:
        if r.market_key.startswith(_PER_TEAM):
            key = (r.event_id, r.market_key)
            if key not in best or r.edge > best[key].edge:
                best[key] = r
    return [r for r in rows if not r.market_key.startswith(_PER_TEAM)
            or best[(r.event_id, r.market_key)] is r]


def sweep_cards(cards_client, notifier=None) -> int:
    """One cards/corners sweep: fetch, value, alert on new value. Returns rows.

    Runs on a 2-MINUTE tick, but that is not the same as calling every fixture
    every two minutes. The client tiers each fixture by time to kickoff (via
    the odds cache's per-read TTL), so a tick only spends credits on fixtures
    inside the fast window; the rest are served from cache. The cost dial is the
    WINDOW, not this interval — see cards/client.py.

    Alerts are deduped by value tier, the same rule the coupon refresh follows:
    a bet is announced when its tier appears or changes, never once per tick.
    Without that a live value bet would fire every two minutes for four hours.
    """
    if cards_client is None:
        return 0
    try:
        from .cards.feed import price_events      # one pricing entry point
        events = cards_client.get_events()
        # Price ONCE, down to history's floor (every line the board prices is
        # kept, cards/history.py); the alerts and their dedupe see only the
        # lines at or above the alert floor.
        from .cards import history
        priced = price_events(events, history.FLOOR, sweep=True)
        rows = [r for r in priced if r.edge >= settings.cards_min_edge]
        from .cards import fit_store
        fit_store.save()                          # the fits, kept across a restart
    except Exception as exc:
        # Logged with the cause: a silent failure here is what made the old
        # cards client look like a market with no value in it. Kept for
        # /paddy/diagnostics too, which otherwise shows only an empty pricing.
        logger.exception("Cards sweep failed")
        LAST_CARDS_ERROR.update(at=utcnow().isoformat(), error=repr(exc)[:500])
        health.record(None, 0, error=True)
        return 0
    LAST_CARDS_ERROR.clear()
    health.record(laddered.LAST_RUN, len(rows))

    # Measure the counts model against the ladders just fitted (a few per
    # tick). Never allowed to break the sweep.
    try:
        from .cards import shadow_store
        db = SessionLocal()
        try:
            shadow_store.flush(db)
        finally:
            db.close()
    except Exception:
        logger.exception("Ladder shadow measurement failed")

    # Keep the board (cards/history.py): AW 26 values a slip read late at the
    # fair it was struck at. Never allowed to break the sweep.
    try:
        db = SessionLocal()
        try:
            history.record(db, priced, utcnow())
        finally:
            db.close()
    except Exception:
        logger.exception("Keeping Paddy's board failed")

    fresh = []
    seen = set()
    for row in rows:
        key = _cards_key(row)
        seen.add(key)
        tier = value_tier(row.edge)
        if tier and _cards_notified.get(key) != tier:
            fresh.append(row)
        if tier:
            _cards_notified[key] = tier
        else:
            _cards_notified.pop(key, None)

    # Forget bets that have dropped off the sweep entirely (their fixture kicked
    # off, or the market came down). Without this the dict is a slow leak keyed
    # by every bet the process has ever seen — the same shape of bug the caches
    # had before ttl_cache.py.
    for key in [k for k in _cards_notified if k not in seen]:
        del _cards_notified[key]

    fresh = _one_saves_alert_per_keeper(fresh)

    # Alerts stay off until the feed has been proven against real prices —
    # a value tool that alerts before anyone has checked it trains trust it has
    # not earned. The sweep still runs, and the rows are still on the screen.
    if fresh and settings.cards_discord_alerts:
        from .cards.feed import describe
        notify_rows(notifier, "paddy", ":triangular_flag_on_post: Paddy — {n} new/changed value bet(s):", [
            (r.edge, f"  {r.home_team} v {r.away_team} — {describe(r)} "
                     f"@ {r.paddy_odds}, fair {r.fair_odds:.2f}, +{r.edge:.1%}")
            for r in fresh
        ])
    return len(rows)


def _goalscorer_sport_keys() -> list[str]:
    return [k.strip() for k in settings.goalscorer_sport_keys.split(",") if k.strip()]


def run_goalscorer_scan(client, ref: dict, *, inplay: bool, notifier=None) -> int:
    """Scan one fixture for first-goalscorer value and store/alert. Own DB session."""
    db = SessionLocal()
    try:
        stored = scan_and_store(
            client, ref, db, notifier,
            min_edge=settings.goalscorer_min_edge,
            name_match_floor=settings.goalscorer_name_match_floor,
            inplay=inplay,
        )
        return len(stored)
    finally:
        db.close()


def build_goalscorer_watchlist(scheduler, client, notifier=None) -> int:
    """Build the day's major-fixture watchlist and schedule each fixture's scan.

    Runs daily and at startup. For each fixture: a one-off scan at
    kickoff − lead_minutes (clamped to "soon" if that moment has passed), and —
    when the in-play interval is enabled — a recurring scan from kickoff for the
    in-play window. Also clears alert rows for fixtures long past.
    """
    db = SessionLocal()
    try:
        cleanup_stale_alerts(db)
    finally:
        db.close()

    if client is None:
        return 0

    watch = build_watchlist(client, _goalscorer_sport_keys())
    now = datetime.now(timezone.utc)
    lead = timedelta(minutes=settings.goalscorer_lead_minutes)
    interval = settings.goalscorer_inplay_interval
    window = timedelta(minutes=settings.goalscorer_inplay_window)

    for ref in watch:
        kickoff = ref["kickoff"]
        scan_at = max(now + timedelta(seconds=30), kickoff - lead)
        scheduler.add_job(
            run_goalscorer_scan,
            trigger="date",
            run_date=scan_at,
            id=f"gs_pre_{ref['event_id']}",
            replace_existing=True,
            kwargs={"client": client, "ref": ref, "inplay": False, "notifier": notifier},
        )
        if interval > 0:
            scheduler.add_job(
                run_goalscorer_scan,
                trigger="interval",
                minutes=interval,
                start_date=kickoff,
                end_date=kickoff + window,
                id=f"gs_live_{ref['event_id']}",
                replace_existing=True,
                kwargs={"client": client, "ref": ref, "inplay": True, "notifier": notifier},
            )

    logger.info("Goalscorer watchlist: scheduled %d fixture(s)", len(watch))
    return len(watch)


def paddy_health(notifier=None) -> list[str]:
    """The Paddy lines under the morning post (cards/health.py): the day's
    sweeps, the team split's disagreements and whether the scraper fed
    anything. Never allowed to break the daily job."""
    try:
        from .cards import most, saves
        lines = health.report(saves=len(saves.STORE), keeper=len(saves.PADDY_STORE),
                              most=len(most.STORE))
        # The instance has 512 MB and has been restarted for memory before:
        # the resident size belongs in the morning post, not only in diagnostics.
        from .diagnostics import rss_mb
        rss = rss_mb()
        if rss is not None:
            from .diagnostics import process_stats
            ps = process_stats()
            lines.append(f"Server: {rss:.0f} MB resident · {ps['objects'] // 1000}k objects · "
                         f"{ps['threads']} threads")
    except Exception:
        logger.exception("Paddy health report failed")
        return []
    logger.info("paddy health: %s", " | ".join(lines))
    notify_rows(notifier, "aw26", "**Paddy health**", [(None, line) for line in lines])
    return lines


def refresh_twoup(feed) -> None:
    """Price the 2-Up board the feed serves (TwoUpFeed.refresh). A fetch
    failure is already the feed's to report (stale, degraded); anything that
    escapes is logged here rather than alerted every `twoup_feed_ttl`."""
    try:
        feed.refresh()
    except Exception:
        logger.exception("2up refresh failed")


def warm_hills(source) -> dict | None:
    """One slow pre-load of Hills' board (OddsApiNetHillsSource.warm), so the
    page opens warm. Logged, never raised: a vendor outage is the source's to
    report (`last_sweep.errors`), not a Discord alert every 10 minutes."""
    try:
        got = source.warm()
    except Exception:
        logger.exception("Hills warm failed")
        return None
    if got.get("skipped"):
        logger.info("hills warm: skipped (%s)", got["skipped"])
    return got


def expire_finder() -> int:
    """Tips on Finder past kick-off (or the tip's own expiry) → `expired`, on
    Render's clock: every minute, so a row leaves the feed on time."""
    from .finder import rows
    db = SessionLocal()
    try:
        return rows.expire(db, datetime.now(timezone.utc))
    except Exception:
        logger.exception("finder expiry failed")
        return 0
    finally:
        db.close()


def sweep_orphan_files() -> int:
    """The upload folder's daily sweep (orphan_files.py): files no row points at."""
    from . import orphan_files
    db = SessionLocal()
    try:
        return orphan_files.sweep(db)
    except Exception:
        logger.exception("orphan files sweep failed")
        return 0
    finally:
        db.close()


def sweep_finder() -> int:
    """Tips on Finder older than 30 days are deleted (docs/finder-spec.md)."""
    from .finder import rows
    db = SessionLocal()
    try:
        n = rows.sweep(db, datetime.now(timezone.utc))
        if n:
            logger.info("finder sweep: %d row(s) older than 30 days deleted", n)
        return n
    except Exception:
        logger.exception("finder sweep failed")
        return 0
    finally:
        db.close()


def start_scheduler(
    odds_provider, notifier=None, odds_client=None, cards_client=None,
    twoup_feed=None, hills_source=None,
) -> BackgroundScheduler:
    """Create, configure, and start the background scheduler."""
    scheduler = BackgroundScheduler()

    scheduler.add_job(
        cleanup_old_coupons,
        trigger="interval",
        hours=24,
        id="daily_cleanup",
        replace_existing=True,
        kwargs={"notifier": notifier},
    )

    # Same 10-minute cadence as the refresh: a row is stale the moment its
    # fixture kicks off, and the refresh is what would otherwise keep pricing
    # (and alerting on) a match that has already been played.
    scheduler.add_job(
        cleanup_kicked_off_legs,
        trigger="interval",
        minutes=10,
        id="kicked_off_cleanup",
        replace_existing=True,
    )

    scheduler.add_job(
        refresh_all_live_coupons,
        trigger="interval",
        minutes=10,
        id="odds_refresh",
        replace_existing=True,
        kwargs={"odds_provider": odds_provider, "notifier": notifier},
    )

    # Cards/corners: a 2-minute tick (OddsPapi's tightest gear), but only
    # fixtures inside the fast window actually cost a call — the client tiers
    # them by time to kickoff. Gated on the client existing, so no
    # ODDSPAPI_API_KEY means no job rather than one that wakes to do nothing.
    if settings.enable_cards and cards_client is not None:
        scheduler.add_job(
            sweep_cards,
            trigger="interval",
            # OddsPapi's tightest gear is 2 minutes, so tick that often; its
            # cache decides what is actually fetched.
            minutes=2,
            id="cards_sweep",
            replace_existing=True,
            # Skip a tick rather than queue it if a sweep overruns — a backlog
            # of sweeps would spend the daily budget catching up on prices that
            # are already stale.
            coalesce=True,
            max_instances=1,
            kwargs={
                "cards_client": cards_client,
                "notifier": notifier,
            },
        )

    # The 2-Up board: refreshed on a schedule, never on a request, and once
    # now so a restart is serving again within one pass.
    if settings.enable_twoup and twoup_feed is not None:
        scheduler.add_job(
            refresh_twoup,
            trigger="interval",
            seconds=settings.twoup_feed_ttl,
            id="twoup_refresh",
            replace_existing=True,
            next_run_time=datetime.now(),
            # A pass that overruns skips the next tick rather than queueing it.
            coalesce=True,
            max_instances=1,
            kwargs={"feed": twoup_feed},
        )

    # Hills: a warmish board (Callum, 11 Nov 2026), slow pre-loads with nobody
    # on the page. Only a source that can warm (odds-api.net's; main.py passes
    # no other); `oddsapinet_warm_every_min = 0` turns it off.
    if (hills_source is not None and callable(getattr(hills_source, "warm", None))
            and settings.oddsapinet_warm_every_min > 0):
        scheduler.add_job(
            warm_hills,
            trigger="interval",
            minutes=settings.oddsapinet_warm_every_min,
            id="hills_warm",
            replace_existing=True,
            # The first pre-load soon after boot, so a deploy does not leave
            # the page cold for a whole interval.
            next_run_time=datetime.now() + timedelta(seconds=20),
            # A slow pass skips the next tick rather than queueing it.
            coalesce=True,
            max_instances=1,
            kwargs={"source": hills_source},
        )

    # Finder: expiry on Render's own clock, every minute; the 30-day sweep daily.
    if settings.enable_finder:
        scheduler.add_job(expire_finder, trigger="interval", minutes=1, id="finder_expire",
                          replace_existing=True, coalesce=True, max_instances=1)
        scheduler.add_job(sweep_finder, trigger="interval", hours=24, id="finder_sweep",
                          replace_existing=True, coalesce=True, max_instances=1)

    # The upload folder: files no row points at go at 04:00 London, when
    # Callum is never uploading (Callum, 10 Nov 2026; orphan_files.py).
    scheduler.add_job(
        sweep_orphan_files,
        trigger="cron",
        hour=4,
        minute=0,
        timezone="Europe/London",
        id="orphan_files",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )

    # Hand freed heap back to the OS between sweeps (diagnostics.trim_memory):
    # the 512 MB instance was climbing to its cap and restarting (Oct 2026).
    scheduler.add_job(
        trim_memory,
        trigger="interval",
        minutes=5,
        id="memory_trim",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )

    # First-goalscorer pipeline: rebuild the watchlist daily, and once now so a
    # restart re-populates today's per-fixture scans instead of waiting a day.
    if settings.enable_goalscorers and odds_client is not None:
        scheduler.add_job(
            build_goalscorer_watchlist,
            trigger="interval",
            hours=24,
            id="goalscorer_watchlist",
            replace_existing=True,
            next_run_time=utcnow(),
            kwargs={"scheduler": scheduler, "client": odds_client, "notifier": notifier},
        )

    # The Paddy health post, each morning (London). 08:47 rather than on the
    # hour — scheduled work bunches at :00. (It rode on AW 26's daily job,
    # and kept its time and Discord route when AW 26 was retired.)
    scheduler.add_job(
        paddy_health,
        trigger="cron",
        hour=8,
        minute=47,
        timezone="Europe/London",
        id="paddy_health",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        kwargs={"notifier": notifier},
    )

    if notifier:
        def _on_job_error(event):
            notifier.send(
                f":rotating_light: Scheduler job `{event.job_id}` failed: "
                f"{event.exception!r}"
            )
        scheduler.add_listener(_on_job_error, EVENT_JOB_ERROR)

    scheduler.start()
    return scheduler
