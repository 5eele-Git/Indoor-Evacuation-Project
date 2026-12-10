"""63-scenario benchmark: python bench.py"""
import csv, random, statistics as st, time
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from core import *
import analysis

KINDS = ["smoke", "crowd", "block", "exit"]

def place(w, rng, kind, start):
    if kind == "exit":
        return (kind, rng.choice(sorted(w.exits)))
    ok = {"smoke": ".", "crowd": "D.S", "block": "D."}[kind]
    return (kind, rng.choice(sorted(n for n, t in w.G.nodes(data="tile") if t in ok and n != start)))

def apply(w, kind, at, sev):
    if kind == "exit":
        w.exits[at] = round(1 - sev, 2)
    else:
        w.spread(kind, at, sev, dict(smoke=3, crowd=2, block=0)[kind])

def scenario(i):
    cat = ["single", "multiple", "graded"][i // 21]
    j = i % 21
    seed = 1000 + (i if cat != "graded" else 42 + j // 3)   # graded: 7 setups x 3 levels
    rng = random.Random(seed)
    w = World("ABC"[(j if cat != "graded" else j // 3) % 3])
    rooms = [n for n, t in w.G.nodes(data="tile")
             if t == "." and n[2] in (1, 2, 6) and n[0] == (w.name == "C")]
    start = rng.choice(sorted(rooms))
    assert any(nx.has_path(w.G, start, e) for e in w.exits)
    if cat == "single":
        kind = KINDS[j % 4]
        hz = [(*place(w, rng, kind, start), 1.0 if j % 8 >= 4 else 0.9)]
    elif cat == "multiple":
        hz = [(*place(w, rng, k, start), 0.5) for k in KINDS]
    else:
        sev = [0.3, 0.6, 0.9][j % 3]
        hz = [(*place(w, rng, k, start), sev) for k in ("smoke", "crowd", KINDS[2 + j // 3 % 2])]
    for h in hz:
        apply(w, *h)
    return dict(id=i + 1, cat=cat, seed=seed, world=w, start=start, hazards=hz)

def measure(s, algo, repeats=3):
    w = s["world"]
    runs = [route(w, s["start"], COSTS[algo]) for _ in range(repeats)]
    p = runs[0]["path"]
    row = dict(scenario=s["id"], category=s["cat"], layout=w.name, floors=2 if w.name == "C" else 1,
               seed=s["seed"], algorithm=algo, success=int(p is not None))
    edges = list(zip(p, p[1:])) if p else []
    row["exit"] = p[-1] if p else ""
    row["distance"] = sum(w.G[u][v]["d"] for u, v in edges) if p else ""
    for k in ("smoke", "crowd", "block"):
        row[k] = round(sum(w.edge(u, v)[k] * w.G[u][v]["d"] for u, v in edges), 3) if p else ""
    row["ms"] = round(st.median(r["ms"] for r in runs), 3)
    row["cost_ms"] = round(st.median(r["cost_ms"] for r in runs), 3)
    return row, p

def draw(s, paths, file):
    w = s["world"]; floors = layout(w.name)
    fig, axs = plt.subplots(len(floors), 1, figsize=(8, 4.5 * len(floors)), squeeze=False)
    for f, ax in enumerate(axs[:, 0]):
        img = [[0 if c == "#" else 1 - .8 * max(m.get((f, x, y), 0) for m in w.haz.values())
                for x, c in enumerate(r)] for y, r in enumerate(floors[f])]
        ax.imshow(img, cmap="RdYlGn", vmin=0, vmax=1)
        for n, t in w.G.nodes(data="tile"):
            if n[0] == f and t in "ESD":
                ax.text(n[1], n[2], t, ha="center", va="center", fontsize=8)
        for off, (a, p) in zip((-.15, 0, .15), paths.items()):
            pts = [(n[1] + off, n[2] + off) if n[0] == f else (np.nan, np.nan) for n in p or []]
            if pts:
                ax.plot(*zip(*pts), label=a, color=dict(dijkstra="blue", weighted="orange", fuzzy="black")[a])
        if s["start"][0] == f:
            ax.plot(*s["start"][1:], "mo")
        ax.set_title(f"Scenario {s['id']} ({s['cat']}), floor {f}")
    axs[0, 0].legend(fontsize=7)
    fig.savefig(file, dpi=110); plt.close(fig)

def save(file, rows):
    with open(file, "w", newline="") as f:
        c = csv.DictWriter(f, rows[0].keys()); c.writeheader(); c.writerows(rows)

def main():
    out = Path("results") / time.strftime("%Y%m%d_%H%M%S"); (out / "maps").mkdir(parents=True)
    rows, agree, records, checks = [], [], [], []
    for i in range(63):
        s, paths = scenario(i), {}
        records.append(analysis.record(s))
        for a in COSTS:
            r, paths[a] = measure(s, a); rows.append(r)
            bad = analysis.problems(s, paths[a])
            checks.append(dict(scenario=s["id"], algorithm=a, route_found=int(paths[a] is not None),
                               valid=int(not bad), reasons="; ".join(bad)))
        d, wt, fz = paths.values()
        agree.append(dict(scenario=s["id"], category=s["cat"], dijkstra_vs_weighted=int(d != wt),
                          dijkstra_vs_fuzzy=int(d != fz), weighted_vs_fuzzy=int(wt != fz)))
        draw(s, paths, out / "maps" / f"s{s['id']:02}.png")
    summary = []
    for cat in ("single", "multiple", "graded", "all"):
        for a in COSTS:
            g = [r for r in rows if r["algorithm"] == a and cat in (r["category"], "all")]
            ok = [r for r in g if r["success"]]
            summary.append(dict(category=cat, algorithm=a, success_pct=round(100 * len(ok) / len(g), 1),
                **{k: round(st.mean(r[k] for r in ok), 3)
                   for k in ("distance", "smoke", "crowd", "block", "ms", "cost_ms")}))
    save(out / "results.csv", rows); save(out / "summary.csv", summary); save(out / "disagreement.csv", agree)
    n = len(RULES_A + RULES_B + RULES_TOP) * 3
    save(out / "rule_base.csv", [
        dict(measure="total rules", hierarchical=n, flat_theoretical=3 ** 4),
        dict(measure="max conditions per rule", hierarchical=2, flat_theoretical=4),
        dict(measure="max rules fired", hierarchical=3 * 2 ** 2, flat_theoretical=2 ** 4)])
    analysis.finish(out, records, checks)
    print("invalid:", sum(not c["valid"] for c in checks))
    for r in summary[-3:]:
        print(r)
    print("differ:", {k: sum(a[k] for a in agree) for k in list(agree[0])[2:]}, out)

if __name__ == "__main__":
    main()
