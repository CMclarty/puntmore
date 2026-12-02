"""When each target is due: reload intervals, staleness, jitter, load spacing.

Nothing here loads a page or touches the guard's budget: the runner asks
these questions and the guard still says yes or no to every load.

A target (a job) is active only on its `days` (none = every day), not after
its `until` (the last day it runs), and inside its `window` ("HH:MM-HH:MM",
local time, may wrap midnight, end exclusive); `inactive` says which of these
stops it, and while one does the runner closes its tabs. A window past
midnight belongs to the day it started (`job_day`): a Saturday 20:00-02:00
job runs until 02:00 on Sunday. Its `priority` decides who goes first when a
site's budget is short (`order`).

Jitter is drawn ONCE per load and kept on the tab (`due_at`), never afresh
each tick: drawing it every 15 s tick made a reload fire at the low end
nearly every time.

The kick-off sweep: a target whose rows carry a `kickoff` reports the
nearest future one to the runner; while that is within `near_hours`, its
`near_min` replaces `every_min` (`effective_every`) and, when a site's budget
is short, the nearest kick-off goes first among equal priorities (`order`).
The spec's shape ("every 2-4 h, ~30 min in the last 3 h before kick-off,
nearest first if the budget runs short") is `every_min = 180, near_min = 30`
on the target; nothing here is special to a site.
"""
import random
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from . import behaviour
from .config import WEEKDAYS

# Every number here (the jitters, the gaps, how often a page is recycled or
# its market tabs clicked) is a setting in behaviour.py, read when it is used.


def _x(key) -> float:
    """A number drawn from a range setting, afresh each call."""
    return random.uniform(*behaviour.get(key))


class Pacer:
    """Spacing between page loads: one person opens one page, looks at it, and
    only then opens the next. Nothing is opened in a burst - not at startup,
    not when quiet hours end, not when several tabs go stale together."""

    def __init__(self):
        self.next_load_at: dict[str, float] = {}      # site -> earliest next page load
        self.next_any_load = 0.0                      # ... of any site

    def may_load(self, site, now) -> bool:
        return now >= self.next_load_at.get(site, 0.0) and now >= self.next_any_load

    def spaced(self, site, now):
        self.next_load_at[site] = now + behaviour.get(f"{site}.load_gap_s") * _x("load.site_gap_x")
        self.next_any_load = now + _x("load.any_gap_s")


def recycle_at(now) -> float:
    return now + behaviour.get("recycle.hours") * 3600 * _x("recycle.jitter_x")


def reload_at(last_load, every_min) -> float:
    return last_load + every_min * 60 * _x("reload.jitter_x")


def relist_at(last_load, relist_min) -> float:
    return last_load + relist_min * 60 * _x("relist.jitter_x")


def next_clicks_at(now) -> float:
    """A match page polls only the prices of the market tab on screen, so its
    market tabs are clicked again (in-page clicks, not loads) this often."""
    return now + behaviour.get("click.every_s") * _x("click.every_jitter_x")


def next_open_at(now, open_gap_min) -> float:
    return now + open_gap_min * 60 * _x("open_gap.jitter_x")


def next_fetch_at(now, every_min) -> float:
    """A fetch target with no every_min runs every fetch.default_min."""
    return now + (every_min or behaviour.get("fetch.default_min")) * 60 * _x("reload.jitter_x")


def page_due(t, tab, now, every_min=None) -> bool:
    """A kept-open page wants a load: its timed reload is due, it has gone
    quiet for stale_min, or its page is worn (recycle time, or crashed). The
    timed reload's jitter is drawn once per load and kept on the tab.
    `every_min` is the interval in force (`effective_every`); the target's
    own when not given."""
    every = t.every_min if every_min is None else every_min
    if every and tab.due_at is None:
        tab.due_at = reload_at(tab.last_load, every)
    # A due_at set by other means (a sign-in's own reload, runner._login) is
    # honoured with or without an every_min.
    due = tab.due_at is not None and now >= tab.due_at
    return bool(due or stale(t, tab, now) or tab.worn(now))


def stale(t, tab, now) -> bool:
    return (tab.capture.quiet_for(now) >= t.stale_min * 60
            and now - tab.last_load >= t.stale_min * 60)


