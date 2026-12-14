"""Passive capture of what a kept-open page receives.

The page's own scripts fetch and push prices; this listens. Every JSON/text
response and websocket frame goes to:

  recent   a short in-memory ring, always on, whatever the disk does. This is
           what parsers read. Capped by count and by bytes (RING_BYTES).
  pinned   the payloads that arrived just after `mark()` (a market-tab
           click), kept apart so the market list a click brought in is still
           there after the ring has rolled over.
  first    the tab's first payload whose url matches `keep_first` (the site's
           `sites.Site.keep_first`: Paddy's arrival event-page), kept for the
           life of the tab, labelled "first": it names markets (the saves)
           that no click brings in again while their prices are still polled.
           One payload, at most PIN_BYTES; a later match never replaces it.
  clicked  for each mark label (a market tab clicked: "tab:Shots"), its
           market list (a payload matching `keep_first`: the event-page that
           names the tab's markets) and, for each market set, the newest
           payload matching `price_poll` (the page's price poll; a set is the
           marketIds a poll names), of those that arrived within PIN_WINDOW_S
           of that label's mark; kept for the life of the tab (14 Dec 2026).
           A market list is replaced only by one whose events include the
           held one's and that names at least as many markets (a stray or
           partial one never takes the names away); a poll only by a newer
           one of the same set (so a cycle's other calls never push the
           Shots poll out). The polls are at most CLICKED_BYTES a tab: the
           oldest poll of the label holding the most goes first, a label's
           only poll only when every label is down to one. A market list is
           never dropped for that cap (Paddy sends it once): lists are
           bounded on their own, one a label, each at most PIN_BYTES; at
           most CLICKED_POLLS sets a label and CLICKED_LABELS labels.
           Paddy's page fetches a tab's market list on the first click on it
           only and polls only the tab on screen, so Shots' markets are named
           by one payload and priced only by the polls while Shots is on
           screen; at Paddy's ~1 MB every 5 s the ring held them about a
           minute and the pins not much longer (seen on one game, Hull v
           Tottenham, 14 Dec 2026). A payload keeps the time it arrived, so
           a price read from it is as old as it is. Nothing is kept for a tab
           no mark was made on (a watch page).
  disk     data/samples/<run>/<tab>/, so parsers can be written from real
           payloads. Each TAB has its own budget (bytes and files) inside the
           run's ceiling, so the first busy tab cannot starve the rest: every
           tab keeps its first distinct payloads. A repeat of the same URL with
           the same size is not written again (a polled price feed repeats
           every few seconds), and third-party hosts (consent banners, stats
           widgets) are not written at all. The main document's HTML is kept
           once per tab, so how the page draws its tabs can be read afterwards.

`last_activity` is what decides whether a tab has gone stale: a kept-open
page that has stopped receiving anything is reloaded - once, and only then.
A refusal or an error is not activity.

The sign-in's own response (login.py) is never kept, in the ring or on disk:
a site's answer to a login may repeat what was typed. It is known by its
request, a POST naming one of the forms' password fields as a field (login.
names_a_password: `password=` in a form body, or "password" quoted, but not
`forgot_password=`); one whose post data cannot be read is dropped too. The
post data is only searched, never kept. A 403/429 to it still counts as a
refusal.

`refusals` records every 403/429 the page's OWN requests get (on the site's
hosts - a third-party widget's 403 says nothing about us). A kept-open page
makes no page loads, so a block shows up here first, not as a load failing.

How it listens (2 Dec 2026): HTTP through a CDP session of the page's own
(`Network` events, each body read once with `Network.getResponseBody`), not
Playwright's `page.on("response")`. Playwright's driver keeps the newest
10,000 Response objects of a connection alive, and a Response whose body was
read keeps that body with it; at Paddy's ~0.5 MB polls the driver grew to
~5 GB and stayed there. A CDP event is passed through the driver and
forgotten. What this session does not see: a page's dedicated and service
workers and its cross-site iframes (other renderers), which Playwright
reported. A response is judged at its headers, as Playwright's event did
(a refusal counted, the sign-in's own response dropped, a main document
counted), and read once all of it has arrived. A POST whose post data cannot
be had is taken for a sign-in and dropped. A body Chrome no longer holds when
it is asked for (pushed out of the session's buffer, too big for it, gone
with a navigation) is counted in `lost`, shown in the job's status, and is
still activity. Websocket frames still come through Playwright (`page.on
("websocket")`): frames are events, nothing is kept. Where a CDP session
cannot be opened, Playwright's response event is used, as before (`mode`),
and the job's log and status say so.
"""
import base64
import collections
import itertools
import json
import pathlib
import re
import time

