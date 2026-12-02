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

NOT yet seen, so read as "unreadable, say so" and never guessed:

- a signed-in page. Signed in is taken to be: the header (`#ssc-hw`) drawn and none of the
  signed-out marks above on the page. A signed-in page that still carries one reads as signed
  out (nothing live, safe); a page with no header reads as "cannot tell" (nothing live).
- a suspended, in-play or closed race. The page's own templates bind a `suspended` class onto
  the price cells while the market is suspended; that class, if ever present, makes the race
  unreadable ("suspended"). Any race status other than the three seen (none, PARADING,
  APPROACHING) makes it unreadable, saying the status.
- a non-runner. The page's own `tr.runner-line` template binds `removed-runner` when a runner
  is a non-runner, and draws price cells only for an active runner. A row with
  `removed-runner` is left out (the trap is not in the market, Callum's skill); a row with
  neither price cells nor that class is unreadable.
- how the page keeps its prices up to date (a poll, a socket, or nothing for a visitor). The
  reader reads the DOM once a second and says in its status how long the prices have not
  moved; it does not judge freshness from that.
- the card once a race has run (the template binds `inplay-state` and `results-state` onto the
  race link) and any tab but Today / GB & IRE. Only a card with Today active is read; the off
  times are taken as UK times on today's London date.

The reader reads the DOM, which is no request. In a running browser it does not take the whole
page (850 KB): `EXTRACT_JS` copies out only what these parsers read, in the same markup, and the
fixtures under `tests/fixtures/` were cut from the saved pages in that same shape.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timezone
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

# Race statuses seen before the off on 1 Dec 2026 ("" is the hidden, empty status).
PRE_OFF_STATUSES = frozenset({"", "PARADING", "APPROACHING"})

# What a running browser copies out of a page: a shallow copy of each mark (its tag alone, no
# children, no hidden form fields), then the elements a parser reads, whole. Reads the DOM only:
# it clicks, types, focuses and submits nothing.
EXTRACT_JS = """(content) => {
  const out = [];
  for (const sel of %s) {
    for (const el of document.querySelectorAll(sel)) out.push(el.cloneNode(false).outerHTML);
  }
  for (const sel of content) {
    for (const el of document.querySelectorAll(sel)) out.push(el.outerHTML);
  }
  return {html: out.join("\\n"), url: location.href};
}""" % ("[" + ", ".join(f'"{s}"' for s in SIGNED_OUT_MARKS + (HEADER,)) + "]")
CARD_CONTENT = ["section.mod-todays-racing"]
RACE_CONTENT = ["div.event-info", "tr.runner-line"]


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

def signed_in(tree: Node) -> Optional[bool]:
    """False when any signed-out mark is on the page; True when the header is drawn and none is;
    None when neither (cannot tell: never treated as signed in)."""
    if any(tree.find(_sel(m)) is not None for m in SIGNED_OUT_MARKS):
        return False
    if tree.find(_sel(HEADER)) is not None:
        return True
    return None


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
    signed_in: Optional[bool] = None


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


def parse_card(html: str, today: date) -> Card:
    """Today's races off the greyhound page's schedule: every race link of the open tab, with its
    track and its off (UK time on `today`, London's date). Unreadable unless Today is the active
    schedule; a race whose link or time cannot be read makes the whole card unreadable."""
    tree = parse(html)
    card = Card(signed_in=signed_in(tree))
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


@dataclass
class RaceRead:
    traps: dict[int, tuple[Price, Price]] = field(default_factory=dict)   # trap -> (best back, best lay)
    why: Optional[str] = None        # set when the race could not be read; then traps is empty
    signed_in: Optional[bool] = None
    venue: str = ""                  # "11:01 Sheffield", as the header shows it
    status: str = ""                 # the race status, "" when the page shows none
    non_runners: list[int] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.why is None


def _price(cell: Optional[Node]) -> tuple[bool, Price]:
    """(read, price) of a best-price cell: (True, None) for a cell with no offer."""
    if cell is None:
        return True, None
    button = cell.find(lambda n: n.tag == "button" and n.get("is-best-selection") == "true")
    if button is None:
        return False, None
    label = button.find(lambda n: n.tag == "label")
    text = _text(label) if label is not None else ""
    if not text:
        return True, None
    try:
        value = float(text)
    except ValueError:
        return False, None
    if not 1.01 <= value <= 1000:
        return False, None
    return True, value


def parse_race(html: str) -> RaceRead:
    """One race's Win market: each trap's best back and best lay. Unreadable (with why, and no
    traps) when the page shows a status or a state not yet seen, or a row it cannot read."""
    tree = parse(html)
    read = RaceRead(signed_in=signed_in(tree))
    info = tree.find(_sel("div.event-info"))
    if info is None:
        read.why = "no race header on the page"
        return read
    venue = info.find(_sel("span.venue-name"))
    read.venue = _text(venue) if venue is not None else ""
    status = info.find(_sel("span.race-status"))
    read.status = _text(status) if status is not None else ""
    if read.status.upper() not in PRE_OFF_STATUSES:
        read.why = f"race status {read.status!r} not yet seen; prices not read"
        return read
    rows = tree.find_all(_sel("tr.runner-line"))
    if not rows:
        read.why = "no runners on the page"
        return read
    traps: dict[int, tuple[Price, Price]] = {}
    for row in rows:
        silk = row.find(lambda n: any(re.fullmatch(r"greyhound-silk-[1-6]", c) for c in n.classes))
        if silk is None:
            read.why = "a runner with no trap number"
            return read
        trap = int(next(c for c in silk.classes if re.fullmatch(r"greyhound-silk-[1-6]", c))[-1])
        if trap in traps or trap in read.non_runners:
            read.why = f"trap {trap} shown twice"
            return read
        cells = row.find_all(lambda n: n.tag == "td" and n.has_class("bet-buttons"))
        if any(c.has_class("suspended") for c in cells):
            read.why = "suspended"
            return read
        if row.has_class("removed-runner"):
            read.non_runners.append(trap)
            continue
        if not cells:
            read.why = f"trap {trap} has no prices and is not marked a non-runner"
            return read
        ok_b, back = _price(row.find(lambda n: n.tag == "td" and n.has_class("back-cell")
                                     and n.has_class("last-back-cell")))
        ok_l, lay = _price(row.find(lambda n: n.tag == "td" and n.has_class("lay-cell")
                                    and n.has_class("first-lay-cell")))
        if not (ok_b and ok_l):
            read.why = f"trap {trap}'s price could not be read"
            return read
        if back is not None and lay is not None and lay < back:
            read.why = f"trap {trap}'s lay {lay} is under its back {back}"
            return read
        traps[trap] = (back, lay)
    read.traps = traps
    return read


def venue_matches(read: RaceRead, race: CardRace) -> bool:
    """The race page's header names the card's race: its off time (UK) and its track."""
    hhmm = race.off.astimezone(LONDON).strftime("%H:%M")
    return " ".join(read.venue.split()).lower() == f"{hhmm} {race.track}".lower()
