"""Charts for the presentation. Run after bench.py, experiments.py and speedup.py."""
import glob
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import core
from bench import *

bench_dir = sorted(glob.glob("results/2026*"))[-1]; exp_dir = sorted(glob.glob("results/experiments_*"))[-1]
C = dict(weighted="#e07b00", fuzzy="#1b7f3b", dijkstra="#2f5fb3", lookup="#7b3fa0")
b = dict(smoke=0, crowd=0, block=0, exit=1)

# finer weight sweep on seed set 1 (63 scenarios): how much weight does weighted need to match fuzzy's exposure?
base, pts = dict(core.WEIGHTS), []

def run(algo, k=1):
    for n in base: core.WEIGHTS[n] = base[n] * k
    d = pd.DataFrame([measure(scenario(i), algo, 1)[0] for i in range(63)]); d = d[d.success == 1]
    return d.distance.mean(), (d.smoke + d.crowd + d.block).mean()
ks = [0.5, 1, 1.25, 1.5, 1.75, 2, 3, 4]
sweep = [(k, *run("weighted", k)) for k in ks]; core.WEIGHTS.update(base)
fz, dj = run("fuzzy"), run("dijkstra")
ex = [e for _, _, e in sweep]; kmatch = float(np.interp(fz[1], ex[::-1], ks[::-1]))
dmatch = float(np.interp(kmatch, ks, [d for _, d, _ in sweep]))

print(f"weighted needs weights x{kmatch:.2f} to match fuzzy exposure {fz[1]:.3f}; distance there {dmatch:.2f} vs fuzzy {fz[0]:.2f}")

# ---- Figure 1: where fuzzy behaves differently
fig, ax = plt.subplots(1, 3, figsize=(17, 4.8))
s = np.linspace(0, 1, 101)

ax[0].plot(s, [weighted_cost(1, {**b, "smoke": x}) for x in s], color=C["weighted"], lw=2.5, label="Weighted")
ax[0].plot(s, [fuzzy_cost(1, {**b, "smoke": x}) for x in s], color=C["fuzzy"], lw=2.5, label="Fuzzy")
ax[0].set(title="One hazard: cost response", xlabel="Hazard severity (0-1)", ylabel="Cost multiplier (x distance)")
ax[0].legend()

sc = pd.read_csv(exp_dir + "/scaling_one_severe_hazard.csv"); sc = sc[sc.severity == 0.8]

for m, col in (("weighted additive", C["weighted"]), ("weighted average", "#c9a227"), ("fuzzy tree", C["fuzzy"])):
    x = sc[sc.model == m]; ax[1].plot(x.hazards, (x.alone - 1) / (x.max_possible - 1) * 100, "o-", color=col, lw=2.5, label=m)
ax[1].set(title="One severe hazard (0.8) as hazards are added", xlabel="Number of hazards",
          ylabel="Share of the model's cost range (%)", xticks=[4, 8, 16], ylim=(0, 110)); ax[1].legend()
ax[2].plot([d for _, d, _ in sweep], ex, "o-", color=C["weighted"], lw=2, label="Weighted (weights x0.5 to x4)")

for k, d, e in sweep: ax[2].annotate(f"x{k:g}", (d, e), fontsize=8, xytext=(4, 4), textcoords="offset points")
ax[2].scatter(*fz, s=140, color=C["fuzzy"], zorder=5, label="Fuzzy"); ax[2].scatter(*dj, s=110, color=C["dijkstra"], zorder=5, label="Dijkstra")
ax[2].set(title="Exposure against distance", xlabel="Mean route distance (tiles)", ylabel="Mean total exposure"); ax[2].legend()
fig.tight_layout(); fig.savefig("results/fig1_fuzzy_behaviour.png", dpi=200); plt.close(fig)

# ---- Figure 2: costs and limits
sp = pd.read_csv("results/speedup.csv").set_index("model").mean_ms
fig, ax = plt.subplots(1, 3, figsize=(17, 4.8))

names = ["Dijkstra", "Weighted", "Fuzzy", "Fuzzy +\nlookup table"]

bars = ax[0].bar(names, [sp.dijkstra, sp.weighted, sp.fuzzy, sp.fuzzy_lookup], color=[C["dijkstra"], C["weighted"], C["fuzzy"], C["lookup"]])
ax[0].bar_label(bars, fmt="%.1f"); ax[0].set(title="Time per route (mean of 189 scenarios)", ylabel="Milliseconds")
stb = pd.read_csv(exp_dir + "/stability_plus_minus_10pct.csv").groupby("model").routes_changed_pct.agg(["mean", "max"])

x = np.arange(2); ax[1].bar(x - .2, stb.loc[["weighted", "fuzzy"], "mean"], .4, label="Mean", color="#888")
ax[1].bar(x + .2, stb.loc[["weighted", "fuzzy"], "max"], .4, label="Worst case", color="#444")
ax[1].set(title="Routes changed when settings move +/-10%", ylabel="% of 63 scenarios", xticks=x, xticklabels=["Weighted", "Fuzzy"]); ax[1].legend()
dis = pd.read_csv(bench_dir + "/disagreement.csv"); cats = ["single", "multiple", "graded"]

v = [dis[dis.category == c].weighted_vs_fuzzy.sum() for c in cats]
bars = ax[2].bar(cats, v, color=C["fuzzy"]); ax[2].bar_label(bars)
ax[2].set(title="Scenarios where weighted and fuzzy chose different routes", ylabel="Out of 63 per category")

fig.tight_layout(); fig.savefig("results/fig2_costs_and_limits.png", dpi=200); plt.close(fig)
