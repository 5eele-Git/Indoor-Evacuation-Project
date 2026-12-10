from core import *
from bench import scenario

def test_63_reproducible():
    s = [scenario(i) for i in range(63)]
    assert [sum(x["cat"] == c for x in s) for c in ("single", "multiple", "graded")] == [21] * 3
    assert s[50]["hazards"] == scenario(50)["hazards"]

def test_graded_only_severity_changes():
    a, b = scenario(42), scenario(44)
    assert a["start"] == b["start"] and [h[:2] for h in a["hazards"]] == [h[:2] for h in b["hazards"]]

def test_exit_neutral_depends_on_crowd_only():
    for c in (0, .35, .7, 1):
        _, t = module(c, 1.0, RULES_B, OUT3_X)
        assert all(j == 2 for _, j, _, _ in t["fired"])

def test_costs_and_failed_exits():
    clear = dict(smoke=0, crowd=0, block=0, exit=1)
    assert abs(fuzzy_cost(1, clear) - 1) < 1e-9
    w = World("B"); first, second = sorted(w.exits); w.exits[first] = 0
    assert route(w, (0, 2, 1), dist_cost)["path"][-1] == second
    w.exits[second] = 0
    assert route(w, (0, 2, 1), fuzzy_cost)["path"] is None
