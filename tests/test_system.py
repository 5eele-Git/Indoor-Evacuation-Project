from fastapi.testclient import TestClient
from core import *
from bench import scenario, plausible
from analysis import problems, check_building
from api import app

def test_buildings_and_routes_valid():
    for n in range(189):
        s = scenario(n % 63, n // 63 + 1)
        assert check_building(s["world"].floors) == []
        assert problems(s, route(s["world"], s["start"], weighted_cost)["path"]) == []

def test_hazards_on_plausible_tiles():
    for i in range(63):
        s = scenario(i)
        tiles, _ = plausible(s["world"], s["start"])
        assert all(at in tiles for k, at, _ in s["hazards"] if k != "exit")

def test_fuzzy_monotonic_on_each_input():
    base = dict(smoke=0, crowd=0, block=0, exit=1)
    for k in base:
        v = [fuzzy_cost(1, {**base, k: (1 - x / 4 if k == "exit" else x / 4)}) for x in range(5)]
        assert all(b >= a - 1e-9 for a, b in zip(v, v[1:])), (k, v)

def test_api():
    c = TestClient(app)
    assert c.get("/scenario/1?s=3").status_code == 200 and c.get("/scenario/64").status_code == 404
    assert set(c.get("/differences?s=1").json()) == {"any", "weighted_fuzzy"}

def test_compressed_weighted_cost_matches_tile_graph():
    for i in range(0, 63, 3):
        s = scenario(i); w = s["world"]
        shut = w.locked | {n for n, v in w.haz["block"].items() if v >= 1}
        H = w.G.subgraph(set(w.G) - shut)
        ref = min(nx.dijkstra_path_length(H, s["start"], e, weight=lambda u, v, d: weighted_cost(d["d"], w.edge(u, v)))
                  for e, v in w.exits.items() if v > 0 and nx.has_path(H, s["start"], e))
        assert abs(route(w, s["start"], weighted_cost)["cost"] - ref) < 1e-6

def test_compression_shrinks_graph():
    s = scenario(0); w = s["world"]; w.compress(s["start"])
    assert len(w.adj) < 0.8 * w.G.number_of_nodes()
