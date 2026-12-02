"""What the reader reads off Betfair's two pages, from their own markup.

Written ONLY from real pages saved on 1 Dec 2026, all signed out (so their prices were the
delayed ones Betfair shows a visitor), in `/opt/puntmore-scraper/data/dumps/`:

- `bf-dogs-look-20261201-094531` - the greyhound page,
  https://www.betfair.com/exchange/plus/en/greyhound-racing-betting-4339, the "Greyhound Racing
  Schedule" with Today active and the "GB & IRE (9)" tab open: nine meetings, each a
  `div.meeting-label` (the track) and a `ul.race-list` of `a.race-link` with
  `href="greyhound-racing/market/1.266268675"` (relative to `<base href="/exchange/plus/">`) and
  `span.label` the off time, "11:01" (UK time; the screenshot shows the same times).
- `bf-race-look-20261201-{094754,094901,105728,105959,110103}` - one race's Win market,
  https://www.betfair.com/exchange/plus/greyhound-racing/market/1.266268675 (11:01 Sheffield),
  saved from 09:47 to 11:01. The header `div.event-info`: `span.venue-name` "11:01 Sheffield ",
  `span.market-name` " A7 500m", and `span.race-status`: hidden and empty until 10:57, then
  "PARADING" (10:59) and "APPROACHING" (11:01). Each runner is a `tr.runner-line`; its trap is
  the class `greyhound-silk-N` of its silk (the screenshots' trap numbers, and the betting
  forecast's `greyhound-silk-mini-N`, agree); its best back is the `button` with
  `is-best-selection="true"` in `td.back-cell.last-back-cell`, its best lay the one in
  `td.lay-cell.first-lay-cell`, each button's first `label` the price ("3.5") and its second the
  money ("£10"). A depth cell with no offer has an empty price label.
- The sign-in form, in the header of both pages: `input#ssc-liu` (email/username),
  `input#ssc-lipw` (password), `input#ssc-lis` ("Log In"), in a form that POSTs to Betfair's
  login with the page's own url to come back to. The signed-out pages also carry
  `span.login-link` ("Log in to view your bets", race page) and
  `div.settings-info-logged-out` ("Log in above for more options"). The header itself is
  `div#ssc-hw`.

Also seen: `span.rh-selections-count-label` "6 selections" above the runners, and each price
button's `title`, the price as a fraction: "8/5" for 2.6, or "between 3/1 & 16/5" for 4.1; across
the 172 prices on the five saved race pages a plain fraction was within 4.3% of the price and every
"between" range held it, and every price was on Betfair's price ladder.

NOT yet seen, so read as "unreadable, say so" and never guessed:

- a signed-in page. No mark that only a signed-in page carries is known, so `SIGNED_IN_MARK` is
  None and the reader runs in OBSERVE mode only (it signs in, keeps its pages and saves them for a
  person to read; nothing is live). Live mode refuses to start until the mark is filled in from a
  saved signed-in page. `#ssc-hw` is no such mark: it is an empty div before the header's form
  is drawn into it. A signed-out mark on the page always means signed out.
- a suspended, in-play or closed race. The page's own templates bind a `suspended` class onto
  the price cells while the market is suspended; that class, if ever present, makes the race
  unreadable ("suspended"). Any race status other than the three seen (none, PARADING,
  APPROACHING) makes it unreadable, saying the status.
- a non-runner. The page's own `tr.runner-line` template binds `removed-runner` when a runner
  is a non-runner, and draws price cells only for an active runner. A row with
  `removed-runner` is left out and named (the trap is not in the market, Callum's skill); any
  other row without a back price, a lay cell or a readable price makes the race unreadable.
- how the page keeps its prices up to date (a poll, a socket, or nothing for a visitor). The
  reader judges it by watching the price cells (prices and money) change (`reader.py`,
  `STILL_S`), never by its own read time.
- the card once a race has run (the template binds `inplay-state` and `results-state` onto the
  race link) and any tab but Today / GB & IRE. Only a card with Today active is read; the off
  times are taken as UK times on the London date the page was loaded.

A race is read only whole: every row the page draws read (as many as its selections count, or
that less the marked non-runners), at least `MIN_RUNNERS` runners with a back price, every
runner a back price, a lay above its back when there is one, every price on the ladder and
agreeing with its title.

The reader reads the DOM, which is no request. In a running browser it does not take the whole
page (850 KB): `EXTRACT_JS` copies out only what these parsers read, in the same markup, and the
fixtures under `tests/fixtures/` were cut from the saved pages in that same shape.
"""
from __future__ import annotations

