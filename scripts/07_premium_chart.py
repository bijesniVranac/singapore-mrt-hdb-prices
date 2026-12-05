"""
07_premium_chart.py
Bar chart for the A3 layout: adjusted price premium per m2 by distance band (main OLS model),
with 95% confidence intervals. Reference band: > 1000 m (= 0%).

Input : output/tables/ols_main_bands_mrt.csv
Output: output/chart_premium_by_band.png (+ .svg)
Run   : & "C:\\Program Files\\QGIS 3.44.15\\bin\\python-qgis-ltr.bat" scripts\\07_premium_chart.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
t = pd.read_csv(ROOT / "output" / "tables" / "ols_main_bands_mrt.csv").set_index("term")

bands = ["0-300 m", "300-600 m", "600-1000 m", ">1000 m"]
labels = ["0–300 m", "300–600 m", "600–1,000 m", "> 1,000 m\n(reference)"]
vals, lo, hi = [], [], []
for b in bands:
    k = f"dist_band_{b}"
    if k in t.index:
        vals.append(t.at[k, "pct_effect"]); lo.append(t.at[k, "pct_ci_low"]); hi.append(t.at[k, "pct_ci_high"])
    else:
        vals.append(0.0); lo.append(0.0); hi.append(0.0)

INK, MUTED, GRID, BAR = "#222222", "#666666", "#dddddd", "#3b528b"  # viridis blue, matches map family
plt.rcParams.update({"font.family": "Segoe UI", "font.size": 9, "text.color": INK,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED})
fig, ax = plt.subplots(figsize=(3.6, 2.6), dpi=300)
x = range(len(bands))
bars = ax.bar(x, vals, width=0.62, color=[BAR, BAR, BAR, "#bbbbbb"], zorder=2)
err = [[v - l for v, l in zip(vals, lo)], [h - v for v, h in zip(vals, hi)]]
ax.errorbar(x[:3], vals[:3], yerr=[e[:3] for e in err], fmt="none", ecolor=INK, elinewidth=0.8, capsize=2.5, zorder=3)
for i, v in enumerate(vals[:3]):
    ax.text(i, hi[i] + 0.6, f"+{v:.1f}%", ha="center", va="bottom", fontsize=9, fontweight="bold", color=INK)
ax.text(3, 0.6, "0%", ha="center", va="bottom", fontsize=9, color=MUTED)
ax.set_xticks(list(x)); ax.set_xticklabels(labels, fontsize=8)
ax.set_ylim(0, 22); ax.set_yticks([0, 5, 10, 15, 20]); ax.set_yticklabels(["0%", "5%", "10%", "15%", "20%"], fontsize=8)
ax.yaxis.grid(True, color=GRID, linewidth=0.6, zorder=0)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#999999")
ax.tick_params(length=0)
ax.set_xlabel("Distance from block to nearest MRT exit", fontsize=8, labelpad=4)
fig.tight_layout(pad=0.4)
out = ROOT / "output" / "chart_premium_by_band.png"
fig.savefig(out, dpi=300, transparent=False, facecolor="white")
fig.savefig(out.with_suffix(".svg"), facecolor="white")
print("saved", out)
