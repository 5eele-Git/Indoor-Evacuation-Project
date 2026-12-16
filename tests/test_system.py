from fastapi.testclient import TestClient
from core import *
from bench import scenario, plausible
from analysis import problems, check_building
from core import make_map
from api import app

def test_buildings_and_routes_valid():
    for n in range(189):
        s = scenario(n % 63, n // 63 + 1)
        assert check_building(s["world"].floors) == []
        assert problems(s, route(s["world"], s["start"], weighted_cost)["path"]) == []

def test_hazards_on_plausible_tiles():
    for i in range(63):
        if 35 <= i < 42:
            continue                           # "cut" scenarios are walls across every route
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
    assert len(w.adj) < 0.9 * w.G.number_of_nodes()

def test_every_room_is_sealed_with_one_door():
    for seed in range(1, 41):
        for size in range(3):
            m = make_map(seed, size)
            for f, g in enumerate(m["floors"]):
                R = nx.Graph()
                for n in (r for r in m["rooms"] if r[0] == f):
                    R.add_node(n)
                    for d in ((1, 0), (0, 1)):
                        if (f, n[1] + d[0], n[2] + d[1]) in m["rooms"]:
                            R.add_edge(n, (f, n[1] + d[0], n[2] + d[1]))
                for room in nx.connected_components(R):
                    doors = set()
                    for _, x, y in room:
                        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                            c = g[y + dy][x + dx]
                            assert (f, x + dx, y + dy) in room or c in "#D", (seed, size, x, y)
                            if c == "D": doors.add((x + dx, y + dy))
                    assert len(doors) == 1, (seed, size, doors)

def test_locked_doors_never_cut_off_all_exits():
    from bench import reachable
    for n in range(63):
        s = scenario(n, 2)
        assert reachable(s["world"], s["start"]) or not s["world"].locked

def test_stacking_option_places_kinds_together():
    import bench
    old = bench.STACK
    bench.STACK = dict(chance=1.0, kinds=("smoke", "crowd"), categories=("multiple",))
    try:
        h = {k: at for k, at, _ in bench.scenario(21)["hazards"]}
        assert h["smoke"] == h["crowd"]
    finally:
        bench.STACK = old

def test_placement_modes():
    for s in (1, 2, 3):
        c = scenario(37, s); w = c["world"]                   # multiple, "cut" group
        H = w.G.subgraph(set(w.G) - {at for k, at, _ in c["hazards"] if k != "exit"})
        assert not any(e in H and c["start"] in H and nx.has_path(H, c["start"], e) for e in w.exits)

def test_hazards_start_clear_and_never_seal():
    from bench import sound
    for n in range(189):
        s = scenario(n % 63, n // 63 + 1); w = s["world"]
        if 35 <= n % 63 < 42:
            continue                                   # the wall group is meant to cross every route
        hop = nx.single_source_shortest_path_length(w.G, s["start"])
        assert all(sound(w, s["start"], k, at, hop) for k, at, _ in s["hazards"] if k != "exit")

def test_every_scenario_has_a_real_way_out():
    for n in range(189):
        s = scenario(n % 63, n // 63 + 1); w = s["world"]
        shut = w.locked | {t for t, v in w.haz["block"].items() if v >= 1}
        H = w.G.subgraph(set(w.G) - shut)
        assert any(w.exits[e] > 0 and e in H and nx.has_path(H, s["start"], e) for e in w.exits), n