import html as htmllib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional
from zoneinfo import ZoneInfo

from .dom import Node, parse

LONDON = ZoneInfo("Europe/London")
BASE = "https://www.betfair.com/exchange/plus/"
CARD_URL = BASE + "en/greyhound-racing-betting-4339"
MARKET_ID = re.compile(r"^1\.\d{6,12}$")
MARKET_IN_URL = re.compile(r"^https://www\.betfair\.com/exchange/plus/greyhound-racing/market/"
                           r"(1\.\d{6,12})(?:[?#].*)?$")
# A race link on the card, as written there (relative to the page's base, /exchange/plus/).
CARD_HREF = re.compile(r"(?:/exchange/plus/|https://www\.betfair\.com/exchange/plus/)?"
                       r"greyhound-racing/market/(1\.\d{6,12})")

# The sign-in form and the other marks only a signed-out page carries (seen 1 Dec 2026).
USER_FIELD = "input#ssc-liu"
PASSWORD_FIELD = "input#ssc-lipw"
SUBMIT_BUTTON = "input#ssc-lis"
SIGNED_OUT_MARKS = (USER_FIELD, PASSWORD_FIELD, SUBMIT_BUTTON, "span.login-link",
                    "div.settings-info-logged-out")
HEADER = "div#ssc-hw"
# A mark only a signed-in page carries: unknown until a signed-in page has been saved and read
# (OBSERVE mode saves them). While it is None, live mode refuses to start.
SIGNED_IN_MARK: Optional[str] = None

# Race statuses seen before the off on 1 Dec 2026 ("" is the hidden, empty status).
PRE_OFF_STATUSES = frozenset({"", "PARADING", "APPROACHING"})
MIN_RUNNERS = 5               # runners with a back price, or the race is not read
TITLE_TOLERANCE = 0.06        # a plain-fraction title within 6% of the price (4.3% seen at most)

# What a running browser copies out of a page: a shallow copy of each mark (its tag alone, no
# children, no hidden form fields), then the elements a parser reads, whole. Reads the DOM only:
# it clicks, types, focuses and submits nothing.
EXTRACT_JS = """(arg) => {
  const out = [];
  for (const sel of arg.marks) {
    for (const el of document.querySelectorAll(sel)) out.push(el.cloneNode(false).outerHTML);
  }
  for (const sel of arg.content) {
    for (const el of document.querySelectorAll(sel)) out.push(el.outerHTML);
  }
  return {html: out.join("\\n"), url: location.href};
}"""
CARD_CONTENT = ["section.mod-todays-racing"]
RACE_CONTENT = ["div.event-info", "span.rh-selections-count-label", "tr.runner-line"]


def extract_arg(content: list[str], mark: Optional[str] = None) -> dict:
    """EXTRACT_JS's argument: the marks to copy (the signed-out ones, the header, and the
    signed-in mark when one is known) and the content to copy whole."""
    marks = list(SIGNED_OUT_MARKS) + [HEADER] + ([mark] if mark else [])
    return {"marks": marks, "content": list(content)}


# ---- small DOM helpers ---------------------------------------------------------------------------

