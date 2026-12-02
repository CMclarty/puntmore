"""`python -m dogsreader <command>` (run from the checkout's root):

  run               the reader (the unit puntmore-dogsreader runs this); off unless
                    PUNTMORE_DOGSREADER=1 in dogsreader/.env
  status [--json]   what it is doing: signed in or not, the race in focus, how old the last read
                    is, and why it is not reading when it is not
  resume            end a stop (a challenge, a failed sign-in, the sign-in limit) and forget the
                    sign-ins sent, so it may sign in once more at once
  check FILE        read a saved page offline (a race page, or the card with --card) and print
                    what the parsers make of it; loads nothing
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import config, pages, reader
from .handoff import read_json


def _age(at, now: datetime) -> str:
    if not at:
        return "never"
    try:
        s = (now - datetime.fromisoformat(at)).total_seconds()
    except ValueError:
        return "?"
    return f"{s:.0f} s ago" if s < 120 else f"{s / 60:.0f} min ago"


def status_lines(doc, now: datetime, stop=None) -> list[str]:
    if not doc:
        return ["no status yet: the reader has not run (or its data dir is elsewhere)"]
    lines = [f"state        {doc.get('state')}{'  (LIVE)' if doc.get('live') else ''}   written {_age(doc.get('at'), now)}"]
    if doc.get("mode"):
        lines.append(f"mode         {doc['mode']}" + ("  (nothing is handed over as live)" if doc["mode"] == "observe" else ""))
    if stop:
        lines.append(f"STOPPED      {stop.get('why')} (since {stop.get('at')}); python -m dogsreader resume")
    if doc.get("why"):
        lines.append(f"why          {doc['why']}")
    s = doc.get("signed_in")
    lines.append("signed in    " + ("yes (the signed-in mark is on the page)" if s is True else "no" if s is False
                                    else "looks signed in (no sign-in form), not proven" if doc.get("looks_signed_in")
                                    else "cannot tell"))
    f = doc.get("focus")
    lines.append("focus        " + (f"{f['track']} {f['off']} ({f['id']})" if f else "none"))
    lines.append(f"last read    {_age(doc.get('last_read_at'), now)}"
                 + (f"; prices unchanged since {doc['prices_unchanged_since']}"
                    if doc.get("prices_unchanged_since") else ""))
    if doc.get("status_on_page"):
        lines.append(f"race status  {doc['status_on_page']}")
    if doc.get("non_runners"):
        lines.append(f"non-runners  {doc['non_runners']}")
    c = doc.get("card") or {}
    if c:
        lines.append(f"card         {c.get('races')} races, {c.get('ahead')} ahead, tab {c.get('tab')!r}, "
                     f"read {_age(c.get('read_at'), now)}" + (f"; {c['why']}" if c.get("why") else ""))
    if "loads_last_hour" in doc:
        lines.append(f"loads        {doc['loads_last_hour']} in the last hour; pages open {doc.get('pages_open')}")
        lines.append(f"sign-ins     {doc.get('signins_in_window')} of {doc.get('signin_limit')}")
    if doc.get("saves_dir"):
        lines.append(f"saved pages  {doc.get('saves_today')} today, in {doc['saves_dir']}")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m dogsreader")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true")
    sub.add_parser("resume")
    ck = sub.add_parser("check")
    ck.add_argument("file")
    ck.add_argument("--card", action="store_true")
    ck.add_argument("--day", help="the card's date, YYYY-MM-DD (default today, London)")
    a = ap.parse_args(argv)
    cfg = config.load()
    now = datetime.now(timezone.utc)

    if a.cmd == "run":
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        return reader.run(cfg)
    if a.cmd == "status":
        doc = read_json(cfg.status_file)
        if a.json:
            print(json.dumps({"status": doc, "stopped": reader.stopped(cfg)}, indent=2))
        else:
            print("\n".join(status_lines(doc, now, reader.stopped(cfg))))
        return 0
    if a.cmd == "resume":
        was = reader.resume(cfg)
        print(f"resumed (was stopped: {was.get('why')})" if was else
              "was not stopped; the sign-ins sent are forgotten")
        return 0
    html = Path(a.file).read_text()
    if a.card:
        day = date.fromisoformat(a.day) if a.day else reader.london_day(now)
        card = pages.parse_card(html, day, pages.SIGNED_IN_MARK)
        print(f"login: {card.login}; tab {card.tab!r}; {len(card.races)} races"
              + (f"; UNREADABLE: {card.why}" if card.why else ""))
        for r in card.races:
            print(f"  {r.off.astimezone(pages.LONDON):%H:%M} {r.track:<16} {r.id}")
        return 0 if not card.why else 1
    read = pages.parse_race(html, pages.SIGNED_IN_MARK)
    print(f"login: {read.login}; {read.venue!r}; status {read.status!r}"
          + (f"; non-runners {read.non_runners}" if read.non_runners else "")
          + (f"; UNREADABLE: {read.why}" if read.why else ""))
    for t, (b, l) in sorted(read.traps.items()):
        print(f"  trap {t}: back {b}  lay {l}")
    return 0 if read.ok else 1


if __name__ == "__main__":
    sys.exit(main())
