"""Capture's disk budget and activity rules, with a stand-in page (no browser)."""
import base64
import json

from scraper.capture import Capture, DiskBudget

PP = "https://smp.paddypower.com/www/sports/fixedodds/readonly/v1/getMarketPrices"


class _Page:
    def __init__(self):
        self.handlers = {}
        self.main_frame = object()

    def on(self, event, fn):
        self.handlers[event] = fn


class _Req:
    def __init__(self, rtype):
        self.resource_type = rtype


class _Frame:
    def __init__(self, page):
        self.page = page


class _Resp:
    def __init__(self, page, url, text, status=200, rtype="xhr"):
        self.url, self.status, self._text = url, status, text
        self.request = _Req(rtype)
        self.frame = _Frame(page)
        self.headers = {"content-type": "application/json"}

    def text(self):
        return self._text

    def body(self):
        return self._text.encode()


def _cap(tmp_path, name, budget):
    page = _Page()
    return page, Capture(page, tmp_path / name, budget)


def _files(tmp_path, name):
    return sorted((tmp_path / name).glob("*-http.txt"))


def test_repeats_are_not_written_but_stay_in_the_ring(tmp_path):
    page, cap = _cap(tmp_path, "a", DiskBudget(10))
    body = json.dumps({"prices": [1.5] * 100})
    for _ in range(5):
        page.handlers["response"](_Resp(page, PP, body))
    page.handlers["response"](_Resp(page, PP, body.replace("1.5", "1.6")))  # same size
    page.handlers["response"](_Resp(page, PP, body + " "))                  # changed
    assert len(cap.recent) == 7                     # the parser sees every one
    assert len(_files(tmp_path, "a")) == 2          # disk: first of each URL+size


def test_each_tab_keeps_its_own_share(tmp_path):
    """A busy first tab spends its share, not the run's: later tabs still
    write their first payloads."""
    budget = DiskBudget(mb=1, tab_mb=0.3)
    page1, _ = _cap(tmp_path, "busy", budget)
    for i in range(200):
        page1.handlers["response"](_Resp(page1, PP, "x" * (5000 + i)))
    assert sum(f.stat().st_size for f in _files(tmp_path, "busy")) <= 0.3 * 1024 * 1024
    for name in ("t2", "t3"):
        page, _ = _cap(tmp_path, name, budget)
        page.handlers["response"](_Resp(page, PP, "y" * 5000))
        assert _files(tmp_path, name)


def test_third_party_hosts_are_not_written(tmp_path):
    page, cap = _cap(tmp_path, "a", DiskBudget(10))
    page.handlers["response"](_Resp(page, "https://cdn.onetrust.com/consent.json", "z" * 5000))
    assert len(cap.recent) == 1 and not _files(tmp_path, "a")


def test_refusals_are_not_activity(tmp_path):
    page, cap = _cap(tmp_path, "a", DiskBudget(10))
    cap.last_activity = 0
    page.handlers["response"](_Resp(page, PP, "<title>Too many</title>" * 20, status=429))
    page.handlers["response"](_Resp(page, "https://widget.example.com/x", "e" * 300, status=403))
    assert cap.last_activity == 0 and not cap.recent
    assert cap.refused_within(600) == 1             # the third-party 403 is not ours


def test_payloads_after_a_mark_are_pinned_and_labelled(tmp_path):
    page, cap = _cap(tmp_path, "a", DiskBudget(10))
    page.handlers["response"](_Resp(page, PP, "a" * 300))
    cap.mark("tab:Corners")
    page.handlers["response"](_Resp(page, PP + "?e=1", "b" * 300))
    assert [p[4] for p in cap.pinned] == ["tab:Corners"]
    rows = [json.loads(line) for line in (tmp_path / "a" / "index.jsonl").read_text().splitlines()]
    assert {"mark": "tab:Corners"}.items() <= rows[1].items()
    assert rows[2]["after"] == "tab:Corners"