def _sel(css: str):
    """A predicate for the simple selectors used here: tag, tag#id, tag.class(.class)."""
    m = re.fullmatch(r"([a-z0-9]+)?(?:#([\w-]+))?((?:\.[\w-]+)*)", css)
    if not m:
        raise ValueError(css)
    tag, ident, classes = m.group(1), m.group(2), [c for c in m.group(3).split(".") if c]

    def pred(n: Node) -> bool:
        return ((tag is None or n.tag == tag) and (ident is None or n.get("id") == ident)
                and all(n.has_class(c) for c in classes))
    return pred


def _text(n: Node) -> str:
    parts: list[str] = []

    def walk(x):
        for c in x.children:
            if isinstance(c, str):
                parts.append(c)
            else:
                walk(c)
    walk(n)
    return " ".join("".join(parts).split())


# ---- signed in or not ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Login:
    signed_out: bool = False      # a signed-out mark is on the page
    header: bool = False          # the header's div is there (drawn or not)
    marked_in: bool = False       # the signed-in mark is on the page (never, while none is known)

    @property
    def signed_in(self) -> bool:
        """What live mode needs: the signed-in mark there and no signed-out mark."""
        return self.marked_in and not self.signed_out

    @property
    def looks_signed_in(self) -> bool:
        """No signed-out mark and the header there: enough to stop signing in and to keep
        OBSERVING, never enough to hand over a price."""
        return self.header and not self.signed_out

    def word(self) -> Optional[bool]:
        return True if self.signed_in else False if self.signed_out else None


def login(tree: Node, mark: Optional[str] = None) -> Login:
    return Login(signed_out=any(tree.find(_sel(m)) is not None for m in SIGNED_OUT_MARKS),
                 header=tree.find(_sel(HEADER)) is not None,
                 marked_in=bool(mark) and tree.find(_sel(mark)) is not None)


# ---- the card ------------------------------------------------------------------------------------

@dataclass(frozen=True)
class CardRace:
    id: str           # Betfair's market id, "1.266268675"
    track: str
    off: datetime     # UTC

    @property
    def url(self) -> str:
        return market_url(self.id)


@dataclass
class Card:
    races: list[CardRace] = field(default_factory=list)
    why: Optional[str] = None       # set when the card could not be read
    tab: str = ""                   # the open country tab, as the page labels it
    login: Login = field(default_factory=Login)


def market_url(market_id: str) -> str:
    if not MARKET_ID.match(market_id):
        raise ValueError(f"not a market id: {market_id!r}")
    return BASE + "greyhound-racing/market/" + market_id


def market_in(url: str) -> Optional[str]:
    m = MARKET_IN_URL.search(url or "")
    return m.group(1) if m else None


def _off(day: date, hhmm: str) -> Optional[datetime]:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", hhmm.strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    local = datetime.combine(day, time(int(m.group(1)), int(m.group(2))), tzinfo=LONDON)
    return local.astimezone(timezone.utc)


def parse_card(html: str, today: date, mark: Optional[str] = None) -> Card:
    """Today's races off the greyhound page's schedule: every race link of the open tab, with its
    track and its off (UK time on `today`: the London date the page was LOADED, never a later
    one). Unreadable unless Today is the active schedule; a race whose link or time cannot be
    read makes the whole card unreadable."""
    tree = parse(html)
    card = Card(login=login(tree, mark))
    section = tree.find(_sel("section.mod-todays-racing"))
    if section is None:
        card.why = "no Greyhound Racing Schedule on the page"
        return card
    active = section.find(lambda n: n.tag == "button" and n.has_class("schedule-filter-button")
                          and n.has_class("active"))
    if active is None or _text(active) != "Today":
        card.why = f"the schedule shows {(_text(active) if active else 'no day')!r}, not Today"
        return card
    tab = section.find(lambda n: n.tag == "li" and n.has_class("country-tab") and n.has_class("active"))
    card.tab = _text(tab) if tab is not None else ""
    seen: set[str] = set()
    for meeting in section.find_all(_sel("li.meeting-item")):
        label = meeting.find(_sel("div.meeting-label"))
        track = _text(label) if label is not None else ""
        if not track:
            card.races, card.why = [], "a meeting with no track name"
            return card
        for link in meeting.find_all(_sel("a.race-link")):
            m = CARD_HREF.fullmatch((link.get("href") or "").strip())
            market = m.group(1) if m else None
            when = link.find(_sel("span.label"))
            off = _off(today, _text(when)) if when is not None else None
            if market is None or off is None:
                card.races, card.why = [], f"a race at {track} with no market link or off time"
                return card
            if market in seen:
                continue
            seen.add(market)
            card.races.append(CardRace(id=market, track=track, off=off))
    if not card.races:
        card.why = "no races on the schedule"
    card.races.sort(key=lambda r: (r.off, r.track, r.id))
    return card