from . import login
from .config import host_allowed

_TEXTUAL = re.compile(r"json|text/plain|javascript|graphql", re.I)
_MIN_BYTES = 200          # skip beacons and empty acks
_MAX_FILE = 2 * 1024 * 1024
PIN_WINDOW_S = 20         # how long after mark() a payload is pinned
RING_BYTES = 12 * 1024 * 1024   # the ring and the pins are capped by size as well
PIN_BYTES = 6 * 1024 * 1024     # as count: Paddy's price polls are ~300 KB each
CLICKED_POLLS = 4               # market sets `clicked` keeps a poll of, per mark label
CLICKED_BYTES = PIN_BYTES       # the polls `clicked` holds on one tab (its market lists apart)
_MARKET_ID = re.compile(r'"marketId"\s*:\s*"([^"]*)"')
CLICKED_LABELS = 8              # mark labels `clicked` keeps (a job's market tabs, Popular)


def _signs_in(req) -> bool:
    if getattr(req, "method", "GET") != "POST":
        return False
    try:
        data = req.post_data or ""
    except Exception:
        return True                                  # unreadable: not kept
    return login.names_a_password(data)


# Our CDP session's own body buffer in each renderer (Network.enable). Chrome
# fills it to the cap on a busy page whatever is read, so it costs this much
# per page; a body is read as soon as it has arrived, so it only has to hold
# the newest few (Chrome's default is larger; each session keeps its own).
CDP_BUFFER_BYTES = 16 * 1024 * 1024
CDP_RESOURCE_BYTES = 8 * 1024 * 1024           # a bigger body cannot be read (PIN_BYTES is 6 MB)
_MAX_PENDING = 4000                            # requests in flight remembered per page


class BodyLost(Exception):
    """A response arrived but Chrome no longer holds its body: pushed out of
    the session's buffer, over `CDP_RESOURCE_BYTES`, or gone with a
    navigation. Counted (`Capture.lost`), and still activity."""


class _Req:
    """What `_on_response` asks of a request: method, post data, kind. The
    post data is read only when asked for (a POST's), and only searched. A
    request whose post data cannot be had raises, as Playwright's does for
    one it cannot decode, and `_signs_in` drops its response: a POST that
    came with none (`hasPostData` unset, no `postData`), and a request whose
    `requestWillBeSent` was never seen (`known` False)."""

    def __init__(self, session, rid, req: dict, rtype: str | None, known: bool = True):
        self._session, self._rid, self._known = session, rid, known
        self.method = req.get("method", "GET") if known else "POST"
        self._data = req.get("postData")
        self._entries = req.get("postDataEntries")
        self._has = req.get("hasPostData", False)
        self.resource_type = (rtype or "other").lower()

    @property
    def post_data(self):
        if not self._known:
            raise LookupError("the request was not seen")
        if self._data is not None:
            return self._data
        if self._entries:                            # raises on bytes that are not UTF-8, as Playwright's
            return b"".join(base64.b64decode(e.get("bytes", "")) for e in self._entries).decode()
        if self._has:
            return self._session.send("Network.getRequestPostData",
                                      {"requestId": self._rid})["postData"]
        if self.method == "POST":
            raise LookupError("a POST with no post data given")
        return None


class _Frame:
    """`resp.frame` for `_on_response`: only `frame == frame.page.main_frame`
    is asked of it."""

    def __init__(self, main: bool):
        self.page = self
        self.main_frame = self if main else None


class _Resp:
    """A response as `_on_response` reads it (Playwright's Response's names);
    its body is fetched from Chrome when asked for, once it has arrived."""

    def __init__(self, session, rid, req: _Req, resp: dict, main: bool):
        self._session, self._rid = session, rid
        self.request = req
        self.url = resp.get("url", "")
        self.status = resp.get("status", 0)
        self.headers = {k.lower(): v for k, v in (resp.get("headers") or {}).items()}
        self.frame = _Frame(main)

    def body(self) -> bytes:
        try:
            got = self._session.send("Network.getResponseBody", {"requestId": self._rid})
        except Exception as exc:
            raise BodyLost(str(exc)) from exc
        raw = got.get("body", "")
        return base64.b64decode(raw) if got.get("base64Encoded") else raw.encode("utf-8")

    def text(self) -> str:
        return self.body().decode()                  # strict, as Playwright's text()


