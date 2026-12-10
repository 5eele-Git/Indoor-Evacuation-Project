"""Local demo API: uvicorn api:app --port 8000"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from bench import *

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"])

def get(i):
    if not 1 <= i <= 63:
        raise HTTPException(404, "scenario must be 1-63")
    return scenario(i - 1)

@app.get("/scenario/{i}")
def show(i: int):
    s = get(i); w = s["world"]
    routes = {}
    for a in COSTS:
        row, p = measure(s, a, 1)
        routes[a] = dict(path=p or [], distance=row["distance"], ms=row["ms"], smoke=row["smoke"],
                         crowd=row["crowd"], block=row["block"])
    heat = {}
    for m in w.haz.values():
        for n, v in m.items():
            heat[",".join(map(str, n))] = max(v, heat.get(",".join(map(str, n)), 0))
    return dict(category=s["cat"], floors=["\n".join("".join(r) for r in f).split("\n") for f in layout(w.name)],
                start=s["start"], heat=heat, routes=routes,
                exits=[dict(at=e, integrity=v) for e, v in w.exits.items()])

@app.get("/reasoning/{i}")
def reasoning(i: int, u: str, v: str):
    w = get(i)["world"]
    a, b = (tuple(map(int, s.split(","))) for s in (u, v))
    if not w.G.has_edge(a, b):
        raise HTTPException(404, "no such edge")
    h = w.edge(a, b)
    p, trace = infer(h)
    return dict(inputs=h, safety=p, cost=fuzzy_cost(w.G[a][b]["d"], h), trace=trace)