# ---- one race ------------------------------------------------------------------------------------

Price = Optional[float]

# Betfair's price ladder: up to each bound (inclusive), the step from the bound before.
LADDER = ((Decimal("2"), Decimal("0.01")), (Decimal("3"), Decimal("0.02")), (Decimal("4"), Decimal("0.05")),
          (Decimal("6"), Decimal("0.1")), (Decimal("10"), Decimal("0.2")), (Decimal("20"), Decimal("0.5")),
          (Decimal("30"), Decimal("1")), (Decimal("50"), Decimal("2")), (Decimal("100"), Decimal("5")),
          (Decimal("1000"), Decimal("10")))


def on_ladder(text: str) -> Optional[float]:
    """The price, when `text` is a plain decimal on Betfair's ladder (1.01 to 1000), else None."""
    if not re.fullmatch(r"\d{1,4}(?:\.\d{1,2})?", text):
        return None
    try:
        p = Decimal(text)
    except InvalidOperation:
        return None
    if p < Decimal("1.01") or p > Decimal("1000"):
        return None
    low = Decimal("1")
    for bound, step in LADDER:
        if p <= bound:
            return float(p) if (p - low) % step == 0 else None
        low = bound
    return None


def title_agrees(title: str, price: float) -> bool:
    """The button's title, the price as a fraction ("8/5", or "between 3/1 & 16/5"), agrees."""
    t = htmllib.unescape(title).strip()
    m = re.fullmatch(r"(\d+)/(\d+)", t)
    if m and int(m.group(2)):
        return abs(1 + int(m.group(1)) / int(m.group(2)) - price) <= TITLE_TOLERANCE * price
    m = re.fullmatch(r"between (\d+)/(\d+) & (\d+)/(\d+)", t)
    if m and int(m.group(2)) and int(m.group(4)):
        low = 1 + int(m.group(1)) / int(m.group(2))
        high = 1 + int(m.group(3)) / int(m.group(4))
        return low - 1e-9 <= price <= high + 1e-9
    return False


@dataclass
class RaceRead:
    traps: dict[int, tuple[Price, Price]] = field(default_factory=dict)   # trap -> (best back, best lay)
    why: Optional[str] = None        # set when the race could not be read; then traps is empty
    login: Login = field(default_factory=Login)
    venue: str = ""                  # "11:01 Sheffield", as the header shows it
    status: str = ""                 # the race status, "" when the page shows none
    non_runners: list[int] = field(default_factory=list)
    cells: str = ""                  # every price cell's price and money, to see the page move

    @property
    def ok(self) -> bool:
        return self.why is None


def _labels(button: Node) -> list[str]:
    return [_text(n) for n in button.find_all(lambda n: n.tag == "label")]


def _price(cell: Optional[Node]) -> tuple[Optional[str], Price]:
    """(why not, price) of a best-price cell: (None, None) for a cell with no offer."""
    if cell is None:
        return "no cell", None
    button = cell.find(lambda n: n.tag == "button" and n.get("is-best-selection") == "true")
    if button is None:
        return "no best price button", None
    labels = _labels(button)
    text = labels[0] if labels else ""
    title = button.get("title") or ""
    if not text:
        return (None, None) if not title else ("a title with no price", None)
    price = on_ladder(text)
    if price is None:
        return f"{text!r} is not a price on the ladder", None
    if not title_agrees(title, price):
        return f"{text} does not agree with its title {htmllib.unescape(title)!r}", None
    return None, price


