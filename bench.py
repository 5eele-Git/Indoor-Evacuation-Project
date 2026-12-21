"""63-scenario benchmark: python bench.py"""
import csv, random, sys, statistics as st, time
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from core import *
import analysis
import pandas as pd

KINDS = ["smoke", "crowd", "block", "exit"]
# Hazard stacking (experiment 3). chance 0 = off, 1 = guaranteed. kinds are placed on the same spot
# (an "exit" in kinds damages the exit nearest the start and the others go beside it).
# Where hazards go, per group of 7 scenarios within each category of 21:
#   random = anywhere plausible | path = on the distance-only route | middle = on that route's centre
#   cut    = a wall of hazards that every route must cross (multiple only)
PLACEMENT = dict(single=("random", "path", "middle"), multiple=("random", "path", "cut"), graded=("path",))
STACK = dict(chance=0.0, kinds=("crowd", "exit"), categories=("multiple",))

LOCKS_ON = False # off by default, doesnt really serve much purpose besides adding complexity, gives doors a chance to be locked, but the evacuee can still reach an exit

DETOUR = 6   # tiles longer than the shortest way to an exit still counts as plausible

def plausible(w, start):
    """Tiles on any near-shortest way to any exit. Uses the bare building, no cost model."""
    ds = nx.single_source_dijkstra_path_length(w.G, start, weight="d")
    tiles = set()
    for e in w.exits:
        de = nx.single_source_dijkstra_path_length(w.G, e, weight="d")
        tiles |= {n for n in w.G if ds[n] + de[n] <= ds[e] + DETOUR}
    return tiles, ds

RADIUS = dict(smoke=3, crowd=2, block=0)

def bypass(w, start, banned):
    """Can the evacuee still reach a working exit without touching the banned tiles?"""
    H = w.G.subgraph(set(w.G) - banned)
    return start in H and any(e in H and w.exits[e] > 0 and nx.has_path(H, start, e) for e in w.exits)

def sound(w, start, kind, at, hop):
    """A hazard must start a few tiles away from the evacuee and must not seal the only way out."""
    return hop[at] > max(2, RADIUS[kind]) and bypass(w, start, {at})

def place(w, rng, kind, start):
    tiles, ds = plausible(w, start)
    if kind == "exit":
        return (kind, rng.choice(sorted(w.exits, key=ds.get)[:2]))
    ok = {"smoke": ".", "crowd": "D.S", "block": "D."}[kind]
    pool, hop = sorted(n for n in tiles if w.G.nodes[n]["tile"] in ok and ds[n] > 1), ds
    for _ in range(40):                      # first draw is unchanged; only unsafe draws are re-drawn
        at = rng.choice(pool)
        if sound(w, start, kind, at, hop):
            break
    return (kind, at)

def apply(w, kind, at, sev):
    if kind == "exit":
        w.exits[at] = round(1 - sev, 2)
    else:
        w.spread(kind, at, sev, dict(smoke=3, crowd=2, block=0)[kind])

def stack(w, rng, hz, start):
    kinds, (tiles, ds) = STACK["kinds"], plausible(w, start)
    sev = {k: v for k, _, v in hz}
    e = min(w.exits, key=ds.get)
    if "exit" in kinds:
        anchor = rng.choice(sorted(t for t in w.zone[e] if t != start and w.G.nodes[t]["tile"] in ".D"))
    else:
        anchor = place(w, rng, kinds[0], start)[1]
    return [h for h in hz if h[0] not in kinds] + [(k, e if k == "exit" else anchor, sev.get(k, 0.5)) for k in kinds]

ALLOWED = {"smoke": ".", "crowd": "D.S", "block": "D."}

