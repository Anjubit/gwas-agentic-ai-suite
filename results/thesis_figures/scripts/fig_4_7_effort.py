"""Figure 4.7: conventional vs framework effort per stage (minutes).

Stages: per-run configuration (both workflows), automated runtime (both workflows), and the
conventional workflow's error detection + correction of 2026-10-13 (MANUAL_EFFORT_LOG_CORRECTION.md).
The framework's 0 min per-run configuration is the recorded value (MUNGESUMSTATS_COMPARISON.md effort table).
"""
import json

from common import C, TABLES, savefig, setup_mpl, write_caption

plt = setup_mpl()
d = json.loads((TABLES / "fig_4_7_effort_minutes.json").read_text())
stages = list(d)
fig, ax = plt.subplots(figsize=(5.8, 2.9))
h = 0.36
SHARED, RUN_A, RUN_B, CORR = "#6f6f6f", "#a9a9a9", "#d9d9d9", "#4d4d4d"
for i, s in enumerate(stages):
    y_m, y_f = i - h / 2, i + h / 2
    vals = d[s]["mss"]
    if s.startswith("Automated"):
        segs = [(vals[0], RUN_A, "MungeSumstats run (a)"), (vals[1], RUN_B, "MungeSumstats run (b)")]
    elif s.startswith("Error"):
        segs = [(vals[0], CORR, "MungeSumstats: error correction (13 Oct 2026)")]
    else:
        segs = [(vals[0], SHARED, "MungeSumstats: configuration shared by runs (a) + (b)")]
    left = 0.0
    for v, col, lab in segs:
        ax.barh(y_m, v, left=left, height=h, color=col, edgecolor="white", label=lab,
                hatch="///" if col == CORR else None)
        left += v
    note = " (detection not timed)" if s.startswith("Error") else ""
    ax.text(left + 0.08, y_m, f"{left:.1f} min{note}", va="center", fontsize=7)
    fw = d[s]["fw"]
    if fw is None:
        ax.text(0.08, y_f, "framework: not applicable", va="center", fontsize=7, color="#555555", style="italic")
        continue
    ax.barh(y_f, fw, height=h, color=C["det"], label="Framework" if s.startswith("Automated") else None)
    ax.text(fw + 0.08, y_f, "0 min (recorded)" if fw == 0 else f"{fw * 60:.0f} s", va="center", fontsize=7)
ax.set_yticks(range(len(stages)), stages)
ax.set_ylim(len(stages) - 0.4, -0.6)
ax.set_xlabel("Minutes")
ax.set_xlim(0, 7.5)
hd, lb = ax.get_legend_handles_labels()
ax.legend(hd, lb, frameon=False, loc="upper center", bbox_to_anchor=(0.42, -0.25), ncol=2, fontsize=7)
savefig(fig, "fig_4_7_manual_effort")
write_caption("fig_4_7_manual_effort",
    "Figure 4.7. Effort per stage for the conventional MungeSumstats workflow and the framework on the Howard extract. "
    "Per-run configuration and verification took 2 min 42 s for MungeSumstats (shared by runs a and b). The "
    "framework's 0 min is the recorded per-run value for a supplied benchmark: its configuration files already "
    "existed, and the time to write them the first time was not recorded. Automated runtime was 137.519 s and "
    "154.398 s for the original MungeSumstats runs (a) and (b), and 71 s for the framework's harmoniser. Error "
    "detection and correction applies to the conventional workflow only: fixing the MungeSumstats allele-mapping "
    "error on 13 October 2026 took 5 min 24 s, and detecting the error was not timed. Installation and post-run "
    "checking are compared in Table 4.7.")