def _unreadable(read: RaceRead, why: str) -> RaceRead:
    read.why, read.traps = why, {}
    return read


def parse_race(html: str, mark: Optional[str] = None) -> RaceRead:
    """One race's Win market, read whole or not at all: each trap's best back and best lay.
    Unreadable (why given, no traps) for a status or state not yet seen, or for any row, count or
    price that does not hold (the module docstring)."""
    tree = parse(html)
    read = RaceRead(login=login(tree, mark))
    info = tree.find(_sel("div.event-info"))
    if info is None:
        return _unreadable(read, "no race header on the page")
    venue = info.find(_sel("span.venue-name"))
    read.venue = _text(venue) if venue is not None else ""
    status = info.find(_sel("span.race-status"))
    read.status = _text(status) if status is not None else ""
    rows = tree.find_all(_sel("tr.runner-line"))
    cells = [c for row in rows for c in row.find_all(lambda n: n.tag == "td" and n.has_class("bet-buttons"))]
    read.cells = "|".join(",".join(_labels(b)) for c in cells for b in c.find_all(lambda n: n.tag == "button"))
    if read.status.upper() not in PRE_OFF_STATUSES:
        return _unreadable(read, f"race status {read.status!r} not yet seen; prices not read")
    if not rows:
        return _unreadable(read, "no runners on the page")
    label = tree.find(_sel("span.rh-selections-count-label"))
    m = re.fullmatch(r"(\d+) selections?", _text(label)) if label is not None else None
    if m is None:
        return _unreadable(read, "no selections count on the page")
    listed = int(m.group(1))
    traps: dict[int, tuple[Price, Price]] = {}
    for row in rows:
        silk = row.find(lambda n: any(re.fullmatch(r"greyhound-silk-[1-6]", c) for c in n.classes))
        if silk is None:
            return _unreadable(read, "a runner with no trap number")
        trap = int(next(c for c in silk.classes if re.fullmatch(r"greyhound-silk-[1-6]", c))[-1])
        if trap in traps or trap in read.non_runners:
            return _unreadable(read, f"trap {trap} shown twice")
        row_cells = row.find_all(lambda n: n.tag == "td" and n.has_class("bet-buttons"))
        if any(c.has_class("suspended") for c in row_cells):
            return _unreadable(read, "suspended")
        if row.has_class("removed-runner"):
            read.non_runners.append(trap)
            continue
        why_b, back = _price(row.find(lambda n: n.tag == "td" and n.has_class("back-cell")
                                      and n.has_class("last-back-cell")))
        why_l, lay = _price(row.find(lambda n: n.tag == "td" and n.has_class("lay-cell")
                                     and n.has_class("first-lay-cell")))
        if why_b or why_l:
            return _unreadable(read, f"trap {trap}: back {why_b or 'ok'}, lay {why_l or 'ok'}")
        if back is None:
            return _unreadable(read, f"trap {trap} has no back price")
        if lay is not None and lay <= back:
            return _unreadable(read, f"trap {trap}'s lay {lay} is not above its back {back}")
        traps[trap] = (back, lay)
    if listed not in (len(rows), len(rows) - len(read.non_runners)):
        return _unreadable(read, f"the page lists {listed} selections but draws {len(rows)} rows")
    if len(traps) < MIN_RUNNERS:
        return _unreadable(read, f"only {len(traps)} runners with a back price (at least {MIN_RUNNERS})")
    read.traps = traps
    return read


def venue_matches(read: RaceRead, race: CardRace) -> bool:
    """The race page's header names the card's race: its off time (UK) and its track."""
    hhmm = race.off.astimezone(LONDON).strftime("%H:%M")
    return " ".join(read.venue.split()).lower() == f"{hhmm} {race.track}".lower()
