"""Building, hazards, cost models and the one shared Dijkstra engine."""
import heapq, random, time
import networkx as nx
import numpy as np

STAIR_COST, EXIT_ZONE, K = 3.0, 3, 4.0   # frozen parameters
WEIGHTS = dict(smoke=1, block=1, crowd=1, exit=1)  # sums to K: same cost range as fuzzy

FLOOR = ["#################", "#...#...#...#...#", "#...#...#...#...#", "##D###D###D###D##",
         "E...............E", "##D###D###D###D##", "#...#...#...#...#", "##D###D###D###D##",
         "E...............E", "#################"]

def layout(name):
    """A: four exits. B: two opposite exits. C: two floors joined by two stairs."""
    g = [list(r) for r in FLOOR]
    if name == "B":
        g[4][16] = g[8][0] = "#"
    floors = [g]
    if name == "C":
        up = [["#" if c == "E" else c for c in r] for r in g]
        for f in (g, up):
            f[4][1] = f[8][15] = "S"
        floors.append(up)
    return floors

def build(name):
    G = nx.Graph()
    for f, grid in enumerate(layout(name)):
        for y, row in enumerate(grid):
            for x, c in enumerate(row):
                if c != "#":
                    G.add_node((f, x, y), tile=c)
    for f, x, y in list(G):
        for n in ((f, x + 1, y), (f, x, y + 1)):
            if n in G:
                G.add_edge((f, x, y), n, d=1.0)
        if G.nodes[f, x, y]["tile"] == "S" and (f + 1, x, y) in G:
            G.add_edge((f, x, y), (f + 1, x, y), d=STAIR_COST)
    return G

class World:
    def __init__(self, name):
        self.name, self.G = name, build(name)
        self.exits = {n: 1.0 for n, t in self.G.nodes(data="tile") if t == "E"}
        self.haz = {k: {} for k in ("smoke", "crowd", "block")}
        self.zone = {e: set(nx.single_source_shortest_path_length(self.G, e, EXIT_ZONE - 1))
                     for e in self.exits}

    def spread(self, kind, src, sev, radius):
        # spreads only along graph edges, so never through walls
        for n, d in nx.single_source_shortest_path_length(self.G, src, radius).items():
            v = sev * (1 - d / (radius + 1))
            self.haz[kind][n] = max(v, self.haz[kind].get(n, 0))

    def edge(self, u, v):
        """Edge hazard = worse of its two tiles; exit integrity only near working exits."""
        h = {k: max(m.get(u, 0), m.get(v, 0)) for k, m in self.haz.items()}
        near = [i for e, i in self.exits.items() if i > 0 and (u in self.zone[e] or v in self.zone[e])]
        h["exit"] = min(near, default=1.0)
        return h

# ---------- hierarchical Mamdani fuzzy ----------
X = np.linspace(0, 1, 101)
def trap(x, a, b, c, d):
    up = np.ones_like(x, float) if a == b else np.clip((x - a) / (b - a), 0, 1)
    dn = np.ones_like(x, float) if c == d else np.clip((d - x) / (d - c), 0, 1)
    return np.minimum(up, dn)

IN = [(0, 0, .2, .5), (.2, .5, .5, .8), (.5, .8, 1, 1)]                    # low, med, high
OUT5 = [(0, 0, 0, .25), (0, .25, .25, .5), (.25, .5, .5, .75), (.5, .75, .75, 1), (.75, 1, 1, 1)]
OUT3_X = [trap(X, *p) for p in IN]
OUT5_X = [trap(X, *p) for p in OUT5]
RULES_A = [[0, 1, 2], [1, 1, 2], [2, 2, 2]]   # [smoke][block] -> severity
RULES_B = [[1, 1, 2], [0, 1, 1], [0, 0, 0]]   # [crowd][exit integrity] -> passability
RULES_TOP = [[2, 3, 4], [1, 2, 3], [0, 0, 1]] # [severity][passability] -> safety

def module(a, b, rules, outs):
    ma = [float(trap(a, *p)) for p in IN]
    mb = [float(trap(b, *p)) for p in IN]
    agg, fired = np.zeros_like(X), []
    for i in range(3):
        for j in range(3):
            s = min(ma[i], mb[j])
            if s > 0:
                agg = np.maximum(agg, np.minimum(s, outs[rules[i][j]]))
                fired.append((i, j, rules[i][j], s))
    out = float((X * agg).sum() / agg.sum())
    return out, dict(inputs=(a, b), memberships=(ma, mb), fired=fired,
                     aggregated=agg.tolist(), output=out)

def infer(h):
    a, ta = module(h["smoke"], h["block"], RULES_A, OUT3_X)
    b, tb = module(h["crowd"], h["exit"], RULES_B, OUT3_X)
    p, tt = module(a, b, RULES_TOP, OUT5_X)
    return p, dict(A=ta, B=tb, top=tt)

BEST = infer(dict(smoke=0, block=0, crowd=0, exit=1))[0]
WORST = infer(dict(smoke=1, block=1, crowd=1, exit=0))[0]

def dist_cost(d, h): return d
def weighted_cost(d, h):
    return d * (1 + sum(WEIGHTS[k] * h[k] for k in ("smoke", "crowd", "block"))
                + WEIGHTS["exit"] * (1 - h["exit"]))
def fuzzy_cost(d, h):
    return d * (1 + K * max(0, (BEST - infer(h)[0]) / (BEST - WORST)))
COSTS = dict(dijkstra=dist_cost, weighted=weighted_cost, fuzzy=fuzzy_cost)

def route(w, start, cost):
    t0, spent = time.perf_counter(), 0.0
    best, prev, q = {start: 0.0}, {}, [(0.0, start)]
    goals = {e for e, i in w.exits.items() if i > 0}
    path, total = None, None
    while q:
        c, u = heapq.heappop(q)
        if c > best[u]:
            continue
        if u in goals:
            path, total = [u], c
            while path[-1] != start:
                path.append(prev[path[-1]])
            path.reverse()
            break
        for v in w.G[u]:
            if w.haz["block"].get(v, 0) >= 1:     # complete blockage
                continue
            t = time.perf_counter()
            nc = c + cost(w.G[u][v]["d"], w.edge(u, v))
            spent += time.perf_counter() - t
            if nc < best.get(v, float("inf")):
                best[v], prev[v] = nc, u
                heapq.heappush(q, (nc, v))
    return dict(path=path, cost=total, ms=(time.perf_counter() - t0) * 1000, cost_ms=spent * 1000)