def test_the_ring_is_capped_by_bytes_too(tmp_path):
    from scraper import capture as cap_mod
    cap = Capture(_Page(), tmp_path, DiskBudget(1))
    big = "x" * (cap_mod.RING_BYTES // 4 + 1)
    for _ in range(10):
        cap._keep("http", "https://www.paddypower.com/p", big)
    assert len(cap.recent) == 3
    assert sum(len(r[3]) for r in cap.recent) <= cap_mod.RING_BYTES


EP = "https://apisms.paddypower.com/smspp/event-page/v5?eventId=1"


def test_the_first_matching_payload_is_kept_for_the_life_of_the_tab(tmp_path):
    """The arrival event-page names markets whose prices are polled for long
    after; it is kept apart, as it came, whatever the ring and the pins do."""
    page = _Page()
    cap = Capture(page, tmp_path / "a", DiskBudget(10), keep_first=r"/smspp/event-page/v\d+")
    page.handlers["response"](_Resp(page, PP, "p" * 300))
    page.handlers["response"](_Resp(page, EP, "first" * 100))
    page.handlers["response"](_Resp(page, EP, "second" * 100))
    for i in range(cap.recent.maxlen + 1):
        page.handlers["response"](_Resp(page, PP, "q" * (300 + i)))
    assert not any(r[2] == EP for r in cap.recent)
    assert [(r[2], r[3], r[4]) for r in cap.first] == [(EP, "first" * 100, "first")]
    assert not cap.pinned                               # a mark() is what pins
    cap.attach(_Page())                                 # a fresh page for the same tab
    assert len(cap.first) == 1


def test_a_mark_pins_what_it_did_with_a_first_payload_kept(tmp_path):
    page = _Page()
    cap = Capture(page, tmp_path / "a", DiskBudget(10), keep_first=r"/smspp/event-page/v\d+")
    page.handlers["response"](_Resp(page, EP, "a" * 300))
    cap.mark("tab:Corners")
    page.handlers["response"](_Resp(page, EP + "&t=2", "b" * 300))
    assert [(p[3], p[4]) for p in cap.pinned] == [("b" * 300, "tab:Corners")]
    assert [r[3] for r in cap.first] == ["a" * 300]


def test_without_a_pattern_or_over_the_pin_cap_nothing_is_kept_first(tmp_path):
    from scraper import capture as cap_mod
    page = _Page()
    cap = Capture(page, tmp_path / "a", DiskBudget(10))
    page.handlers["response"](_Resp(page, EP, "a" * 300))
    assert not cap.first
    cap = Capture(page, tmp_path / "b", DiskBudget(10), keep_first=r"/smspp/event-page/v\d+")
    cap._keep("http", EP, "x" * (cap_mod.PIN_BYTES + 1))
    assert not cap.first


POLL = PP                                                  # Paddy's price poll
OTHER = "https://www.paddypower.com/other"


def _clicking(tmp_path, name="a"):
    from scraper.sites import SITES
    site = SITES["paddypower"]
    return Capture(_Page(), tmp_path / name, DiskBudget(10), keep_first=site.keep_first,
                   price_poll=site.price_poll)


def _list(event, markets, pad=0):
    """A market list (event-page) in Paddy's shape, padded with JSON space."""
    body = {"attachments": {"events": {str(event): {"name": "A v B"}},
                            "markets": {m: {"marketId": m} for m in markets}}}
    return json.dumps(body) + " " * pad


def _poll(markets, pad=0, price=2.0):
    """A price poll in Paddy's shape (a list of markets), padded."""
    return json.dumps([{"marketId": m, "runnerDetails": [{"selectionId": 1, "price": price}]}
                       for m in markets]) + " " * pad


SHOTS = [f"927.{n}" for n in range(66)]          # the Shots poll's market set (66, 14 Dec 2026)
POP_A = [f"928.{n}" for n in range(39)]          # Popular's two calls a cycle
POP_B = [f"929.{n}" for n in range(70)]


def test_a_clicked_tab_keeps_its_market_list_and_newest_polls_for_life(tmp_path):
    """14 Dec 2026: Paddy's page fetches a tab's market list (the event-page)
    on the first click on it only, and polls its prices only while it is on
    screen. What each tab's clicks brought is kept, label by label, after the
    ring and the pins have let it go: the market list and the newest poll of
    each market set, each with the time it arrived."""
    cap = _clicking(tmp_path)
    cap._keep("http", EP, _list(1, SHOTS[:3]))          # no mark: not kept here
    assert cap.clicked == []
    cap.mark("tab:Shots")
    cap._keep("http", EP + "&tab=shots", _list(1, SHOTS))
    cap._keep("http", POLL, _poll(SHOTS, price=2.0))
    cap._keep("http", POLL, _poll(SHOTS, price=2.1))    # the same set again: the newest stands
    cap._keep("http", OTHER, "something else" * 30)      # neither kind: not kept
    cap.mark("tab:Popular")
    cap._keep("http", POLL, _poll(POP_B))
    from scraper import capture as cap_mod
    cap._mark = (cap._mark[0] - cap_mod.PIN_WINDOW_S - 1, "tab:Popular")
    for i in range(cap.recent.maxlen + 1):                  # the ring rolls past them all
        cap._keep("http", PP, "q" * (300 + i))
    held = [(r[4], r[2], '"price": 2.1' in r[3]) for r in cap.clicked]
    assert held == [("tab:Shots", EP + "&tab=shots", False), ("tab:Shots", POLL, True),
                    ("tab:Popular", POLL, False)]
    # a later click on Shots brings polls only: the market list stays
    cap.mark("tab:Shots")
    cap._keep("http", POLL, _poll(SHOTS, price=2.2))
    shots = [r for r in cap.clicked if r[4] == "tab:Shots"]
    assert [r[2] for r in shots] == [EP + "&tab=shots", POLL] and '"price": 2.2' in shots[1][3]
    cap.attach(_Page())                                     # a fresh page for the same tab
    assert len(cap.clicked) == 3


def test_two_other_calls_in_a_cycle_never_push_the_shots_poll_out(tmp_path):
    """The newest poll of each market set is kept, not the newest few: two
    other calls arriving in the Shots window (Popular's pair, in flight when
    Shots was clicked) leave the Shots poll held."""
    cap = _clicking(tmp_path)
    cap.mark("tab:Shots")
    cap._keep("http", EP + "&tab=shots", _list(1, SHOTS))
    cap._keep("http", POLL, _poll(SHOTS))
    for _ in range(3):
        cap._keep("http", POLL, _poll(POP_A))
        cap._keep("http", POLL, _poll(POP_B))
    polls = [json.loads(r[3])[0]["marketId"] for r in cap.clicked if r[2] == POLL]
    assert sorted(polls) == sorted([SHOTS[0], POP_A[0], POP_B[0]])


def test_a_market_list_is_replaced_only_by_one_as_full_for_the_same_event(tmp_path):
    """A later market list under the same label replaces the held one only
    when it is for the same event and names at least as many markets: a
    stray or partial payload never takes the SOT names away."""
    cap = _clicking(tmp_path)
    cap.mark("tab:Shots")
    cap._keep("http", EP, _list(1, SHOTS))
    cap._keep("http", EP, _list(1, SHOTS[:10]))          # fewer: kept as was
    cap._keep("http", EP, _list(2, SHOTS + ["x"]))       # another event: kept as was
    cap._keep("http", EP, "not json")                    # unreadable: kept as was
    (names,) = [r for r in cap.clicked if r[2] == EP]
    assert len(json.loads(names[3])["attachments"]["markets"]) == 66
    assert '"2"' not in names[3]
    cap._keep("http", EP, _list(1, SHOTS + ["927.99"]))   # as full and more: replaces
    (names,) = [r for r in cap.clicked if r[2] == EP]
    assert len(json.loads(names[3])["attachments"]["markets"]) == 67
    assert cap.has_market_list("tab:Shots") and not cap.has_market_list("tab:Corners")


def _bytes(rows):
    return sum(len(r[3]) for r in rows)


def test_a_market_list_is_never_evicted_and_a_labels_only_poll_outlives_anothers_extra_polls(tmp_path):
    """The re-review's reproduction: a Shots list and poll of 300 KB each,
    then four Popular polls of distinct market sets at 1.6 MB each, over 6
    MiB of polls. Paddy sends the Shots list once: it is never dropped for
    the cap (lists sit outside it, one a label, each at most PIN_BYTES), and
    the polls go by usefulness: the older polls of the label holding the
    most, never a label's only poll while another label holds more."""
    from scraper import capture as cap_mod
    kb = 1024
    cap = _clicking(tmp_path)
    cap.mark("tab:Shots")
    cap._keep("http", EP + "&tab=shots", _list(1, SHOTS, pad=300 * kb))
    cap._keep("http", POLL, _poll(SHOTS, pad=300 * kb))
    cap.mark("tab:Popular")
    for i in range(4):
        cap._keep("http", POLL, _poll([f"928.{i}.{n}" for n in range(5)], pad=1600 * kb))
    held = cap.clicked
    polls = [r for r in held if r[2] == POLL]
    assert _bytes(polls) <= cap_mod.CLICKED_BYTES
    shots = [r for r in held if r[4] == "tab:Shots"]
    assert [r[2] for r in shots] == [EP + "&tab=shots", POLL]          # the list and its poll
    popular = [json.loads(r[3])[0]["marketId"] for r in polls if r[4] == "tab:Popular"]
    assert popular == ["928.1.0", "928.2.0", "928.3.0"]                # Popular's oldest went


def test_with_one_poll_a_label_the_largest_goes_and_never_a_list(tmp_path):
    """Every label down to its one poll and still over the cap: the largest
    poll goes. A market list never does, whatever the polls do."""
    from scraper import capture as cap_mod
    mb = 1024 * 1024
    cap = _clicking(tmp_path)
    cap.mark("tab:Shots")
    cap._keep("http", EP + "&tab=shots", _list(1, SHOTS, pad=2 * mb))
    cap._keep("http", POLL, _poll(SHOTS, pad=mb))
    for i, size in enumerate((3, 4)):
        cap.mark(f"tab:T{i}")
        cap._keep("http", POLL, _poll([f"9{i}.1"], pad=size * mb))
    held = cap.clicked
    assert _bytes([r for r in held if r[2] == POLL]) <= cap_mod.CLICKED_BYTES
    assert [(r[4], r[2]) for r in held] == [("tab:Shots", EP + "&tab=shots"), ("tab:Shots", POLL),
                                            ("tab:T0", POLL)]


def test_a_market_list_takes_a_list_for_more_events_but_never_one_missing_the_held(tmp_path):
    """The same-event rule is a superset: a new list whose events include
    the held list's (and as many markets) replaces it; one missing a held
    event does not."""
    cap = _clicking(tmp_path)
    cap.mark("tab:Shots")
    cap._keep("http", EP, _list(1, SHOTS))
    both = json.loads(_list(1, SHOTS + ["927.99"]))
    both["attachments"]["events"]["2"] = {"name": "C v D"}
    cap._keep("http", EP, json.dumps(both))
    (names,) = [r for r in cap.clicked if r[2] == EP]
    assert set(json.loads(names[3])["attachments"]["events"]) == {"1", "2"}
    cap._keep("http", EP, _list(2, SHOTS + ["927.99", "927.98"]))      # event 1 missing
    (names,) = [r for r in cap.clicked if r[2] == EP]
    assert set(json.loads(names[3])["attachments"]["events"]) == {"1", "2"}


def test_clicked_keeps_nothing_past_its_window_or_over_the_pin_cap(tmp_path):
    from scraper import capture as cap_mod
    cap = _clicking(tmp_path)
    cap.mark("tab:Shots")
    cap._keep("http", POLL, "x" * (cap_mod.PIN_BYTES + 1))
    cap._mark = (cap._mark[0] - cap_mod.PIN_WINDOW_S - 1, "tab:Shots")
    cap._keep("http", POLL, "late" * 100)
    assert cap.clicked == []
    for i in range(cap_mod.CLICKED_LABELS + 3):             # labels are bounded too
        cap.mark(f"tab:T{i}")
        cap._keep("http", POLL, "p" * 300)
    labels = [r[4] for r in cap.clicked]
    assert len(labels) == cap_mod.CLICKED_LABELS and labels[-1] == f"tab:T{cap_mod.CLICKED_LABELS + 2}"


def test_without_the_patterns_a_click_keeps_nothing_for_life(tmp_path):
    cap = Capture(_Page(), tmp_path / "a", DiskBudget(10))
    cap.mark("tab:Shots")
    cap._keep("http", POLL, "p" * 300)
    cap._keep("http", EP, "e" * 300)
    assert cap.clicked == [] and len(cap.pinned) == 2


# --- the CDP session (capture._Network) -----------------------------------------------
# The tests above hand `_on_response` Playwright-shaped responses (a stand-in page
# with no CDP session takes Playwright's response event, as capture.attach falls
# back to); these drive the page's own CDP session, which the real browser uses
# (test_capture_memory.py, the e2e tests).

class _Session:
    def __init__(self, bodies=None, posts=None, fail=()):
        self.handlers, self.sent = {}, []
        self.bodies, self.posts, self.fail = bodies or {}, posts or {}, fail
        self.detached = False

    def on(self, event, fn):
        self.handlers[event] = fn

    def detach(self):
        self.detached = True

    def send(self, method, params=None):
        self.sent.append((method, params))
        if method in self.fail:
            raise RuntimeError(f"{method} failed")
        if method == "Page.getFrameTree":
            return {"frameTree": {"frame": {"id": "MAIN"}}}
        if method == "Network.getResponseBody":
            got = self.bodies.get(params["requestId"])
            if got is None:
                raise RuntimeError("No resource with given identifier found")
            return got
        if method == "Network.getRequestPostData":
            return {"postData": self.posts[params["requestId"]]}
        return {}

    def fire(self, event, **params):
        self.handlers[event](params)

    def sent_(self, rid, url, rtype="XHR", frame="MAIN", method="GET", **req):
        self.fire("Network.requestWillBeSent", requestId=rid, type=rtype, frameId=frame,
                  request={"url": url, "method": method, **req})

    def headers(self, rid, url, status=200, rtype="XHR", frame="MAIN", ctype="application/json"):
        self.fire("Network.responseReceived", requestId=rid, type=rtype, frameId=frame,
                  response={"url": url, "status": status, "headers": {"Content-Type": ctype}})

    def load(self, rid, url, body=None, status=200, rtype="XHR", frame="MAIN", method="GET",
             ctype="application/json", failed=False, **req):
        self.sent_(rid, url, rtype, frame, method, **req)
        self.headers(rid, url, status, rtype, frame, ctype)
        if body is not None:
            self.bodies[rid] = {"body": body, "base64Encoded": False}
        self.fire("Network.loadingFailed" if failed else "Network.loadingFinished", requestId=rid)

    def bodies_read(self):
        return [p["requestId"] for m, p in self.sent if m == "Network.getResponseBody"]


class _CdpPage(_Page):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.context = self

    def new_cdp_session(self, page):
        assert page is self
        return self.session


def _cdp(tmp_path, **kw):
    s = _Session(**kw)
    return s, Capture(_CdpPage(s), tmp_path / "a", DiskBudget(10))


def test_a_body_is_read_once_it_has_arrived_and_kept(tmp_path):
    from scraper import capture as cap_mod
    s, cap = _cdp(tmp_path)
    assert cap.mode == "cdp"
    assert ("Network.enable", {"maxTotalBufferSize": cap_mod.CDP_BUFFER_BYTES,
                               "maxResourceBufferSize": cap_mod.CDP_RESOURCE_BYTES}) in s.sent
    body = json.dumps({"prices": [2.5] * 100})
    s.sent_("1", PP, rtype="Fetch")
    s.headers("1", PP, rtype="Fetch")
    assert not cap.recent and s.bodies_read() == []      # not before it has all arrived
    s.bodies["1"] = {"body": base64.b64encode(body.encode()).decode(), "base64Encoded": True}
    s.fire("Network.loadingFinished", requestId="1")
    assert [(r[1], r[2], r[3]) for r in cap.recent] == [("http", PP, body)]
    assert s.bodies_read() == ["1"] and _files(tmp_path, "a")
    s.fire("Network.loadingFinished", requestId="1")       # said twice: read once
    assert s.bodies_read() == ["1"] and len(cap.recent) == 1
    assert cap.lost == 0 and cap.event_errors == 0


def test_only_textual_xhr_fetch_and_documents_are_read(tmp_path):
    s, cap = _cdp(tmp_path)
    s.load("1", PP + "?img", "i" * 300, rtype="Image", ctype="image/png")
    s.load("2", PP + "?js", "s" * 300, rtype="Script", ctype="application/javascript")
    s.load("3", PP + "?bin", "b" * 300, ctype="application/octet-stream")
    s.load("4", PP + "?pre", "p" * 300, rtype="Preflight")
    assert s.bodies_read() == [] and not cap.recent and not cap.refusals


def test_main_documents_and_their_redirects_are_counted_at_their_headers(tmp_path):
    """As Playwright's response event counted them: when the headers come,
    whether or not the load then finishes."""
    s, cap = _cdp(tmp_path)
    url = "https://www.paddypower.com/football"
    s.sent_("d", url + "/old", rtype="Document")
    s.fire("Network.requestWillBeSent", requestId="d", type="Document", frameId="MAIN",
           request={"url": url, "method": "GET"},
           redirectResponse={"url": url + "/old", "status": 301, "headers": {}})
    assert (cap.documents, cap.status) == (1, 301)
    s.headers("d", url, rtype="Document", ctype="text/html")
    assert (cap.documents, cap.status) == (2, 200)       # before it has all arrived
    s.bodies["d"] = {"body": "<html>" + "h" * 300 + "</html>", "base64Encoded": False}
    s.fire("Network.loadingFinished", requestId="d")
    assert cap.documents == 2
    assert len(list((tmp_path / "a").glob("*-doc.html"))) == 1
    s.load("f", url + "/frame", "<html>" + "f" * 300, rtype="Document", frame="IFRAME",
           ctype="text/html")
    assert cap.documents == 2                              # an iframe's is not the page's
    s.sent_("n", url + "/next", rtype="Document")
    s.headers("n", url + "/next", rtype="Document", ctype="text/html")
    s.fire("Network.loadingFailed", requestId="n")         # its load went
    assert cap.documents == 3


def test_a_sign_in_is_known_by_its_post_data_however_chrome_gives_it(tmp_path):
    from scraper import login
    s, cap = _cdp(tmp_path, posts={"3": "xoo-el-username=u&xoo-el-password=pw"})
    form = "xoo-el-username=u&xoo-el-password=pw"
    assert login.names_a_password(form)
    s.load("1", PP, "e" * 300, method="POST", postData=form)
    s.load("2", PP, "e" * 300, method="POST",
           postDataEntries=[{"bytes": base64.b64encode(form.encode()).decode()}])
    s.load("3", PP, "e" * 300, method="POST", hasPostData=True)     # too big to come with it
    s.load("4", PP, "e" * 300, method="POST",
           postDataEntries=[{"bytes": base64.b64encode(b"\xff\xfe").decode()}])  # unreadable
    s.load("5", PP, "e" * 300, method="POST")              # a POST that came with none: unreadable
    assert not cap.recent and s.bodies_read() == [] and _files(tmp_path, "a") == []
    assert ("Network.getRequestPostData", {"requestId": "3"}) in s.sent
    s.load("6", PP, "k" * 300, method="POST", postData="marketIds=1.2")
    s.load("7", PP + "?g", "g" * 300)                      # a GET has no post data to read
    assert [r[3] for r in cap.recent] == ["k" * 300, "g" * 300]


def test_a_response_to_a_request_not_seen_is_dropped(tmp_path):
    """Fail closed: with no requestWillBeSent there is no post data to search."""
    from scraper import capture as cap_mod
    s, cap = _cdp(tmp_path)
    assert cap_mod._signs_in(cap._net._resp("x", {"url": PP, "status": 200}, "MAIN").request)


def test_a_refusal_counts_at_its_headers_and_a_failed_load_reads_nothing(tmp_path):
    s, cap = _cdp(tmp_path)
    s.sent_("1", PP)
    s.headers("1", PP, status=403)                         # its load never ends
    assert cap.refused_within(600) == 1
    s.load("2", PP, status=429, failed=True)
    s.load("3", PP, status=200, failed=True)
    assert cap.refused_within(600) == 2 and not cap.recent and s.bodies_read() == []
    assert cap.lost == 0                                   # a failed load is not a lost body


def test_a_body_chrome_no_longer_holds_is_counted_and_is_activity(tmp_path):
    s, cap = _cdp(tmp_path)
    cap.last_activity = 0
    s.load("1", PP)                                        # arrived; Chrome has no body for it
    assert not cap.recent and cap.lost == 1 and cap.last_activity > 0
    s.load("2", PP, "n" * 300)
    assert [r[3] for r in cap.recent] == ["n" * 300] and cap.lost == 1


def test_requests_that_never_finish_are_forgotten(tmp_path):
    from scraper import capture as cap_mod
    s, cap = _cdp(tmp_path)
    for i in range(cap_mod._MAX_PENDING + 50):
        s.sent_(str(i), PP)
        s.headers(str(i), PP)
    net = cap._net
    assert len(net.reqs) == cap_mod._MAX_PENDING and len(net.resps) <= cap_mod._MAX_PENDING
    assert "0" not in net.reqs and str(cap_mod._MAX_PENDING + 49) in net.reqs


def test_an_event_that_fails_never_raises_and_is_said_once(tmp_path, capsys):
    s, cap = _cdp(tmp_path)
    s.handlers["Network.requestWillBeSent"](None)
    s.handlers["Network.loadingFinished"](None)
    assert cap.event_errors == 2
    assert capsys.readouterr().out.count("a CDP event failed") == 1
    s.load("1", PP, "o" * 300)
    assert [r[3] for r in cap.recent] == ["o" * 300]


def test_a_page_with_no_cdp_session_falls_back_to_playwrights_event(tmp_path, capsys):
    page, cap = _cap(tmp_path, "a", DiskBudget(10))
    assert set(page.handlers) == {"response", "websocket"}
    assert cap.mode == "playwright" and cap.fallback_why == "AttributeError"
    assert "no CDP session" in capsys.readouterr().out
    s = _Session()
    cdp_page = _CdpPage(s)
    cap = Capture(cdp_page, tmp_path / "b", DiskBudget(10))
    assert set(cdp_page.handlers) == {"websocket"}         # HTTP is the session's
    assert "Network.requestWillBeSent" in s.handlers and cap.mode == "cdp"


def test_a_session_that_cannot_be_enabled_is_detached_before_the_fallback(tmp_path):
    for fail in ("Network.enable", "Page.getFrameTree"):
        s = _Session(fail=(fail,))
        page = _CdpPage(s)
        cap = Capture(page, tmp_path / fail, DiskBudget(10))
        assert s.detached and cap.mode == "playwright" and cap.fallback_why == "RuntimeError"
        assert set(page.handlers) == {"response", "websocket"}


def test_a_recycled_page_gets_its_own_session_and_the_mode_follows(tmp_path):
    s, cap = _cdp(tmp_path)
    cap.attach(_Page())                                    # a fresh page with no session
    assert cap.mode == "playwright"
    s2 = _Session()
    cap.attach(_CdpPage(s2))
    assert cap.mode == "cdp" and cap.fallback_why is None and "Network.loadingFinished" in s2.handlers
