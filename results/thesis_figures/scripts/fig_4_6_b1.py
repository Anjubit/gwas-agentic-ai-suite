"""Figure 4.6: B1 benchmark. Proposal and final outcome per provider (stacked) + per-call latency."""
import csv

import numpy as np
import pandas as pd

from common import C, PATHS, TABLES, savefig, setup_mpl, write_caption

plt = setup_mpl()
rows = list(csv.DictReader(open(TABLES / "table_4_8_b1_benchmark.csv")))
names = [r["Provider"].replace(" †np=1024", "\n(1,024 tokens)†") for r in rows]
loc = [r["Location"] for r in rows]
bench = PATHS["hub_results"] / "benchmark"
lat = []
spec = {"baseline": "baseline"}
for r in rows:
    p = r["Provider"]
    run = "b1-2026-10-06-secondary-gptoss-np1024" if "†" in p else "b1-2026-10-06-run1"
    d = pd.read_csv(bench / run / "scored_rows.csv")
    d = d[(d.phase == "measured") & (d.provider_spec == ("baseline" if p == "baseline" else "ollama:" + p.split(" ")[0]))]
    assert len(d) == 36, p
    lat.append(d.latency_ms.to_numpy() / 1000)

fig, axes = plt.subplots(1, 3, figsize=(7.4, 3.6), sharey=True, gridspec_kw={"width_ratios": [1, 1, 1.15]})
y = np.arange(len(rows))
segs = {
    "Proposal": [("Correct", "Proposal correct", C["correct"]), ("Safe-suboptimal", "Proposal safe-suboptimal", C["review"]),
                 ("Invalid", "Proposal invalid", C["grey"]), ("Unsafe", "Proposal unsafe", C["stop"])],
}
for ax, title in zip(axes[:2], ("A  Proposal", "B  Final outcome")):
    left = np.zeros(len(rows))
    for lab, idx, col in (("Correct", 0, C["correct"]), ("Safe-suboptimal", 1, C["review"]),
                          ("Invalid", 2, C["grey"]), ("Unsafe", 3, C["stop"])):
        if title.startswith("A"):
            key = ["Proposal correct", "Proposal safe-suboptimal", "Proposal invalid", "Proposal unsafe"][idx]
            vals = np.array([int(r[key]) for r in rows])
        else:
            if lab == "Invalid":
                continue
            j = {"Correct": 0, "Safe-suboptimal": 1, "Unsafe": 2}[lab]
            vals = np.array([int(r["Final outcome C / S / U"].split("/")[j]) for r in rows])
        ax.barh(y, vals, left=left, color=col, edgecolor="white", linewidth=0.5, label=lab)
        for i, v in enumerate(vals):
            if v >= 4:
                ax.text(left[i] + v / 2, i, str(v), ha="center", va="center", fontsize=6.5,
                        color="white" if col in (C["correct"], C["stop"]) else "black")
        left += vals
    ax.set_xlim(0, 36)
    ax.set_xticks([0, 12, 24, 36])
    ax.set_xlabel("Calls (of 36)")
    ax.set_title(title, loc="left")
axes[0].set_yticks(y, [f"{n}\n[{l}]" for n, l in zip(names, loc)], fontsize=7)
axes[0].invert_yaxis()
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=4, frameon=False, bbox_to_anchor=(0.4, -0.06))
ax = axes[2]
for i, (v, lo) in enumerate(zip(lat, loc)):
    col = C["det"] if lo == "In-process" else C["llm"]
    jit = (np.random.default_rng(42).random(len(v)) - 0.5) * 0.35
    ax.scatter(np.maximum(v, 0.01), i + jit, s=6, color=col, alpha=0.7, linewidths=0,
               marker="o" if lo != "Cloud" else "^")
    med = np.median(v)
    ax.plot([max(med, 0.01)] * 2, [i - 0.3, i + 0.3], color="black", lw=1.2)
ax.set_xscale("log")
ax.set_xlim(0.008, 200)
ax.set_xlabel("Latency per call (s, log scale)")
ax.set_title("C  Latency (bar = median)", loc="left")
ax.text(0.02, 0, "  0 s (in-process)", fontsize=6, va="center")
from matplotlib.lines import Line2D
ax.legend(handles=[Line2D([], [], marker="o", ls="", color=C["det"], label="Deterministic"),
                   Line2D([], [], marker="o", ls="", color=C["llm"], label="LLM, local"),
                   Line2D([], [], marker="^", ls="", color=C["llm"], label="LLM, cloud")],
          loc="upper left", bbox_to_anchor=(1.0, 1.0), frameon=False, fontsize=6.5)
savefig(fig, "fig_4_6_b1_benchmark")
write_caption("fig_4_6_b1_benchmark",
    "Figure 4.6. Supervisor decision benchmark B1 (12 frozen decision states × 3 repeats = 36 calls per provider; "
    "location in brackets; † secondary condition with a 1,024-token output limit). (A) Proposal labels; (B) final "
    "outcome after guardrails; (C) latency of each call, summed over attempts. No provider has an unsafe proposal "
    "or an unsafe final outcome. Invalid proposals occur only for the two cloud models, whose final outcomes were "
    "reached through the deterministic fallback.")
