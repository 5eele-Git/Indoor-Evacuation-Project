from fastapi.testclient import TestClient
from core import *
from bench import scenario
from analysis import problems
from api import app

def test_every_route_valid():
    for i in range(63):
        s = scenario(i)
        for c in (dist_cost, weighted_cost):
            assert problems(s, route(s["world"], s["start"], c)["path"]) == []

def test_all_layouts_connected():
    for n in "ABC":
        assert nx.is_connected(build(n))

def test_upper_floor_uses_stairs():
    path = route(World("C"), (1, 2, 1), dist_cost)["path"]
    assert {n[0] for n in path} == {0, 1}

def test_hazard_does_not_cross_wall():
    w = World("A"); w.spread("smoke", (0, 3, 1), 1.0, 2)   # wall at x=4
    assert (0, 5, 1) not in w.haz["smoke"]

def test_fuzzy_monotonic_on_each_input():
    base = dict(smoke=0, crowd=0, block=0, exit=1)
    for k in base:
        vals = [fuzzy_cost(1, {**base, k: (1 - x / 4 if k == "exit" else x / 4)}) for x in range(5)]
        assert all(b >= a - 1e-9 for a, b in zip(vals, vals[1:])), (k, vals)

def test_api():
    c = TestClient(app)
    assert c.get("/scenario/1").status_code == 200 and c.get("/scenario/64").status_code == 404
