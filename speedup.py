"""Does the lookup table keep the same routes, and how much faster is it, made exclusively to test viability of fuzzy if optimized"""

import random, time, statistics as st
import pandas as pd
from pathlib import Path
from bench import *
import core

t = time.perf_counter(); core._tables(); build_ms = (time.perf_counter() - t) * 1000
rng, err = random.Random(7), []

for _ in range(5000):
    h = dict(smoke=rng.random(), crowd=rng.random(), block=rng.random(), exit=rng.random())
    err.append(abs(infer(h)[0] - infer_fast(h)))
algos = dict(dijkstra=dist_cost, weighted=weighted_cost, fuzzy=fuzzy_cost, fuzzy_lookup=fuzzy_cost_fast)
ms, same, cost_gap = {a: [] for a in algos}, 0, []

for n in range(189):
    s = scenario(n % 63, n // 63 + 1); w = s["world"]; res = {}
    for a, c in algos.items():
        r = [route(w, s["start"], c) for _ in range(2)]
        res[a] = r[0]; ms[a].append(st.median(x["ms"] for x in r))
    same += res["fuzzy"]["path"] == res["fuzzy_lookup"]["path"]
    if res["fuzzy"]["cost"] is not None:
        cost_gap.append(abs(res["fuzzy"]["cost"] - res["fuzzy_lookup"]["cost"]))
df = pd.DataFrame([dict(model=a, mean_ms=round(st.mean(v), 2)) for a, v in ms.items()])

print(df.to_string(index=False))
print(f"table build {build_ms:.0f} ms | speed-up {st.mean(ms['fuzzy']) / st.mean(ms['fuzzy_lookup']):.1f}x")
print(f"identical routes {same}/189 | max route-cost gap {max(cost_gap):.4f} | max score error {max(err):.4f} (mean {st.mean(err):.5f})")
Path("results").mkdir(exist_ok=True); df.to_csv("results/speedup.csv", index=False)
