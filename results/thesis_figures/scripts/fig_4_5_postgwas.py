"""Figure 4.5: post-GWAS (Howard chr1). -log10 p vs position with 6 leads and 3 merged loci; lead r2 heatmap.

Leads are marked by position only (no rsID labels)."""
import glob
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from common import C, H2_SHA, HOWARD_RUN, PATHS, TABLES, savefig, setup_mpl, write_caption

plt = setup_mpl()
pg = json.loads((TABLES / "fig_4_5_postgwas.json").read_text())
h2p = Path(glob.glob(str(PATHS["hub_results"] / HOWARD_RUN / "outputs/002-harmonise-attempt-1/harmonisation/*a1.analysis_ready.tsv.gz"))[0])
assert hashlib.sha256(h2p.read_bytes()).hexdigest() == H2_SHA
h2 = pd.read_csv(h2p, sep="\t", usecols=["pos", "pvalue"])
h2["mlp"] = -np.log10(h2.pvalue.astype(float))

fig = plt.figure(figsize=(7.2, 3.2))
ax = fig.add_axes([0.07, 0.15, 0.58, 0.75])
axh = fig.add_axes([0.73, 0.2, 0.24, 0.62])
ax.scatter(h2.pos / 1e6, h2.mlp, s=3, color=C["grey"], linewidths=0, alpha=0.7)
ax.axhline(-np.log10(5e-8), color=C["stop"], lw=0.7, ls="--")
shade = [C["sky"], C["review"], C["correct"]]
for i, mrg in enumerate(pg["merged"]):
    a, b = mrg["span"]
    pad = 0.02
    ax.axvspan(a / 1e6 - pad, b / 1e6 + pad, color=shade[i], alpha=0.25, lw=0)
    pos_lab = {0: (a / 1e6 - pad, 1.02, "right"), 1: (b / 1e6 + pad, 1.02, "left"), 2: ((a + b) / 2e6, 1.09, "center")}[i]
    ax.text(pos_lab[0], pos_lab[1], mrg["id"], transform=ax.get_xaxis_transform(), ha=pos_lab[2], fontsize=7,
            color="#333333")
lead_pos = {l["locus_id"]: l["position"] for l in pg["leads"]}
lead_mlp = {}
for lid, p in lead_pos.items():
    y = h2.loc[h2.pos == p, "mlp"].max()
    lead_mlp[lid] = y
    ax.scatter(p / 1e6, y, s=40, marker="D", color=C["det"], edgecolor="black", linewidth=0.6, zorder=4)
    ax.annotate(lid, (p / 1e6, y), xytext=(0, 5), textcoords="offset points", ha="center", fontsize=6.5)
ax.set_xlabel("Chromosome 1 position (Mb, GRCh37)")
ax.set_ylabel("−log10 p (H2)")
ax.set_title("A  Primary clumping leads and LD-merged loci", loc="left", pad=30)
rs2lid = {l["locus_id"]: l["locus_id"] for l in pg["leads"]}
order = sorted(pg["r2_order"], key=lambda r: lead_pos[rs2lid[r]])
idx = [pg["r2_order"].index(r) for r in order]
mat = np.array(pg["r2"])[np.ix_(idx, idx)]
im = axh.imshow(mat, cmap="viridis", vmin=0, vmax=1)
labs = [f"{rs2lid[r]}\n{lead_pos[rs2lid[r]] / 1e6:.2f}" for r in order]
axh.set_xticks(range(6), [rs2lid[r] for r in order], rotation=90, fontsize=6.5)
axh.set_yticks(range(6), labs, fontsize=6)
for i in range(6):
    for j in range(6):
        if i != j:
            axh.text(j, i, f"{mat[i, j]:.2f}", ha="center", va="center", fontsize=5.5,
                     color="white" if mat[i, j] < 0.5 else "black",
                     fontweight="bold" if mat[i, j] > 0.1 else "normal")
axh.set_title("B  r² between leads", loc="left", fontsize=9)
cb = fig.colorbar(im, ax=axh, fraction=0.046, pad=0.04)
cb.ax.tick_params(labelsize=6)
savefig(fig, "fig_4_5_postgwas")
write_caption("fig_4_5_postgwas",
    "Figure 4.5. Post-GWAS analysis of the Howard extract, which covers chromosome 1, 70.0–80.0 Mb (GRCh37; "
    "positions 70,000,991–79,999,842). (A) −log10 p for every H2 variant; diamonds "
    "mark the 6 lead variants from primary clumping (250 kb window), shaded bands the 3 loci obtained by merging "
    "leads with r² > 0.1, and the dashed line p = 5 × 10−8. (B) r² between the 6 leads (1000 Genomes EUR chromosome 1 "
    "panel; leads ordered by position, labels in Mb); bold values exceed 0.1. Four lead pairs exceed 0.1, up to 632 kb "
    "apart, which is why the independence check recorded FAILED.")
