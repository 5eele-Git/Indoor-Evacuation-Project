"""Find scenarios where several hazards sit on one long edge of the distance-only route:
python stack_demo.py [seed sets]"""
import sys, pandas as pd
from bench import *

rows = []

for st in range(1, int(sys.argv[1]) + 1 if len(sys.argv) > 1 else 3):
    
    for i in range(63):
        s = scenario(i, st); w = s["world"]
        d = route(w, s["start"], dist_cost)["path"]
        wt, fz = (route(w, s["start"], COSTS[a])["path"] for a in ("weighted", "fuzzy"))
        if not d:
            continue
        best = (0, 0, None)

        for u, v in zip(d, d[1:]):
            h = w.edge(u, v)
            n = sum(h[k] >= 0.25 for k in ("smoke", "crowd", "block"))
            if (n, sum(h.values())) > best[:2]:
                best = (n, sum(h.values()), h)
        n, _, h = best
        rows.append(dict(set=st, scenario=i + 1, category=s["cat"], kinds_stacked=n, smoke=round(h["smoke"], 2) if h else 0,
                         crowd=round(h["crowd"], 2) if h else 0, block=round(h["block"], 2) if h else 0,
                         weighted_vs_fuzzy_differ=int(wt != fz)))

df = pd.DataFrame(rows)
print(df[df.kinds_stacked >= 2].sort_values(["weighted_vs_fuzzy_differ", "kinds_stacked"], ascending=False).head(12).to_string(index=False))
