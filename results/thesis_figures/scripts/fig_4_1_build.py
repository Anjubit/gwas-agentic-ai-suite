"""Figure 4.1: build resolution, GRCh37 vs GRCh38 match rate per case (development + post-freeze)."""
import csv

from common import C, TABLES, savefig, setup_mpl, write_caption

plt = setup_mpl()
SCORE_COL = {"CORRECT": C["correct"], "ABSTAIN": C["review"], "WRONG": C["stop"]}


def score(s):
    return "CORRECT" if s == "CORRECT" else ("ABSTAIN" if "ABSTAIN" in s else "WRONG")


pts = []
for r in csv.DictReader(open(TABLES / "table_4_2_build_truth_set.csv")):
    if r["GRCh37 match rate"] == "n/a" or r["Evaluable variants"] == "0":
        continue  # no evaluable coordinates; listed in the caption
    if r["Case"] == "x_mixed_build_original_name":
        continue  # byte-identical to x_mixed_build (same point)
    pts.append((r["Case"], float(r["GRCh37 match rate"]), float(r["GRCh38 match rate"]), score(r["Score"]), "dev"))
for r in csv.DictReader(open(TABLES / "table_4_5_postfreeze_build.csv")):
    pts.append((f"Case {r['Case']}", float(r["GRCh37 match rate"]), float(r["GRCh38 match rate"]), score(r["Score"]), "pf"))

fig, ax = plt.subplots(figsize=(5.2, 4.6))
for t, ls in ((0.95, "-"), (0.70, "--")):
    ax.axvline(t, color=C["grey"], ls=ls, lw=0.8)
    ax.axhline(t, color=C["grey"], ls=ls, lw=0.8)
ax.text(0.955, 1.03, "HIGH 0.95", fontsize=7, color="#555555", ha="left")
ax.text(0.705, 1.03, "MEDIUM 0.70", fontsize=7, color="#555555", ha="left")
ax.plot([0, 1], [0, 1], color="#dddddd", lw=0.6, zorder=0)
offsets = {"x37_controlled": (-70, 48, "right"), "study_y_grch37": (-70, 34, "right"), "Case A": (-70, 62, "right"),
           "x38_controlled": (6, -3, "left"), "Case B": (6, 4, "left"), "x_mixed_build": (-8, 8, "right"),
           "Case C": (6, 6, "left")}
for name, x, y, s, grp in pts:
    ax.scatter(x, y, s=55, marker="o" if grp == "dev" else "D", color=SCORE_COL[s],
               edgecolor="black", linewidth=0.6, zorder=3)
    dx, dy, ha = offsets.get(name, (6, 4, "left"))
    ax.annotate(name + (" (+ alias)" if name == "x_mixed_build" else ""), (x, y), textcoords="offset points",
                xytext=(dx, dy), ha=ha, fontsize=7,
                arrowprops=dict(arrowstyle="-", lw=0.4, color="#777777") if abs(dy) > 20 else None)
ax.set_xlim(-0.03, 1.08)
ax.set_ylim(-0.03, 1.08)
ax.set_xlabel("GRCh37 match rate")
ax.set_ylabel("GRCh38 match rate")
from matplotlib.lines import Line2D
h = [Line2D([], [], marker="o", ls="", color=SCORE_COL[k], mec="black", label=k.title() if k != "ABSTAIN" else "Acceptable abstain") for k in ("CORRECT", "ABSTAIN", "WRONG")]
h += [Line2D([], [], marker="o", ls="", color="white", mec="black", label="Development case"),
      Line2D([], [], marker="D", ls="", color="white", mec="black", label="Post-freeze case")]
ax.legend(handles=h, loc="center right", frameon=False)
savefig(fig, "fig_4_1_build_resolution")
write_caption("fig_4_1_build_resolution",
    "Figure 4.1. Genome-build resolution: GRCh37 versus GRCh38 coordinate match rate for each case with evaluable "
    "coordinates (circles, development truth set; diamonds, post-freeze cases A–C). Solid and dashed lines mark the "
    "registered HIGH (0.95) and MEDIUM (0.70) match-rate thresholds; colour gives the score. No point is scored WRONG; "
    "the two GRCh38 cases (x38_controlled, case B) lie below 0.95 on the GRCh38 axis and were held for review. "
    "Not plotted: x37_raw (0 evaluable variants; no rsIDs) and x_rsid_only (0 evaluable variants; no coordinates), "
    "both UNKNOWN and scored as acceptable abstentions. x_mixed_build_original_name is byte-identical to "
    "x_mixed_build and shares its point.")