def listing_due(t, listing, now) -> bool:
    if listing.due_at is None:
        listing.due_at = relist_at(listing.last_load, t.matches.relist_min)
    return now >= listing.due_at or listing.worn(now)


# --- window and priority ----------------------------------------------------
def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def in_window(window: str | None, now) -> bool:
    """True when `now` (local time) is inside the window; no window = always.
    The start minute is inside, the end minute is not."""
    if not window:
        return True
    start, end = (_minutes(x) for x in window.split("-"))
    d = datetime.fromtimestamp(now)
    m = d.hour * 60 + d.minute
    return start <= m < end if start < end else (m >= start or m < end)


def job_day(window: str | None, now: float) -> date:
    """The day whose run `now` belongs to: the calendar day, except before the
    end of a window that wraps midnight, which is the previous day's run."""
    d = datetime.fromtimestamp(now)
    if window:
        start, end = (_minutes(x) for x in window.split("-"))
        if start > end and d.hour * 60 + d.minute < end:
            return d.date() - timedelta(days=1)
    return d.date()


def inactive(t, now: float) -> str | None:
    """Why the job is not running now: "finished" (its job day is after
    `until`), "not a run day" (its job day is not in `days`), "outside
    window"; None when it is active. Checked in that order."""
    day = job_day(t.window, now)
    if t.until and day > date.fromisoformat(t.until):
        return "finished"
    if t.days and WEEKDAYS[day.weekday()] not in t.days:
        return "not a run day"
    if not in_window(t.window, now):
        return "outside window"
    return None


# --- how far ahead a job reads games ------------------------------------------
def within_h(t) -> float:
    """The hours in force for the job: its own `within_h`, else the main
    setting (behaviour.py's games.within_h); 0 is no limit."""
    return behaviour.get("games.within_h") if t.within_h is None else t.within_h


# --- the kick-off sweep -----------------------------------------------------
def kickoff_ts(value) -> float | None:
    """A row's `kickoff` (ISO 8601, `Z` or an offset; naive = UTC) as unix
    seconds, or None when it is not one."""
    if not isinstance(value, str) or not value:
        return None
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def next_kickoff(rows, now) -> float | None:
    """The nearest kick-off still ahead among the rows, or None."""
    ahead = [k for k in (kickoff_ts(r.get("kickoff")) for r in rows if isinstance(r, dict))
             if k is not None and k >= now]
    return min(ahead) if ahead else None


def near(t, kickoff, now) -> bool:
    """Inside the target's near window: it has a near_min and a kick-off
    within near_hours ahead."""
    return bool(t.near_min and kickoff is not None and 0 <= kickoff - now <= t.near_hours * 3600)


def effective_every(t, kickoff, now):
    """The reload (or fetch) interval in force now: near_min inside the near
    window, else every_min."""
    return t.near_min if near(t, kickoff, now) else t.every_min


def order(targets, wanting: dict, left, kickoff: dict | None = None) -> list:
    """The order targets are ticked in, and so who gets the next load: the
    runner spaces loads, so at most one goes out per tick and the first
    target in this list that wants one gets it.

    `wanting` maps a target's name to when it began wanting a load (earlier =
    more overdue); a target not in it wants nothing now. `left(site)` is the
    loads the site has left this hour. A site whose wanting targets fit in
    what it has left keeps file order. A contended site (more targets want a
    load than it has left) has its targets' places in the list refilled
    highest `priority` first, ties by the nearest kick-off (`kickoff` maps a
    name to its next one; none = last), then by whichever is more overdue,
    then the ones that want nothing; other sites' places do not move."""
    kickoff = kickoff or {}
    by_site = defaultdict(list)
    for t in targets:
        by_site[t.site].append(t)
    queues = {}
    for site, ts in by_site.items():
        want = [t for t in ts if t.name in wanting]
        if len(want) > left(site):
            want.sort(key=lambda t: (-t.priority, kickoff.get(t.name) or float("inf"), wanting[t.name]))
            ts = want + [t for t in ts if t.name not in wanting]
        queues[site] = iter(ts)
    return [next(queues[t.site]) for t in targets]
