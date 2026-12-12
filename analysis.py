"""Validation, reproducibility records, statistics and charts."""
import json, platform, sys
import pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import core

import numpy as np
METRICS = ["distance", "smoke", "crowd", "block", "ms", "cost_ms"]

def problems(s, path):
    """Return a list of reasons a scenario or route is invalid (empty = valid)."""
    w, bad = s["world"], []
    if any(not 0 <= v <= 1 for m in w.haz.values() for v in m.values()):
        bad.append("hazard out of range")
    if any(not 0 <= v <= 1 for v in w.exits.values()):
        bad.append("integrity out of range")
    if path:
        if path[0] != s["start"]: bad.append("wrong start")
        if w.exits.get(path[-1], 0) <= 0: bad.append("not a working exit")
        if any(not w.G.has_edge(u, v) for u, v in zip(path, path[1:])): bad.append("illegal move")
        if any(w.haz["block"].get(n, 0) >= 1 for n in path[1:]): bad.append("through blockage")
        if w.locked & set(path): bad.append("through locked door")
    return bad

def check_building(floors):
    """Doors join two spaces, stairs line up, every walkable tile reaches an exit."""
    bad, G = [], core.nx.Graph()
    for f, g in enumerate(floors):
        for y, row in enumerate(g):
            for x, c in enumerate(row):
                if c == "#":
                    continue
                G.add_node((f, x, y), t=c)
                if c == "D" and not ((g[y-1][x] != "#" != g[y+1][x] and g[y][x-1] == g[y][x+1] == "#") or
                                    (g[y][x-1] != "#" != g[y][x+1] and g[y-1][x] == g[y+1][x] == "#")):
                    bad.append(f"bad door {f, x, y}")
                if c == "S" and not any(0 <= o < len(floors) and floors[o][y][x] == "S" for o in (f-1, f+1)):
                    bad.append(f"unmatched stair {f, x, y}")
    for f, x, y in list(G):
        for n in ((f, x+1, y), (f, x, y+1)):
            if n in G: G.add_edge((f, x, y), n)
        if G.nodes[f, x, y]["t"] == "S" and (f+1, x, y) in G and G.nodes[f+1, x, y]["t"] == "S":
            G.add_edge((f, x, y), (f+1, x, y))
    reach = set()
    for part in core.nx.connected_components(G):
        if any(G.nodes[n]["t"] == "E" for n in part): reach |= part
    if len(reach) < len(G): bad.append("tiles cannot reach an exit")
    return bad

def record(s):
    w = s["world"]
    return dict(id=s["id"], category=s["cat"], seed=s["seed"], layout=w.size, grid=w.floors, set=s["set"],
                start=s["start"], locked=[list(n) for n in w.locked], nodes=w.G.number_of_nodes(), edges=w.G.number_of_edges(),
                exits=[[e, v] for e, v in w.exits.items()],
                hazards={k: [[n, v] for n, v in m.items()] for k, m in w.haz.items()})

def graded_fluctuation(df):
    """Per graded setup: route cost at three severities. rise_pct and cv are scale-free."""
    g, out = df[(df.category == "graded") & (df.success == 1)], []
    for (st, setup, a), x in g.groupby(["set", "setup", "algorithm"]):
        c = x.sort_values("severity").cost.astype(float).tolist()
        if len(c) == 3:
            out.append(dict(set=st, setup=setup, algorithm=a, light=c[0], moderate=c[1], heavy=c[2],
                            rise_pct=round(100 * (c[2] - c[0]) / c[0], 1), cv=round(float(np.std(c) / np.mean(c)), 3)))
    return pd.DataFrame(out)

def finish(out, scenarios, checks):
    (out / "scenarios.json").write_text(json.dumps(scenarios))
    pd.DataFrame(checks).to_csv(out / "validation.csv", index=False)
    meta = dict(python=sys.version, machine=platform.platform(), processor=platform.processor(),
                stair_cost=core.STAIR_COST, exit_zone=core.EXIT_ZONE, K=core.K, weights=core.WEIGHTS,
                membership=core.IN, outputs=core.OUT5,
                rules=[core.RULES_A, core.RULES_B, core.RULES_TOP], timing="median of 3 runs per scenario")
    (out / "run_info.json").write_text(json.dumps(meta, indent=2))
    df = pd.read_csv(out / "results.csv")
    ok = df[df.success == 1]
    stats = ["mean", "median", "std", "min", "max"]
    ok.groupby("algorithm")[METRICS].agg(stats).round(3).to_csv(out / "overall_stats.csv")
    ok.groupby(["floors", "algorithm"])[METRICS].mean().round(3).to_csv(out / "floor_comparison.csv")
    (df.groupby(["category", "algorithm"]).success.mean() * 100).to_csv(out / "success_rate.csv")
    wide = df.assign(exit=df.exit.fillna("none")).pivot(index="scenario", columns="algorithm", values="exit")
    pairs = [("dijkstra", "weighted"), ("dijkstra", "fuzzy"), ("weighted", "fuzzy")]
    pd.DataFrame([dict(pair=f"{a} vs {b}", different_exit_pct=round(100 * (wide[a] != wide[b]).mean(), 1))
                  for a, b in pairs]).to_csv(out / "exit_disagreement.csv", index=False)
    for m in METRICS:
        ax = ok.pivot_table(index="category", columns="algorithm", values=m).plot.bar(rot=0)
        unit = "ms" if m.endswith("ms") else "tiles" if m == "distance" else "exposure (value x distance)"
        ax.set(title=f"Mean {m} by scenario category", ylabel=unit)
        ax.figure.tight_layout(); ax.figure.savefig(out / f"chart_{m}.png", dpi=200); plt.close(ax.figure)
