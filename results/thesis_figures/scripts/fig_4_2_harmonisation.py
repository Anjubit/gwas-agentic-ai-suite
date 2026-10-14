"""Figure 4.2: harmonisation outcome per study, H2 versus each review-reason combination (rows sum to input)."""
import json

from common import C, TABLES, savefig, setup_mpl, write_caption

plt = setup_mpl()
combos = json.loads((TABLES / "fig_4_2_review_combinations.json").read_text())
order = ["H2 (analysis-ready)", "Palindromic (strand-ambiguous)", "Multiallelic-style",
         "Multiallelic-style + Palindromic (strand-ambiguous)", "dbSNP mismatch",
         "Palindromic (strand-ambiguous) + dbSNP mismatch", "dbSNP no match",
         "Palindromic (strand-ambiguous) + dbSNP no match", "dbSNP mismatch + dbSNP no match"]
keys = [k for k in order if any(k in v for v in combos.values())]
keys += sorted({k for v in combos.values() for k in v} - set(keys))
colours = {"H2 (analysis-ready)": C["det"], "Palindromic (strand-ambiguous)": C["review"],
           "Multiallelic-style": C["sky"], "Multiallelic-style + Palindromic (strand-ambiguous)": C["yellow"],
           "Palindromic (strand-ambiguous) + Multiallelic-style": C["yellow"],
           "dbSNP mismatch": C["stop"], "Palindromic (strand-ambiguous) + dbSNP mismatch": C["llm"],
           "dbSNP no match": C["correct"]}
hatches = {"Palindromic (strand-ambiguous) + Multiallelic-style": "///",
           "Palindromic (strand-ambiguous) + dbSNP mismatch": "///"}
studies = list(combos)
fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.2, 2.9), gridspec_kw={"width_ratios": [1.5, 1]})
for axis, xmax in ((ax, 10000), (ax2, None)):
    left = [0] * len(studies)
    for k in keys:
        if axis is ax2 and k.startswith("H2"):
            continue
        vals = [combos[s].get(k, 0) for s in studies]
        axis.barh(studies, vals, left=left, color=colours.get(k, C["grey"]), hatch=hatches.get(k),
                  edgecolor="white", linewidth=0.5, label=k)
        left = [a + b for a, b in zip(left, vals)]
    axis.invert_yaxis()
ax.set_xlim(0, 10000)
ax.set_xlabel("Input rows (H1)")
ax.set_title("All rows", loc="left")
ax2.set_yticklabels([])
ax2.set_xlabel("Review rows")
ax2.set_title("Review rows by reason (exclusive)", loc="left")
for i, s in enumerate(studies):
    h2 = combos[s]["H2 (analysis-ready)"]
    ax.text(h2 / 2, i, f"{h2:,}", ha="center", va="center", color="white", fontsize=7)
    rev = sum(v for k, v in combos[s].items() if not k.startswith("H2"))
    ax2.text(rev + 15, i, f"{rev:,}", va="center", fontsize=7)
ax2.set_xlim(0, max(sum(v for k, v in c.items() if not k.startswith("H2")) for c in combos.values()) * 1.18)
hd, lb = ax.get_legend_handles_labels()
fig.legend(hd, lb, loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.2), fontsize=7)
savefig(fig, "fig_4_2_harmonisation")
write_caption("fig_4_2_harmonisation",
    "Figure 4.2. Harmonisation outcome for the three real studies. Left: every input row is either in the "
    "analysis-ready table H2 (blue) or kept in H1 for review; right: the review rows split into exclusive "
    "combinations of review reasons. Palindromic (strand-ambiguous) quarantine accounts for most review rows in all "
    "three studies; x37 also has multiallelic-style rows, and Howard has the most dbSNP mismatch/no-match rows. "
    "Derived GRCh38 liftover flags are not shown because they do not remove rows from H2.")
