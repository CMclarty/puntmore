"""The real price source: the Betfair reader's hand-off file, read on the Hub (stdlib only). A
price reaches the page only from a fresh, signed-in, live read of the Hub's own race in focus."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from puntmore_hub.dogslive import service
from puntmore_hub.dogslive.betfair import BetfairFileSource
from puntmore_hub.dogslive.source import DummySource, focus

NOW = datetime(2026, 12, 1, 10, 59, 0, tzinfo=timezone.utc)
R1 = {"id": "1.266268675", "track": "Sheffield", "off": "2026-12-01T11:01:00+00:00"}
R2 = {"id": "1.266282088", "track": "Newcastle", "off": "2026-12-01T11:09:00+00:00"}
TRAPS = [{"trap": 1, "back": 4.1, "lay": 4.4}, {"trap": 2, "back": 4.1, "lay": 4.4},
         {"trap": 3, "back": 7.0, "lay": 7.8}, {"trap": 4, "back": 6.0, "lay": 6.4},
         {"trap": 5, "back": 10.5, "lay": 12.0}, {"trap": 6, "back": 6.8, "lay": None}]


def doc(**kw):
    at = NOW.isoformat()
    d = {"v": 1, "source": "betfair", "written_at": at, "signed_in": True, "card": [R1, R2],
         "card_read_at": at,
         "focus": {**R1, "read_at": at, "live": True, "why": None, "traps": TRAPS}}
    focus_kw = kw.pop("focus", {})
    d.update(kw)
    d["focus"] = None if focus_kw is None else {**d["focus"], **focus_kw}
    return d


@pytest.fixture
def path(tmp_path):
    return tmp_path / "live.json"


def put(path, d):
    path.write_text(json.dumps(d))
    return BetfairFileSource(path)


def test_a_fresh_signed_in_live_read_is_a_snapshot(path):
    src = put(path, doc())
    card = src.card(NOW)
    race = focus(card, NOW)
    assert race.id == R1["id"] and race.track == "Sheffield"
    snap = src.read(race.id, NOW + timedelta(seconds=2))
    assert snap.source == "betfair" and snap.race == race
    assert snap.traps[1] == (4.1, 4.4) and snap.traps[6] == (6.8, None)
    p = service.build_payload(snap, card)
    assert p["source"] == "betfair"            # the page shows no "Dummy prices" label
    assert p["race"] == p["races"][0]


@pytest.mark.parametrize("change", [
    {"signed_in": False},
    {"signed_in": None},
    {"focus": {"live": False, "why": "suspended"}},
    {"focus": {"id": R2["id"]}},
    {"focus": {"traps": []}},
    {"focus": {"read_at": (NOW - timedelta(seconds=10)).isoformat()}},
    {"written_at": (NOW - timedelta(seconds=4)).isoformat()},
    {"focus": {"traps": [{"trap": 1, "back": 5.0, "lay": 4.0}]}},       # lay under back
    {"focus": {"traps": [{"trap": 7, "back": 5.0, "lay": None}]}},
    {"focus": {"traps": [{"trap": 1, "back": "5", "lay": None}]}},
    {"focus": {"traps": TRAPS[:4]}},                                          # four runners
    {"focus": {"traps": TRAPS[:5] + [{"trap": 6, "back": None, "lay": None}]}},
    {"focus": {"traps": TRAPS[:5] + [{"trap": 6, "back": None, "lay": 7.4}]}},
    {"focus": {"traps": TRAPS[:5] + [{"trap": 6, "back": 6.8, "lay": 6.8}]}},  # lay not above back
    {"focus": {"traps": TRAPS[:5] + [{"trap": 6, "back": 6.7, "lay": None}]}},  # 6.7: not a tick
    {"focus": {"traps": TRAPS[:5] + [{"trap": 6, "back": 1001, "lay": None}]}},
    {"v": 2},
    {"source": "dummy"},
    {"focus": None},
])
def test_anything_less_is_no_price(path, change):
    assert put(path, doc(**change)).read(R1["id"], NOW) is None


def test_five_runners_are_enough():
    assert put_ok(TRAPS[:5])


def put_ok(traps, tmp=None):
    import tempfile
    from pathlib import Path
    p = Path(tempfile.mkdtemp()) / "live.json"
    return put(p, doc(focus={"traps": traps})).read(R1["id"], NOW) is not None


def test_the_ladder():
    from puntmore_hub.dogslive.betfair import on_ladder
    assert all(on_ladder(x) for x in (1.01, 1.99, 2.02, 3.05, 4.1, 6.2, 10.5, 21, 32, 55, 110, 1000))
    assert not any(on_ladder(x) for x in (1.0, 2.01, 3.01, 4.05, 6.1, 10.2, 20.5, 31, 52, 105, 1010))


def test_a_missing_or_broken_file_is_nothing(path):
    src = BetfairFileSource(path)
    assert src.card(NOW) == [] and src.read(R1["id"], NOW) is None
    path.write_text("{not json")
    assert src.card(NOW) == [] and src.read(R1["id"], NOW) is None


def test_an_old_card_is_no_card(path):
    assert put(path, doc(card_read_at=(NOW - timedelta(hours=1)).isoformat())).card(NOW) == []


def test_the_reason_is_logged_once_per_change(path, caplog):
    caplog.set_level("INFO")
    src = put(path, doc(signed_in=False))
    for _ in range(5):
        src.read(R1["id"], NOW)
    assert caplog.text.count("not signed in") == 1


def test_nothing_is_posted_while_the_reader_has_nothing_live(path, cfg):
    on = cfg.with_overrides(dogslive=True, render_http="https://render.example/", render_api_key="k")
    src = put(path, doc(signed_in=False))
    posts = []
    service.run(on, src, post=lambda c, p: posts.append(p) or (200, None), sleep=lambda s: None,
                clock=lambda: 0.0, now=lambda: NOW, passes=3)
    assert posts == []
    src = put(path, doc())
    service.run(on, src, post=lambda c, p: posts.append(p) or (200, None), sleep=lambda s: None,
                clock=lambda: 0.0, now=lambda: NOW, passes=1)
    assert len(posts) == 1 and posts[0]["source"] == "betfair"


def test_the_source_is_chosen_by_a_setting_the_dummy_by_default(cfg, tmp_path):
    assert cfg.dogslive_source == "dummy"
    assert isinstance(service.make_source(cfg), DummySource)
    src = service.make_source(cfg.with_overrides(dogslive_source="betfair", dogsreader_file=tmp_path / "x.json"))
    assert isinstance(src, BetfairFileSource) and src.path == tmp_path / "x.json"
    assert service.make_source(cfg.with_overrides(dogslive_source="nonsense")) is None


def test_an_unknown_source_posts_nothing_and_says_so(cfg, caplog):
    on = cfg.with_overrides(dogslive=True, render_http="https://render.example/", render_api_key="k",
                            dogslive_source="nonsense")
    assert service.main(on) == 0
    assert "not a price source" in caplog.text


@pytest.mark.parametrize("value,want", [(None, "dummy"), ("betfair", "betfair"), ("BETFAIR", "betfair"),
                                        ("", "dummy")])
def test_the_setting_is_read_from_the_env(tmp_path, value, want):
    import os
    from pathlib import Path
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PUNTMORE_DOGSLIVE", "PUNTMORE_DOGSREADER"))}
    env["PUNTMORE_HUB_ROOT"] = str(tmp_path)          # no real .env is read
    env["PYTHONPATH"] = str(Path(service.__file__).resolve().parents[2])
    if value is not None:
        env["PUNTMORE_DOGSLIVE_SOURCE"] = value
    out = subprocess.run([sys.executable, "-c", "from puntmore_hub.config import settings as s; "
                          "print(s.dogslive_source); print(s.dogsreader_file)"],
                         env=env, capture_output=True, text=True, check=True).stdout.split()
    assert out[0] == want
    assert out[1].endswith("dogsreader/data/live.json")


def test_the_hub_source_is_stdlib_only():
    import ast
    import pathlib
    src = pathlib.Path(service.__file__).with_name("betfair.py").read_text()
    mods = {n.module or "" for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)}
    mods |= {a.name for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Import) for a in n.names}
    assert mods <= {"__future__", "json", "logging", "datetime", "pathlib", "typing", "source"}
