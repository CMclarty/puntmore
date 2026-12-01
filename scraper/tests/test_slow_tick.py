"""A slow pass of the loop says where its time went (runner.slow_tick)."""
from scraper import runner
from scraper.runner import Runner, _step, slow_tick


def _runner():
    r = Runner.__new__(Runner)
    r.spent, r._inner = {}, []
    return r


def test_quick_tick_says_nothing():
    assert slow_tick({"bb-saves: read": 40.0}, 59.9) is None


def test_slow_tick_names_longest_steps_first_and_the_rest():
    said = slow_tick({"bb-saves: read": 41.2, "chelsea-v-crystal-palace-1: load": 200.4,
                      "requests": 0.3}, 300.0)
    assert said == ("slow tick: 300 s - chelsea-v-crystal-palace-1: load 200 s, "
                    "bb-saves: read 41 s, the rest 58 s")


def test_slow_tick_keeps_to_six_steps():
    said = slow_tick({f"job{i}: read": 10.0 + i for i in range(8)}, 200.0)
    assert said.count(": read") == 6 and "job7: read 17 s" in said and "job0" not in said
    assert said.endswith("the rest 113 s")


def test_step_inside_a_step_is_counted_once(monkeypatch):
    clock = iter([0.0, 10.0, 40.0, 100.0])
    monkeypatch.setattr(runner.time, "monotonic", lambda: next(clock))
    r = _runner()
    with r._timed("requests"):
        with r._timed("ask:1:2: load"):
            pass
    assert r.spent == {"ask:1:2: load": 30.0, "requests": 70.0}
    assert r._inner == []


def test_step_time_counted_when_the_step_raises(monkeypatch):
    clock = iter([0.0, 5.0])
    monkeypatch.setattr(runner.time, "monotonic", lambda: next(clock))
    r = _runner()
    try:
        with r._timed("bb-saves: read"):
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    assert r.spent == {"bb-saves: read": 5.0} and r._inner == []


def test_step_name_is_job_or_last_part_of_the_path_without_query():
    assert _step("bb-saves") == "bb-saves"
    assert _step("ask:20261201-1:3") == "ask:20261201-1:3"
    assert _step("https://www.paddypower.com/football/x/chelsea-v-crystal-palace-36348365?tab=a") \
        == "chelsea-v-crystal-palace-36348365"
