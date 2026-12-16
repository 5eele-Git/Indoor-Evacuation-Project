"""Extra experiments. python experiments.py scaling | weights | stability | all
Settings are fixed here in advance and are never tuned on the benchmark."""
import sys, time
from pathlib import Path
import pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import core
from bench import *

OUT = Path("results") / ("experiments_" + time.strftime("%Y%m%d_%H%M%S"))
OUT.mkdir(parents=True)

def show(name, df):
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"\n{name}\n{df.to_string(index=False)}")

def tree(vals):
    """Generic fuzzy tree for n hazards: pairs are merged with the severity rules (RULES_A)."""
    v = list(vals)
    while len(v) > 1:
        v = [module(v[i], v[i + 1], RULES_A, OUT3_X)[0] if i + 1 < len(v) else v[i] for i in range(0, len(v), 2)]
    return v[0]

def scaling():
    rows = []
    for n in (4, 8, 16):
        lo, hi = tree([0] * n), tree([1] * n)
        models = {"weighted additive": lambda h: 1 + sum(h),
                  "weighted average": lambda h: 1 + core.K * sum(h) / len(h),
                  "fuzzy tree": lambda h: 1 + core.K * max(0, tree(h) - lo) / (hi - lo)}
        for name, f in models.items():
            for sev in (0.5, 0.8):
                rows.append(dict(hazards=n, model=name, severity=sev, alone=round(f([sev] + [0] * (n - 1)), 2),
                                 others_at_0_3=round(f([sev] + [0.3] * (n - 1)), 2),
                                 max_possible=round(f([1] * n), 2)))
    show("scaling_one_severe_hazard", pd.DataFrame(rows))

def routes(algo, ids):
    out = {}
    for i in ids:
        s = scenario(i); out[i] = tuple(route(s["world"], s["start"], COSTS[algo])["path"] or ())
    return out

def weights():
    ids, rows, pts = range(63), [], []
    base = dict(core.WEIGHTS)
    try:
        for label, algo, k in [("dijkstra", "dijkstra", 1)] + [(f"weighted x{k}", "weighted", k) for k in (0.5, 1, 2, 4)] + [("fuzzy", "fuzzy", 1)]:
            for n in base: core.WEIGHTS[n] = base[n] * k
            r = [measure(scenario(i), algo, 1)[0] for i in ids]
            d = pd.DataFrame(r); d = d[d.success == 1]
            rows.append(dict(model=label, distance=d.distance.mean(), smoke=d.smoke.mean(), crowd=d.crowd.mean(),
                             block=d.block.mean(), total_exposure=(d.smoke + d.crowd + d.block).mean()))
    finally:
        core.WEIGHTS.update(base)
    df = pd.DataFrame(rows).round(3); show("weight_sweep", df)
    plt.figure(figsize=(6, 4))
    for _, r in df.iterrows(): plt.scatter(r.distance, r.total_exposure); plt.annotate(r.model, (r.distance, r.total_exposure), fontsize=8)
    plt.xlabel("Mean route distance (tiles)"); plt.ylabel("Mean total exposure (hazard x distance)")
    plt.title("Exposure against distance as the weighted model's weights change"); plt.tight_layout()
    plt.savefig(OUT / "weight_sweep.png", dpi=200); plt.close()

def stability():
    ids, rows = range(63), []
    inbase = [tuple(p) for p in core.IN]
    def set_fuzzy(f, groups):
        core.IN[:] = [tuple(v if v in (0, 1) or g not in groups else v * f for v in p) for g, p in enumerate(inbase)]
        core.OUT3_X[:] = [trap(X, *p) for p in core.IN]
        core.BEST = infer(dict(smoke=0, block=0, crowd=0, exit=1))[0]; core.WORST = infer(dict(smoke=1, block=1, crowd=1, exit=0))[0]
    base_w = dict(core.WEIGHTS)
    try:
        for model in ("weighted", "fuzzy"):
            ref = routes(model, ids)
            variants = [("all", f) for f in (0.9, 1.1)]
            variants += [(g, f) for g in (list(base_w) if model == "weighted" else ["low", "medium", "high"]) for f in (0.9, 1.1)]
            for g, f in variants:
                if model == "weighted":
                    for n in base_w: core.WEIGHTS[n] = base_w[n] * (f if g in ("all", n) else 1)
                else:
                    set_fuzzy(f, {0, 1, 2} if g == "all" else {["low", "medium", "high"].index(g)})
                new = routes(model, ids)
                rows.append(dict(model=model, changed=g, factor=f, routes_changed_pct=round(100 * sum(new[i] != ref[i] for i in ids) / 63, 1)))
    finally:
        core.WEIGHTS.update(base_w); set_fuzzy(1, set())
    show("stability_plus_minus_10pct", pd.DataFrame(rows))

if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    for name, fn in (("scaling", scaling), ("weights", weights), ("stability", stability)):
        if which in (name, "all"): fn()
    print("\nsaved to", OUT)