class _Network:
    """A page's HTTP, from a CDP session of its own. Each response goes to
    `cap._headers` when its headers arrive (refusals, the sign-in check, main
    documents: as Playwright's response event did) and, if it is to be read,
    to `cap._body` once all of it has arrived; a load that fails after its
    headers reads nothing. The driver passes the events through and keeps
    nothing; the session ends with the page. Nothing here raises into
    Playwright: an event that fails is counted (`cap.event_errors`) and the
    first is said."""

    def __init__(self, page, cap):
        self.cap = cap
        self.session = s = page.context.new_cdp_session(page)
        self.reqs: dict = {}                         # requestId -> _Req
        self.resps: dict = {}                        # requestId -> (_Resp, main document)
        try:
            self.main = s.send("Page.getFrameTree")["frameTree"]["frame"]["id"]
            s.on("Network.requestWillBeSent", self._guard(self._sent))
            s.on("Network.responseReceived", self._guard(self._received))
            s.on("Network.loadingFinished", self._guard(lambda e: self._done(e, True)))
            s.on("Network.loadingFailed", self._guard(lambda e: self._done(e, False)))
            s.send("Network.enable", {"maxTotalBufferSize": CDP_BUFFER_BYTES,
                                      "maxResourceBufferSize": CDP_RESOURCE_BYTES})
        except Exception:
            try:
                s.detach()
            except Exception:
                pass
            raise

    def _guard(self, fn):
        def run(e):
            try:
                fn(e)
            except Exception as exc:
                self.cap.event_errors += 1
                if self.cap.event_errors == 1:
                    print(f"capture: a CDP event failed ({exc.__class__.__name__}: {exc}); "
                          "counted from now on, said once", flush=True)
        return run

    def _resp(self, rid, resp, frame_id):
        req = self.reqs.get(rid) or _Req(self.session, rid, {}, None, known=False)
        return _Resp(self.session, rid, req, resp or {}, frame_id == self.main)

    def _sent(self, e):
        rid = e.get("requestId")
        if e.get("redirectResponse") and rid in self.reqs:   # a 3xx, as Playwright reports it
            self.cap._headers(self._resp(rid, e["redirectResponse"], e.get("frameId")))
        self.resps.pop(rid, None)
        if e.get("type") == "Preflight":             # Playwright reports none
            self.reqs.pop(rid, None)
            return
        self.reqs[rid] = _Req(self.session, rid, e.get("request") or {}, e.get("type"))
        while len(self.reqs) > _MAX_PENDING:         # never finished: forget the oldest
            old = next(iter(self.reqs))
            self.reqs.pop(old)
            self.resps.pop(old, None)

    def _received(self, e):
        rid = e.get("requestId")
        if rid not in self.reqs:                     # a preflight, or forgotten
            return
        resp = self._resp(rid, e.get("response"), e.get("frameId"))
        read = self.cap._headers(resp)
        if read is not None:
            self.resps[rid] = (resp, read)

    def _done(self, e, finished):
        rid = e.get("requestId")
        got = self.resps.pop(rid, None)
        self.reqs.pop(rid, None)
        if got is not None and finished:
            self.cap._body(*got)


def _list_shape(text: str):
    """(the event ids, the market ids) a market list names, in Paddy's
    event-page shape; None when it is not that (capture.py `clicked`)."""
    try:
        att = json.loads(text).get("attachments")
        return frozenset(att["events"]), frozenset(att["markets"])
    except (ValueError, AttributeError, KeyError, TypeError):
        return None


class DiskBudget:
    """The run's ceiling on sample bytes, shared by every tab, plus what each
    tab may use of it."""

    def __init__(self, mb: float, tab_mb: float = 8.0, tab_files: int = 400):
        self.left = int(mb * 1024 * 1024)
        self.tab_bytes = int(tab_mb * 1024 * 1024)
        self.tab_files = tab_files

    def take(self, n: int) -> bool:
        if n > self.left:
            return False
        self.left -= n
        return True


