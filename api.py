"""Local demo API: uvicorn api:app --port 8000"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from functools import lru_cache
from bench import *

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"])

def get(i, s):
    if not (1 <= i <= 63 and 1 <= s <= 99):
        raise HTTPException(404, "scenario 1-63, set 1-99")
    return scenario(i - 1, s)

@lru_cache
def differing(s):
    out = {"any": [], "weighted_fuzzy": []}
    for i in range(1, 64):
        sc = scenario(i - 1, s)
        d, w, f = (route(sc["world"], sc["start"], c)["path"] for c in COSTS.values())
        if not d == w == f: out["any"].append(i)
        if w != f: out["weighted_fuzzy"].append(i)
    return out

@app.get("/differences")
def differences(s: int = 1):
    get(1, s)
    return differing(s)

@app.get("/scenario/{i}")
def show(i: int, s: int = 1):
    s = get(i, s); w = s["world"]
    routes = {}
    for a in COSTS:
        row, p = measure(s, a, 1)
        routes[a] = dict(path=p or [], distance=row["distance"], ms=row["ms"], smoke=row["smoke"],
                         crowd=row["crowd"], block=row["block"])
    heat = {}
    for m in w.haz.values():
        for n, v in m.items():
            heat[",".join(map(str, n))] = max(v, heat.get(",".join(map(str, n)), 0))
    return dict(category=s["cat"], floors=[["".join(r) for r in f] for f in w.floors],
                start=s["start"], locked=[",".join(map(str, n)) for n in w.locked], heat=heat, routes=routes,
                exits=[dict(at=e, integrity=v) for e, v in w.exits.items()])

@app.get("/reasoning/{i}")
def reasoning(i: int, u: str, v: str, s: int = 1):
    w = get(i, s)["world"]
    a, b = (tuple(map(int, s.split(","))) for s in (u, v))
    if not w.G.has_edge(a, b):
        raise HTTPException(404, "no such edge")
    h = w.edge(a, b)
    p, trace = infer(h)
    return dict(inputs=h, safety=p, cost=fuzzy_cost(w.G[a][b]["d"], h), trace=trace)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765)