def along(w, rng, start, kinds, sevs, path, middle=False):
    """Hazards on tiles of the distance-only route, kept clear of the start and never sealing the way out."""
    out, hop = [], nx.single_source_shortest_path_length(w.G, start)
    for k, sv in zip(kinds, sevs):
        if k == "exit":
            out.append((k, path[-1], sv)); continue
        r = RADIUS[k]
        cand = [t for t in path[1:-1] if hop[t] > max(2, r)]
        cand = [t for t in cand if w.G.nodes[t]["tile"] in ALLOWED[k]] or cand
        if middle:
            cand.sort(key=lambda t: abs(path.index(t) - len(path) // 2))
        else:
            rng.shuffle(cand)
        zone = lambda t: set(nx.single_source_shortest_path_length(w.G, t, r))
        at = next((t for t in cand if bypass(w, start, zone(t))), None)      # prefer a fully clean detour
        at = at or next((t for t in cand if bypass(w, start, {t})), None)    # else at least a way round the tile
        if at is not None:
            out.append((k, at, sv))
    return out

def cut(w, start):
    """A ring of hazards, one hop-distance out from the start, that every route to an exit crosses."""
    hop = nx.single_source_shortest_path_length(w.G, start)
    dmin = min(hop[e] for e in w.exits)
    d = max(1, min(dmin - 1, max(3, dmin // 2)))
    ring = sorted(n for n, h in hop.items() if h == d)
    return [(("smoke", "crowd", "block")[i % 3], n, 0.5) for i, n in enumerate(ring)] + \
           [("exit", min(w.exits, key=hop.get), 0.5)]

def reachable(w, start):
    shut = w.locked | {n for n, v in w.haz["block"].items() if v >= 1}
    part = nx.node_connected_component(w.G.subgraph(set(w.G) - shut), start)
    return any(e in part and i > 0 for e, i in w.exits.items())

def scenario(i, s=1):
    """Scenario i (0-62) of seed set s (1-3). Each set has its own three buildings."""
    cat, j = ["single", "multiple", "graded"][i // 21], i % 21
    setup = j // 3
    size = (setup + s - 1) % 3 if cat == "graded" else j % 3
    seed = s * 10000 + (42 + setup if cat == "graded" else i)
    rng = random.Random(seed)
    m = make_map(s * 10 + size, size)
    w = World(m, pick_exits(m, rng))
    dist = nx.multi_source_dijkstra_path_length(w.G, set(w.exits), weight="d")
    rooms = [n for n in m["rooms"] if n[0] == len(w.floors) - 1]
    far = max(dist[n] for n in rooms)
    start = rng.choice([n for n in rooms if dist[n] >= 0.6 * far])
    sev = ""
    mode = PLACEMENT[cat][min(j // 7, len(PLACEMENT[cat]) - 1)]
    path = route(w, start, dist_cost)["path"] if mode != "random" else None
    if path is None:
        mode = "random"
    if cat == "single":
        k, sv = KINDS[j % 4], 1.0 if j % 8 >= 4 else 0.9
        hz = [(*place(w, rng, k, start), sv)] if mode == "random" else along(w, rng, start, [k], [sv], path, mode == "middle")
    elif cat == "multiple":
        hz = ([(*place(w, rng, k, start), 0.5) for k in KINDS] if mode == "random" else
              cut(w, start) if mode == "cut" else along(w, rng, start, KINDS, [0.5] * 4, path))
    else:
        sev = [0.3, 0.6, 0.9][j % 3]
        kinds = ("smoke", "crowd", KINDS[2 + setup % 2])
        hz = [(*place(w, rng, k, start), sev) for k in kinds] if mode == "random" else along(w, rng, start, kinds, [sev] * 3, path)
    if STACK["chance"] and cat in STACK["categories"] and rng.random() < STACK["chance"]:
        hz = stack(w, rng, hz, start)
    for h in hz:
        apply(w, *h)
    w.adj = None                              # hazards changed, so the merged graph must be rebuilt
    for d in m["hall_doors"]:
        if LOCKS_ON and rng.random() < LOCK_CHANCE:
            w.locked.add(d)
            if not reachable(w, start):
                w.locked.discard(d)
    return dict(id=(s - 1) * 63 + i + 1, set=s, cat=cat, seed=seed, world=w, start=start, hazards=hz,
                setup=setup if cat == "graded" else "", sev=sev)

def measure(s, algo, repeats=3):
    w = s["world"]
    runs = [route(w, s["start"], COSTS[algo]) for _ in range(repeats)]
    p = runs[0]["path"]
    row = dict(scenario=s["id"], category=s["cat"], layout=w.size, floors=len(w.floors), exits=len(w.exits),
               set=s["set"], setup=s["setup"], severity=s["sev"],
               seed=s["seed"], algorithm=algo, success=int(p is not None))
    edges = list(zip(p, p[1:])) if p else []
    row["exit"] = p[-1] if p else ""
    row["cost"] = round(runs[0]["cost"], 3) if p else ""
    row["distance"] = sum(w.G[u][v]["d"] for u, v in edges) if p else ""
    for k in ("smoke", "crowd", "block"):
        row[k] = round(sum(w.edge(u, v)[k] * w.G[u][v]["d"] for u, v in edges), 3) if p else ""
    row["ms"] = round(st.median(r["ms"] for r in runs), 3)
    row["cost_ms"] = round(st.median(r["cost_ms"] for r in runs), 3)
    return row, p

def draw(s, paths, file):
    w = s["world"]; floors = w.floors
    fig, axs = plt.subplots(len(floors), 1, figsize=(10, 5.5 * len(floors)), squeeze=False)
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

def table(title, df, tables):
    print(f"\n{title}\n{df.to_string(index=False)}")
    tables.append((title, df))

def main():
    n_sets = int(sys.argv[sys.argv.index("--seeds") + 1]) if "--seeds" in sys.argv else 1
    out = Path("results") / time.strftime("%Y%m%d_%H%M%S"); (out / "maps").mkdir(parents=True)
    rows, agree, records, checks = [], [], [], []
    for n in range(63 * n_sets):
        s, paths = scenario(n % 63, n // 63 + 1), {}
        assert not analysis.check_building(s["world"].floors), s["id"]
        records.append(analysis.record(s))
        for a in COSTS:
            r, paths[a] = measure(s, a); rows.append(r)
            bad = analysis.problems(s, paths[a])
            checks.append(dict(scenario=s["id"], algorithm=a, route_found=int(paths[a] is not None),
                               valid=int(not bad), reasons="; ".join(bad)))
        d, wt, fz = paths.values()
        agree.append(dict(scenario=s["id"], set=s["set"], category=s["cat"], dijkstra_vs_weighted=int(d != wt),
                          dijkstra_vs_fuzzy=int(d != fz), weighted_vs_fuzzy=int(wt != fz)))
        draw(s, paths, out / "maps" / f"s{s['id']:03}.png")
    df, ag, tables = pd.DataFrame(rows), pd.DataFrame(agree), []
    save(out / "results.csv", rows); ag.to_csv(out / "disagreement.csv", index=False)
    cols = ["distance", "smoke", "crowd", "block", "ms", "cost_ms"]
    ok = df[df.success == 1]
    parts = [ok.assign(category="ALL")] + [ok[ok.category == c] for c in ("single", "multiple", "graded")]
    summ = pd.concat(parts).groupby(["category", "algorithm"])[cols].mean().round(3)
    summ.insert(0, "success_%", (pd.concat([df.assign(category="ALL"), df]).groupby(["category", "algorithm"])
                                 .success.mean() * 100).round(1))
    summ = summ.reset_index(); summ.to_csv(out / "summary.csv", index=False)
    table(f"Mean results ({63 * n_sets} scenarios, {n_sets} seed set(s); exposure = hazard x distance)", summ, tables)
    dis = pd.concat([ag.assign(category="ALL"), ag]).groupby("category")[
        ["dijkstra_vs_weighted", "dijkstra_vs_fuzzy", "weighted_vs_fuzzy"]].sum().reset_index()
    dis.insert(1, "scenarios", pd.concat([ag.assign(category="ALL"), ag]).groupby("category").size().values)
    table("Scenarios where the chosen routes differ", dis, tables)
    fl = analysis.graded_fluctuation(df)
    if len(fl):
        fl.to_csv(out / "graded_fluctuation.csv", index=False)
        table("Graded: route cost at light / moderate / heavy severity (same hazards, lower rise and CV = steadier)",
              fl.groupby("algorithm")[["light", "moderate", "heavy", "rise_pct", "cv"]].mean().round(3).reset_index(), tables)
    if n_sets > 1:
        table("Mean by seed set", ok.groupby(["set", "algorithm"])[cols].mean().round(3).reset_index(), tables)
    n = len(RULES_A + RULES_B + RULES_TOP) * 3
    rb = pd.DataFrame([dict(measure="total rules", hierarchical=n, flat_theoretical=3 ** 4),
                       dict(measure="max conditions per rule", hierarchical=2, flat_theoretical=4),
                       dict(measure="max rules fired", hierarchical=12, flat_theoretical=16)])
    rb.to_csv(out / "rule_base.csv", index=False)
    table("Rule base size", rb, tables)
    analysis.finish(out, records, checks)
    html = "".join(f"<h3>{t}</h3>{d.to_html(index=False, border=1)}" for t, d in tables)
    (out / "report.html").write_text("<style>body{font:14px Arial;margin:24px}table{border-collapse:collapse}"
        "th,td{border:1px solid #999;padding:4px 10px;text-align:right}th{background:#e6edf7}</style>" + html)
    print("\ninvalid routes:", sum(not c["valid"] for c in checks), "| saved to", out)

if __name__ == "__main__":
    main()
