from core import *
from bench import scenario, reachable

def test_reproducible_and_balanced():
    s = [scenario(i) for i in range(63)]
    assert [sum(x["cat"] == c for x in s) for c in ("single", "multiple", "graded")] == [21] * 3
    a, b = scenario(50, 2), scenario(50, 2)
    assert a["hazards"] == b["hazards"] and a["world"].floors == b["world"].floors

def test_graded_only_severity_changes():
    a, b = scenario(42), scenario(44)
    assert a["start"] == b["start"] and a["world"].locked == b["world"].locked
    assert [h[:2] for h in a["hazards"]] == [h[:2] for h in b["hazards"]]

def test_exit_neutral_depends_on_crowd_only():
    for c in (0, .35, .7, 1):
        _, t = module(c, 1.0, RULES_B, OUT3_X)
        assert all(j == 2 for _, j, _, _ in t["fired"])

def test_exits_and_locked_doors():
    for k in range(3):
        for i in range(63):
            w = scenario(i, k + 1)["world"]
            assert 2 <= len(w.exits) <= 3
    s = scenario(0); w = s["world"]; w.locked = set(w.G) - {s["start"]}
    assert not reachable(w, s["start"]) and route(w, s["start"], dist_cost)["path"] is None
