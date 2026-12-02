"""The hand-off: what the reader writes (`dogsreader/handoff.py`) is what the Hub's live dogs
service reads (`hub/puntmore_hub/dogslive/betfair.py`), and nothing old, signed out or not live
gets through as a price."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from dogsreader import handoff, pages
from dogsreader.tests.conftest import fixture
from puntmore_hub.dogslive import service
from puntmore_hub.dogslive.betfair import BetfairFileSource
from puntmore_hub.dogslive.source import focus

NOW = datetime(2026, 12, 1, 10, 59, 0, tzinfo=timezone.utc)


@pytest.fixture
def card():
    return pages.parse_card(fixture("card-today-0945.html"), NOW.date()).races


@pytest.fixture
def read():
    return pages.parse_race(fixture("race-1101-sheffield-approaching.html"))


def write(path, card, read, *, at=NOW, signed_in=True, why=None, focus_race=None, card_at=NOW):
    doc = handoff.live_doc(at, signed_in=signed_in, card=card, card_read_at=card_at,
                           focus=focus_race or card[0], read=read, read_at=at, why=why)
    handoff.write_json(path, doc)
    return doc


def test_a_live_read_reaches_the_hub_as_a_betfair_snapshot(tmp_path, card, read):
    path = tmp_path / "live.json"
    write(path, card, read)
    src = BetfairFileSource(path)
    races = src.card(NOW)
    assert len(races) == 102
    race = focus(races, NOW)
    assert race.id == "1.266268675"                    # the Hub's focus is the reader's
    snap = src.read(race.id, NOW + timedelta(seconds=1))
    assert snap is not None and snap.source == "betfair"
    assert snap.traps[1] == (4.1, 4.4) and snap.priced_at == NOW
    payload = service.build_payload(snap, races)
    assert payload["source"] == "betfair"             # the page's "Dummy prices" label is off
    assert payload["race"] == next(r for r in payload["races"] if r["id"] == race.id)
    assert all(v > 1 for v in payload["fair"].values())


def test_signed_out_prices_never_leave_the_reader(tmp_path, card, read):
    path = tmp_path / "live.json"
    doc = write(path, card, read, signed_in=False)
    assert doc["focus"]["live"] is False and doc["focus"]["traps"] == []
    assert BetfairFileSource(path).read(card[0].id, NOW) is None


def test_the_hub_refuses_a_signed_out_file_even_with_prices_in_it(tmp_path, card, read):
    path = tmp_path / "live.json"
    doc = write(path, card, read)
    doc["signed_in"] = False                         # a file that should never exist
    handoff.write_json(path, doc)
    assert BetfairFileSource(path).read(card[0].id, NOW) is None


@pytest.mark.parametrize("late_s,ok", [(0, True), (3, True), (3.5, False), (60, False)])
def test_an_old_file_is_no_price(tmp_path, card, read, late_s, ok):
    path = tmp_path / "live.json"
    write(path, card, read)
    assert (BetfairFileSource(path).read(card[0].id, NOW + timedelta(seconds=late_s)) is not None) is ok


def test_a_race_not_live_is_no_price_and_says_why(tmp_path, card, read, caplog):
    path = tmp_path / "live.json"
    doc = write(path, card, read, why="race status 'OFF' not yet seen; prices not read")
    assert doc["focus"]["live"] is False and doc["focus"]["traps"] == []
    caplog.set_level("INFO")
    assert BetfairFileSource(path).read(card[0].id, NOW) is None
    assert "not yet seen" in caplog.text


def test_the_hubs_race_must_be_the_readers(tmp_path, card, read):
    path = tmp_path / "live.json"
    write(path, card, read)
    assert BetfairFileSource(path).read(card[1].id, NOW) is None


def test_an_old_card_is_no_card(tmp_path, card, read):
    path = tmp_path / "live.json"
    write(path, card, read, card_at=NOW - timedelta(hours=1))
    assert BetfairFileSource(path).card(NOW) == []


def test_no_file_is_nothing(tmp_path):
    src = BetfairFileSource(tmp_path / "missing.json")
    assert src.card(NOW) == [] and src.read("1.2", NOW) is None


def test_the_write_is_atomic(tmp_path, card, read):
    path = tmp_path / "live.json"
    write(path, card, read)
    write(path, card, read, at=NOW + timedelta(seconds=1))
    assert [p.name for p in tmp_path.iterdir()] == ["live.json"]
