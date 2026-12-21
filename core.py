"""Building, hazards, cost models and the one shared Dijkstra engine."""
import heapq, random, time
import networkx as nx
import numpy as np

STAIR_COST, EXIT_ZONE, K = 3.0, 3, 4.0   # frozen parameters
WEIGHTS = dict(smoke=1, block=1, crowd=1, exit=1)  # sums to K: same cost range as fuzzy

SIZES = ("small", "medium", "two-floor")

LOCK_CHANCE = 0.15   # chance each corridor door is locked (switch: bench.py LOCKS_ON / --no-locks)

def make_map(seed, size):
    """Seeded building. Rooms have one door and four walls; upper and lower rooms share column
    splits so a lobby removes whole rooms; corridor doors are fire doors beside a junction only."""
    rng = random.Random(seed)
    W, halls = (25, 2) if size == 0 else (31, 3)
    H = 2 + halls + 7 * (halls - 1)
    conns = [1, rng.randrange(W // 3, 2 * W // 3), W - 2]
    floors, rooms, hall_doors = [], [], []
    for f in range(2 if size == 2 else 1):
        g = [["#"] * W for _ in range(H)]
        for y in range(1, H - 1):
            for x in range(1, W - 1):
                if (y - 1) % 8 == 0 or x in conns:
                    g[y][x] = "."
        spans = []
        for k in range(halls - 1):
            top = 1 + 8 * k
            for a, b in zip(conns, conns[1:]):
                cols, x = [], a + 2
                while b - 1 - x >= 2:
                    w = min(rng.randint(3, 6), b - 1 - x)
                    if b - 1 - x - w < 3:
                        w = b - 1 - x
                    cols.append((x, w))
                    x += w + 1
                for rws, door in (((top + 2, top + 3), top + 1), ((top + 5, top + 6), top + 7)):
                    for x, w in cols:
                        for y in rws:
                            for cx in range(x, x + w):
                                g[y][cx] = "."
                                rooms.append((f, cx, y))
                        g[door][x + rng.randrange(w)] = "D"
                spans += [(top, x, w) for x, w in cols]
        top, x, w = rng.choice(spans)              # lobby: whole rooms become one open space
        for y in range(top + 1, top + 8):
            for cx in range(x, x + w):
                g[y][cx] = "."
                if (f, cx, y) in rooms:
                    rooms.remove((f, cx, y))
        spots = [(c + dx, 1 + 8 * k) for k in range(halls) for c in conns for dx in (-1, 1)
                 if 2 <= c + dx < W - 2 and g[8 * k][c + dx] == g[2 + 8 * k][c + dx] == "#"]
        for x, y in rng.sample(spots, min(2 * halls, len(spots))):
            g[y][x] = "D"
            hall_doors.append((f, x, y))
        if size == 2:
            g[1][1] = g[H - 2][W - 2] = "S"
        floors.append(g)
    ys = [1 + 8 * k for k in range(halls)]
    cands = [(x, y) for y in ys for x in (0, W - 1)] + [(x, y) for x in conns for y in (0, H - 1)]
    return dict(size=SIZES[size], floors=floors, rooms=rooms, hall_doors=hall_doors, cands=cands)

def pick_exits(m, rng):
    """2 or 3 exits on the outer wall, kept apart."""
    W, H = len(m["floors"][0][0]), len(m["floors"][0])
    want, out = rng.choice([2, 3]), []
    for x, y in rng.sample(m["cands"], len(m["cands"])):
        if len(out) < want and all(abs(x - a) + abs(y - b) >= (W + H) // 3 for a, b in out):
            out.append((x, y))
    return out

def build(floors):
    G = nx.Graph()
    for f, grid in enumerate(floors):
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
    def __init__(self, m, exits):
        self.floors = [[r[:] for r in f] for f in m["floors"]]
        for x, y in exits:
            self.floors[0][y][x] = "E"
        self.size, self.G = m["size"], build(self.floors)
        self.locked = set()
        self.adj = self.adj_start = None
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

    def compress(self, start):
        """Merge straight one-lane runs into single long edges. Kept nodes: junctions, corners, exits,
        stairs, doors, exit-zone tiles, fully blocked tiles and the start."""
        G, ez, keep = self.G, set().union(*self.zone.values()), set()
        for n in G:
            nb = list(G[n])
            straight = len(nb) == 2 and nb[0][0] == nb[1][0] and (nb[0][1] == nb[1][1] or nb[0][2] == nb[1][2])
            if (not straight or G.nodes[n]["tile"] in "EDS" or n == start or n in ez
                    or self.haz["block"].get(n, 0) >= 1):
                keep.add(n)
        adj = {}
        for u in keep:
            adj[u] = []
            for v in G[u]:
                tiles, prev, cur = [u], u, v
                while cur not in keep:
                    tiles.append(cur)
                    prev, cur = cur, next(x for x in G[cur] if x != prev)
                adj[u].append((cur, tiles + [cur]))
        self.adj, self.adj_start = adj, start

    def chain_h(self, tiles):
        """Hazards of a merged edge = average of its steps' hazards (exact for the weighted formula)."""
        hs = [self.edge(a, b) for a, b in zip(tiles, tiles[1:])]
        return {k: sum(h[k] for h in hs) / len(hs) for k in hs[0]}

##################################################
# ---------- Hierarchical Mamdani Fuzzy ----------
##################################################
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

# ---- optional lookup-table version of the same fuzzy model (identical rules, precomputed outputs)
_T = []
def _tables():
    if not _T:
        G = np.linspace(0, 1, 101)
        for rules, outs in ((RULES_A, OUT3_X), (RULES_B, OUT3_X), (RULES_TOP, OUT5_X)):
            _T.append([[module(a, b, rules, outs)[0] for b in G] for a in G])
    return _T

def _look(T, a, b):                       # bilinear interpolation between grid points
    x, y = min(max(a, 0), 1) * 100, min(max(b, 0), 1) * 100
    i, j = min(int(x), 99), min(int(y), 99)
    fx, fy = x - i, y - j
    return (T[i][j] * (1 - fx) * (1 - fy) + T[i + 1][j] * fx * (1 - fy)
            + T[i][j + 1] * (1 - fx) * fy + T[i + 1][j + 1] * fx * fy)

def infer_fast(h):
    A, B, T = _tables()
    return _look(T, _look(A, h["smoke"], h["block"]), _look(B, h["crowd"], h["exit"]))

def fuzzy_cost_fast(d, h):
    return d * (1 + K * max(0, (BEST - infer_fast(h)) / (BEST - WORST)))

def dist_cost(d, h): return d
def weighted_cost(d, h):
    return d * (1 + sum(WEIGHTS[k] * h[k] for k in ("smoke", "crowd", "block"))
                + WEIGHTS["exit"] * (1 - h["exit"]))
def fuzzy_cost(d, h):
    return d * (1 + K * max(0, (BEST - infer(h)[0]) / (BEST - WORST)))
COSTS = dict(dijkstra=dist_cost, weighted=weighted_cost, fuzzy=fuzzy_cost)

def route(w, start, cost):
    if w.adj is None or w.adj_start != start:
        w.compress(start)
    t0, spent = time.perf_counter(), 0.0
    best, prev, q = {start: 0.0}, {}, [(0.0, start)]
    goals = {e for e, i in w.exits.items() if i > 0}
    path, total = None, None
    while q:
        c, u = heapq.heappop(q)
        if c > best[u]:
            continue
        if u in goals:
            path, total, cur = [u], c, u
            while cur != start:
                cur, tiles = prev[cur]
                path.extend(reversed(tiles[1:-1]))
                path.append(cur)
            path.reverse()
            break
        for v, tiles in w.adj[u]:
            if v in w.locked or w.haz["block"].get(v, 0) >= 1:   # locked or fully blocked
                continue
            t = time.perf_counter()
            d = sum(w.G[a][b]["d"] for a, b in zip(tiles, tiles[1:]))
            nc = c + cost(d, w.chain_h(tiles))
            spent += time.perf_counter() - t
            if nc < best.get(v, float("inf")):
                best[v], prev[v] = nc, (u, tiles)
                heapq.heappush(q, (nc, v))
    return dict(path=path, cost=total, ms=(time.perf_counter() - t0) * 1000, cost_ms=spent * 1000)