class Capture:
    def __init__(self, page, outdir: pathlib.Path, budget: DiskBudget, ring: int = 200,
                 keep_first: str | None = None, price_poll: str | None = None):
        self.outdir = outdir
        self.budget = budget
        self.recent = collections.deque(maxlen=ring)    # (ts, kind, url, text)
        self.pinned = collections.deque(maxlen=80)      # (ts, kind, url, text, label)
        self.first: list = []                           # [(ts, kind, url, text, "first")], 0 or 1
        self._keep_first = re.compile(keep_first) if keep_first else None
        # label -> {"names": row | None, "polls": deque of rows}; rows as `pinned`'s
        self._clicked: dict[str, dict] = {}
        self._price_poll = re.compile(price_poll) if price_poll else None
        self.last_activity = time.time()
        self.status = None                              # last main-document status
        self.documents = 0                              # main-document responses seen
        self.refusals = collections.deque(maxlen=50)    # (ts, status, url)
        self._n = itertools.count()
        self._seen: set = set()                         # (url, bytes) already on disk
        self._tab_bytes = 0
        self._tab_files = 0
        self._mark = (0.0, None)                        # (ts, label)
        self._kept_html = False
        self.lost = 0                                   # bodies that arrived but could not be read
        self.event_errors = 0                           # CDP events that failed (_Network)
        self.mode, self.fallback_why = "cdp", None      # how it listens (attach)
        outdir.mkdir(parents=True, exist_ok=True)
        self.attach(page)

    def attach(self, page):
        """Listen to `page` - the tab's first page, or the fresh one that
        replaces it (`recycle.hours`, behaviour.py). The ring, pins and disk
        record carry over: they are the tab's, not the page's. HTTP through
        the page's own CDP session (`_Network`), websocket frames through
        Playwright. Where no session can be had, Playwright's response event
        (`mode` "playwright", `fallback_why` the reason; the runner says it)."""
        try:
            self._net = _Network(page, self)
            self.mode, self.fallback_why = "cdp", None
        except Exception as exc:                     # not Chromium, or the page went
            self.mode, self.fallback_why = "playwright", exc.__class__.__name__
            print(f"capture: no CDP session ({self.fallback_why}); "
                  "Playwright's response event instead", flush=True)
            page.on("response", self._on_response)
        page.on("websocket", self._on_ws)

    # --- disk ---------------------------------------------------------------
    def _write(self, kind, url, data: bytes, ts, suffix="txt") -> bool:
        if not host_allowed(url):
            return False
        key = (url, len(data))
        if key in self._seen:
            return False
        if (self._tab_files >= self.budget.tab_files
                or self._tab_bytes + len(data) > self.budget.tab_bytes
                or not self.budget.take(len(data))):
            return False
        if len(self._seen) < 20_000:
            self._seen.add(key)
        self._tab_bytes += len(data)
        self._tab_files += 1
        n = next(self._n)
        (self.outdir / f"{n:05d}-{kind}.{suffix}").write_bytes(data)
        row = {"n": n, "kind": kind, "url": url, "ts": ts, "bytes": len(data)}
        if self._mark[1] and ts - self._mark[0] <= PIN_WINDOW_S:
            row["after"] = self._mark[1]
        with (self.outdir / "index.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")
        return True

    def mark(self, label: str):
        """Something is about to happen on the page (a market-tab click):
        what arrives in the next PIN_WINDOW_S is pinned and labelled, in
        memory and in index.jsonl."""
        self._mark = (time.time(), label)
        with (self.outdir / "index.jsonl").open("a") as f:
            f.write(json.dumps({"mark": label, "ts": self._mark[0]}) + "\n")

    @property
    def clicked(self) -> list[tuple]:
        """What the clicks on each market tab brought and the tab keeps
        (above): its market list and its price polls, oldest first."""
        return sorted(self._held_rows(), key=lambda r: r[0])

    def _held_rows(self) -> list[tuple]:
        rows = []
        for held in self._clicked.values():
            rows.extend(([held["names"]] if held["names"] else []) + list(held["polls"].values()))
        return rows

    def has_market_list(self, label: str) -> bool | None:
        """Whether a market list is kept for that mark label (runner.py says
        a click round that leaves a market tab without one); None when the
        site keeps none (no `keep_first`)."""
        if not self._keep_first:
            return None
        held = self._clicked.get(label)
        return bool(held and held["names"])

    def _hold(self, row):
        """Keep a marked payload in `clicked` when it is a market list or a
        price poll, and no larger than PIN_BYTES (above)."""
        _ts, _kind, url, text, label = row
        if len(text) > PIN_BYTES:
            return
        names = bool(self._keep_first and self._keep_first.search(url or ""))
        poll = bool(self._price_poll and self._price_poll.search(url or ""))
        if not (names or poll):
            return
        held = self._clicked.pop(label, None) or {
            "names": None, "shape": None, "polls": collections.OrderedDict()}
        self._clicked[label] = held                 # the newest label last
        while len(self._clicked) > CLICKED_LABELS:
            self._clicked.pop(next(iter(self._clicked)))
        if names:
            shape = _list_shape(text)
            old = held["shape"]
            if held["names"] is None or (shape is not None and (
                    old is None or (shape[0] >= old[0] and len(shape[1]) >= len(old[1])))):
                held["names"], held["shape"] = row, shape
        else:
            key = frozenset(_MARKET_ID.findall(text))
            held["polls"].pop(key, None)
            held["polls"][key] = row                # the newest set last
            while len(held["polls"]) > CLICKED_POLLS:
                held["polls"].popitem(last=False)
        self._trim_clicked()

    def _trim_clicked(self):
        """Hold at most CLICKED_BYTES of polls. Market lists sit outside the
        cap and are never dropped for it (Paddy sends a tab's list once; one
        a label, each at most PIN_BYTES, at most CLICKED_LABELS labels). A
        poll goes by usefulness: the oldest poll of the label holding the
        most polls (then the most bytes), so a label's only poll goes only
        when every label is down to one, and then the largest."""
        def poll_bytes(held):
            return sum(len(r[3]) for r in held["polls"].values())
        total = sum(poll_bytes(h) for h in self._clicked.values())
        while total > CLICKED_BYTES:
            having = [h for h in self._clicked.values() if h["polls"]]
            if not having:
                return
            held = max(having, key=lambda h: (len(h["polls"]), poll_bytes(h)))
            if len(held["polls"]) > 1:
                key = min(held["polls"], key=lambda k: held["polls"][k][0])
            else:
                key = next(iter(held["polls"]))
            total -= len(held["polls"].pop(key)[3])

    def since(self, ts: float) -> list[tuple]:
        """What arrived at or after `ts` (from the ring)."""
        return [r for r in self.recent if r[0] >= ts]

    @staticmethod
    def _push(ring, row, cap):
        if len(ring) == ring.maxlen:
            ring.popleft()
        ring.append(row)
        while len(ring) > 1 and sum(len(r[3]) for r in ring) > cap:
            ring.popleft()

    def _keep(self, kind, url, text):
        now = time.time()
        self.last_activity = now
        self._push(self.recent, (now, kind, url, text), RING_BYTES)
        if self._mark[1] and now - self._mark[0] <= PIN_WINDOW_S:
            self._push(self.pinned, (now, kind, url, text, self._mark[1]), PIN_BYTES)
            self._hold((now, kind, url, text, self._mark[1]))
        if (self._keep_first and not self.first and len(text) <= PIN_BYTES
                and self._keep_first.search(url or "")):
            self.first.append((now, kind, url, text, "first"))
        self._write(kind, url, text.encode("utf-8", "replace")[:_MAX_FILE], now)

    def _on_response(self, resp):
        """Playwright's response event (the fallback): the headers, then the
        body, as the CDP session does them apart."""
        read = self._headers(resp)
        if read is not None:
            self._body(resp, read)

    def _headers(self, resp):
        """What a response's headers decide: a refusal is counted, the
        sign-in's own response dropped, a main document counted. None when
        nothing is to be read; else whether it is the main document."""
        try:
            if resp.status in (403, 429) and host_allowed(resp.url):
                self.refusals.append((time.time(), resp.status, resp.url))
            if _signs_in(resp.request):
                return None                          # counted if refused, never kept
            main_doc = (resp.request.resource_type == "document"
                        and resp.frame == resp.frame.page.main_frame)
            if main_doc:
                self.status = resp.status
                self.documents += 1
            if resp.status >= 300:
                return None                          # refusals, errors, redirects: not activity
            return main_doc
        except Exception:
            return None                              # aborted requests, closed pages

    def _body(self, resp, main_doc):
        """A response that has all arrived: the page's HTML once, a textual
        XHR, fetch or document into the ring. A body Chrome no longer held is
        counted in `lost` and is still activity: the page is receiving."""
        try:
            if main_doc and not self._kept_html:
                self._kept_html = True
                self._write("doc", resp.url, resp.body()[:_MAX_FILE], time.time(),
                            suffix="html")
            if resp.request.resource_type not in ("xhr", "fetch", "document"):
                return
            if not _TEXTUAL.search(resp.headers.get("content-type", "")):
                return
            text = resp.text()
        except BodyLost:
            self.lost += 1
            self.last_activity = time.time()
            return
        except Exception:
            return                                   # aborted requests, closed pages
        if len(text) >= _MIN_BYTES:
            self._keep("http", resp.url, text)

    def _on_ws(self, ws):
        def frame(payload):
            if isinstance(payload, bytes):
                payload = payload.decode("utf-8", "replace")
            if len(payload) >= _MIN_BYTES:
                self._keep("ws", ws.url, payload)
        ws.on("framereceived", frame)

    def refused_within(self, seconds: float) -> int:
        cutoff = time.time() - seconds
        return sum(1 for ts, _, _ in self.refusals if ts >= cutoff)

    def quiet_for(self, now=None) -> float:
        return (now or time.time()) - self.last_activity
