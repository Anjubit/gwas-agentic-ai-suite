"""Figure 4.4: framework vs MungeSumstats. Row dispositions + beta on shared variants (run a)."""
import glob
import hashlib
import json
from pathlib import Path

import pandas as pd

from common import C, H2_SHA, HOWARD_RUN, PATHS, savefig, setup_mpl, write_caption

plt = setup_mpl()
d = json.load(open(PATHS["mss_fixed"] / "comparison_summary.json"))  # corrected runs c-fixed / d-fixed
cats = [("PASS / analysis-ready", C["det"]), ("Palindromic (strand-ambiguous)", C["review"]),
        ("dbSNP mismatch / no match", C["stop"]), ("Non-biallelic in dbSNP155", C["sky"]),
        ("Allele does not match reference", C["llm"]), ("Unresolved / malformed rsID", C["grey"])]
nx = d["ours_review_artifact_counts_nonexclusive"]
rc = d["ours_reason_counts"]
fw = {"PASS / analysis-ready": d["h2_pass_rows"],
      "Palindromic (strand-ambiguous)": rc["strand_ambiguous"] + rc["dbsnp_mismatch+strand_ambiguous"],
      "dbSNP mismatch / no match": rc["dbsnp_mismatch"] + rc["dbsnp_no_match"]}
def mss(run):
    c = d["runs"][run]["mss_disposition_counts"]
    return {"PASS / analysis-ready": c["PASS"], "Palindromic (strand-ambiguous)": c.get("strand_ambiguous", 0),
            "Non-biallelic in dbSNP155": c["non_biallelic_in_dbsnp155"],
            "Allele does not match reference": c["alleles_do_not_match_reference"],
            "Unresolved / malformed rsID": c["unresolved_or_malformed_rsid"]}
bars = {"Framework": fw, "MungeSumstats\n(corrected),\nfilter FALSE": mss("a"), "MungeSumstats\n(corrected),\nfilter TRUE": mss("b")}
for k, v in bars.items():
    assert sum(v.values()) == d["input_rows"], k

fig, (ax, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.3), gridspec_kw={"width_ratios": [1.3, 1], "wspace": 0.45})
names = list(bars)
bottom = [0] * 3
for cat, col in cats:
    vals = [bars[n].get(cat, 0) for n in names]
    ax.bar(names, vals, bottom=bottom, color=col, edgecolor="white", linewidth=0.5, label=cat)
    for i, v in enumerate(vals):
        if v >= 600:
            ax.text(i, bottom[i] + v / 2, f"{v:,}", ha="center", va="center", fontsize=7,
                    color="white" if col in (C["det"], C["stop"]) else "black")
    bottom = [b + v for b, v in zip(bottom, vals)]
ax.set_ylabel("Input rows (n = 10,000)")
ax.tick_params(axis="x", labelsize=7.5)
ax.set_title("A  Row dispositions", loc="left")
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.27), ncol=2, frameon=False, fontsize=7)

# Panel B: shared PASS variants (framework H2 and MSS c-fixed), joined by (CHR, BP) as in the comparison script.
acc = pd.read_csv(PATHS["mss_fixed"] / "comparison_row_accounting.tsv", sep="\t", dtype=str)
shared = acc[(acc.ours_disposition == "PASS") & (acc.mss_a_disposition == "PASS")][["chr", "bp"]].astype(int)
h2p = Path(glob.glob(str(PATHS["hub_results"] / HOWARD_RUN / "outputs/002-harmonise-attempt-1/harmonisation/*a1.analysis_ready.tsv.gz"))[0])
assert hashlib.sha256(h2p.read_bytes()).hexdigest() == H2_SHA
h2 = pd.read_csv(h2p, sep="\t", usecols=["chr", "pos", "effect_allele", "beta"]).rename(columns={"pos": "bp"})
ms = pd.read_csv(PATHS["mss_fixed"] / "howard_mss_c_fixed.tsv", sep="\t", usecols=["CHR", "BP", "A2", "BETA"])
ms = ms.rename(columns={"CHR": "chr", "BP": "bp"})
s = shared.merge(h2, on=["chr", "bp"], how="left").merge(ms, on=["chr", "bp"], how="left")
assert len(s) == d["runs"]["a"]["set_counts"]["shared"] and s.beta.notna().all() and s.BETA.notna().all()
assert (s.A2 == s.effect_allele).all()
lim = max(s.beta.abs().max(), s.BETA.abs().max()) * 1.05
ax2.plot([-lim, lim], [-lim, lim], color=C["grey"], lw=0.7, ls="--", zorder=0)
ax2.scatter(s.beta, s.BETA, s=4, color=C["sky"], alpha=0.6, linewidths=0)
ax2.set_xlim(-lim, lim)
ax2.set_ylim(-lim, lim)
ax2.set_aspect("equal")
ax2.set_xlabel("Framework H2 beta")
ax2.set_ylabel("MungeSumstats (corrected) BETA")
ax2.set_title(f"B  Shared variants, filter FALSE (n = {len(s):,})", loc="left")
ax2.text(lim * 0.95, lim * 0.88, "y = x", ha="right", fontsize=7, color="#555555")
savefig(fig, "fig_4_4_mungesumstats")
write_caption("fig_4_4_mungesumstats",
    "Figure 4.4. Framework versus the corrected MungeSumstats baseline on the Howard extract (runs c-fixed and "
    "d-fixed, 13 October 2026). (A) Disposition of all 10,000 input rows; the largest MungeSumstats removal category "
    "is non-biallelic in dbSNP155. (B) Beta for the 4,695 variants retained by both (c-fixed). Allele convention: "
    "MungeSumstats A2 is the effect allele, and for all 4,695 variants it equals the framework effect allele (Howard "
    "A1); the points lie on y = x, with beta signs agreeing for all 4,695 and magnitudes differing by at most "
    "5.0e-14.")
