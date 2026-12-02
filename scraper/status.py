"""What the Scraper says about itself, for the Hub and `python -m scraper status`.

  heartbeat     data/heartbeat, the time of the last tick (and an optional
                healthchecks ping every HEALTH_PING_S)
  status.json   per target: state, detail, last load/parse, rows posted, the
                standing alert (standing.py) or null, whether it is held by
                its site's budget (`no_budget`: not held); per
                site: budget spent, loads made for requests (ask.py; not
                in the budget) and cool-off; `memory`: the Scraper's, its
                Playwright driver's and its Chrome's anonymous memory
                (`memory()`). Written every STATUS_EVERY_S.

Nothing here is sent off the box except the healthcheck ping.
"""
import collections
import json
import os

from .sites import SITES

HEALTH_PING_S = 300
STATUS_EVERY_S = 60


class Reporter:
    def __init__(self, settings):
        self.s = settings
        self.next_health = 0.0
        self.next_status = 0.0

    def heartbeat(self, now):
        (self.s.data_dir / "heartbeat").write_text(str(int(now)))
        if self.s.healthcheck_url and now >= self.next_health:
            self.next_health = now + HEALTH_PING_S
            import httpx
            try:
                httpx.get(self.s.healthcheck_url, timeout=10)
            except Exception:
                pass

    def report(self, now, build):
        """Write status.json if due; `build(now)` makes the body."""
        if now < self.next_status:
            return
        self.next_status = now + STATUS_EVERY_S
        body = build(now)
        try:
            (self.s.data_dir / "status.json").write_text(json.dumps(body, indent=1))
        except OSError:
            pass


def target_entry(t, state, detail, last_load, last_parse, rows_posted,
                 next_kickoff=None, near=False, alert=None) -> dict:
    """`alert`: the text of the job's standing alert (standing.py), or None."""
    return {"name": t.name, "site": t.site, "url": t.url, "state": state, "mode": t.mode,
            "detail": detail, "last_load": last_load, "last_parse": last_parse,
            "rows_posted": rows_posted, "next_kickoff": next_kickoff, "near": bool(near),
            "alert": alert, "no_budget": bool(getattr(t, "no_budget", False))}


def site_status(guard, now) -> list[dict]:
    """Budget spent, requested loads (ask.py) and cool-off per site, off the
    guard's SQLite."""
    out = []
    for site in SITES:
        h, d = guard.spent(site, now)
        rh, rd = guard.requested(site, now)
        per_hour, per_day = guard.limit(site)
        c = guard.cooloff(site)
        cooling = bool(c) and guard.cooloff_active(site, now)
        left = (max(0.0, guard.cooloff_hours * 3600 - (now - c["since"])) / 3600) if cooling else None
        out.append({"site": site, "loads_hour": h, "per_hour": per_hour,
                    "loads_day": d, "per_day": per_day,
                    "requested_hour": rh, "requested_day": rd,
                    "cooloff": c["reason"] if cooling else None,
                    "cooloff_left_h": None if left is None else round(left, 2),
                    "needs_resume": bool(cooling and not c["resumed"])})
    return out


def _anon_mb(pid) -> int:
    with open(f"/proc/{pid}/status") as f:
        for line in f:
            if line.startswith("RssAnon:"):
                return int(line.split()[1]) // 1024
    return 0


def memory(pid=None) -> dict | None:
    """The anonymous memory (RssAnon, MB) of this process, of the Playwright
    driver it started and of every Chrome process under that driver: what
    grows when the capture keeps what it should not (capture.py). Read from
    /proc, once a status; None where there is no /proc or no driver. Never
    raises."""
    try:
        me = os.getpid() if pid is None else pid
        kids: dict = {}
        for d in os.listdir("/proc"):
            if not d.isdigit():
                continue
            try:
                with open(f"/proc/{d}/stat") as f:
                    parent = int(f.read().rsplit(")", 1)[1].split()[1])
                kids.setdefault(parent, []).append(int(d))
            except (OSError, ValueError, IndexError):
                continue
        driver = None
        for k in kids.get(me, []):
            try:
                with open(f"/proc/{k}/cmdline", "rb") as f:
                    if b"playwright" in f.read():
                        driver = k
                        break
            except OSError:
                continue
        if driver is None:
            return None
        chrome, procs, todo = 0, 0, list(kids.get(driver, []))
        while todo:
            k = todo.pop()
            todo.extend(kids.get(k, []))
            try:
                chrome += _anon_mb(k)
                procs += 1
            except (OSError, ValueError, IndexError):
                continue
        return {"driver_mb": _anon_mb(driver), "chrome_mb": chrome, "chrome_procs": procs,
                "scraper_mb": _anon_mb(me)}
    except Exception:
        return None


def memory_line(mem) -> str:
    """One line for `python -m scraper status`."""
    if not isinstance(mem, dict):
        return "memory         not reported"
    try:
        gb = lambda mb: f"{mb / 1024:.1f} GB"
        return (f"memory         driver {gb(mem['driver_mb'])}, Chrome {gb(mem['chrome_mb'])} "
                f"({mem['chrome_procs']} processes), Scraper {gb(mem['scraper_mb'])} (RssAnon)")
    except (KeyError, TypeError, ValueError):
        return "memory         not reported"


def capture_said(tabs) -> str:
    """What a job's captures could not do (capture.py): bodies that arrived
    but could not be read, and pages heard through Playwright's response
    event (the fallback, which holds bodies in the driver); '' when neither."""
    try:
        lost = sum(getattr(tab.capture, "lost", 0) for tab in tabs)
        old = sum(1 for tab in tabs if getattr(tab.capture, "mode", "cdp") != "cdp")
    except Exception:
        return ""
    said = []
    if lost:
        said.append(f"{lost} response bod{'ies' if lost != 1 else 'y'} arrived but not read")
    if old:
        said.append(f"capture: Playwright's response event on {old} page{'s' if old != 1 else ''} "
                    "(no CDP session)")
    return "; ".join(said)


def market_tabs_said(tabs) -> str:
    """'market tabs: Corners loaded 2/3, Cards not found 1/3' across a
    target's open match tabs, or '' when none has clicked any."""
    clicked = [tab for tab in tabs if tab.market_tabs]
    if not clicked:
        return ""
    counts = collections.Counter((name, outcome) for tab in clicked
                                 for name, outcome in tab.market_tabs.items())
    return "market tabs: " + ", ".join(f"{name} {outcome} {c}/{len(clicked)}"
                                       for (name, outcome), c in sorted(counts.items()))
