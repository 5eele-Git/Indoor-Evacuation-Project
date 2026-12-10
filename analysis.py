"""Validation, reproducibility records, statistics and charts."""
import json, platform, sys
import pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import core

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
    return bad

def record(s):
    w = s["world"]
    return dict(id=s["id"], category=s["cat"], seed=s["seed"], layout=w.name, grid=core.layout(w.name),
                start=s["start"], nodes=w.G.number_of_nodes(), edges=w.G.number_of_edges(),
                exits=[[e, v] for e, v in w.exits.items()],
                hazards={k: [[n, v] for n, v in m.items()] for k, m in w.haz.items()})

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
    for m in METRICS:
        ax = ok.pivot_table(index="category", columns="algorithm", values=m).plot.bar(rot=0)
        unit = "ms" if m.endswith("ms") else "tiles" if m == "distance" else "exposure (value x distance)"
        ax.set(title=f"Mean {m} by scenario category", ylabel=unit)
        ax.figure.tight_layout(); ax.figure.savefig(out / f"chart_{m}.png", dpi=200); plt.close(ax.figure)
