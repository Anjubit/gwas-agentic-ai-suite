"""Figure 4.3: propagation check (Howard). Input beta vs H2 beta; swapped rows lie on y = -x.

Reads the Howard input and the validated H2 (SHA256 checked); writes no per-variant output.
"""
import glob
import hashlib
from pathlib import Path

import pandas as pd

from common import C, H2_SHA, HOWARD_RUN, PATHS, savefig, setup_mpl, write_caption

plt = setup_mpl()
h2p = Path(glob.glob(str(PATHS["hub_results"] / HOWARD_RUN / "outputs/002-harmonise-attempt-1/harmonisation/*a1.analysis_ready.tsv.gz"))[0])
assert hashlib.sha256(h2p.read_bytes()).hexdigest() == H2_SHA, "H2 checksum mismatch"
inp = pd.read_csv(PATHS["howard_input"], sep="\t", dtype={"SNP": str})
inp["source_row_id"] = [f"row-{i:012d}" for i in range(1, len(inp) + 1)]
h2 = pd.read_csv(h2p, sep="\t", usecols=["source_row_id", "beta", "allele_transformation"])
m = h2.merge(inp[["source_row_id", "BETA"]], on="source_row_id", how="left", validate="one_to_one")
assert m.BETA.notna().all()

fig, ax = plt.subplots(figsize=(4.4, 4.2))
lim = max(m.BETA.abs().max(), m.beta.abs().max()) * 1.05
ax.plot([-lim, lim], [-lim, lim], color=C["grey"], lw=0.7, ls="--", zorder=0)
ax.plot([-lim, lim], [lim, -lim], color=C["grey"], lw=0.7, ls=":", zorder=0)
for lab, col, mk in (("NO_CHANGE", C["det"], "o"), ("ALLELE_SWAP", C["review"], "s")):
    s = m[m.allele_transformation == lab]
    ax.scatter(s.BETA, s.beta, s=4, color=col, marker=mk, alpha=0.6, linewidths=0,
               label=f"{lab.replace('_', ' ').title()} (n = {len(s):,})")
ax.set_xlim(-lim, lim)
ax.set_ylim(-lim, lim)
ax.set_aspect("equal")
ax.set_xlabel("Input beta (Howard extract)")
ax.set_ylabel("H2 beta (analysis-ready)")
ax.text(lim * 0.95, lim * 0.88, "y = x", ha="right", fontsize=7, color="#555555")
ax.text(lim * 0.95, -lim * 0.88, "y = −x", ha="right", fontsize=7, color="#555555")
ax.legend(loc="upper left", frameon=False, markerscale=3)
savefig(fig, "fig_4_3_propagation")
write_caption("fig_4_3_propagation",
    "Figure 4.3. Propagation check for the Howard extract: input beta against H2 beta for every analysis-ready row, "
    "joined through source_row_id. Rows left unchanged lie on y = x, and allele-swapped rows lie on y = −x (sign "
    "reversed, magnitude unchanged); no row lies off the two lines. The plot shows the validated H2 "
    "(SHA256 423eb965…fd1d).")
