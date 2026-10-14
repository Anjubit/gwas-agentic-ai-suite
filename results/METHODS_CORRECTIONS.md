# Methods corrections (report only)

Statements in `Thesis Chapter 3 — Methods.docx` (Downloads, dated 8 Oct 2026) that the project
records contradict or do not fully support. The Methods file was **not edited**. Paragraph
numbers (P#) and table rows (T#) refer to the order of the paragraphs and tables in that file.
Hub records are at tag `v1.0-thesis` of `gwas-agentic-ai`.

## Contradictions

| # | Methods says | Record says | Source |
|---|---|---|---|
| 1 | **EAF tolerance** (T5, propagation check): "EAF tolerance 1 × 10⁻⁶". No other tolerance is stated. | The real-data checks used 1 × 10⁻⁶. Synthetic run 003 used a **pre-specified 1 × 10⁻⁹**, with 22/40 passing; the 18 failures were all ≤ 4 × 10⁻⁸ (float32). The Methods should state both tolerances. | `docs/validation/HOWARD_ACCURACY.md` line with "EAF (absolute tolerance 1e-6)"; `docs/SYNTHETIC_VALIDATION.md` "pre-specified abs ≤ 1e-9" |
| 2 | **Retries for invalid model output** (P49): "retried up to three times". | `max_llm_retries: 2`. That gives **up to 2 retries (3 attempts in total)**, then the deterministic fallback. | `configs/supervisor_policy.yaml` line 43; `docs/validation/BENCHMARK_B1.md` "provider retries: up to 2 (3 attempts)" |
| 3 | **Literature target policy** (P59): "An evidence-target policy (version 1.2.0) selects … Only protein-coding genes are selected when any are ranked". | The reported Howard run used **policy 1.1.0**, which picks the top 3 genes by rank with no biotype preference (NEGR1, RP4-660H19.1, RP11-262K1.1). Policy 1.2.0 is in the tagged config, but no reported run used it. | `docs/validation/HOWARD_POSTGWAS_POSITIONAL.md` line 131; run `supervisor/policy.json` (`policy_version: 1.1.0`) |
| 4 | **Study X extraction** (P20): "with 1,006 indels skipped for Study X". | The extraction manifest records these 1,006 rows as **`invalid_allele`**, out of 11,006 chromosome 1 rows examined. They are not labelled as indels. | `benchmarks/truth_sets/build_real/extraction_manifest.json` → `counts.study_x_author.invalid_allele` |
| 5 | **Byte-identical outputs** (P74): "all 14 harmoniser outputs were byte-identical across reruns". | This holds only from harmoniser commit `a5a6071` (deterministic gzip), shown with runs d and e. Runs a and b were content-identical but **not** byte-identical: gzip MTIME and FNAME differed. | `docs/validation/HOWARD_2019_2026-10-06.md` §6 "Correction and fix (2026-10-06)" |
| 6 | **MungeSumstats column mapping** (P80, in Section **3.11**, the conventional-baseline paragraph; the request named 3.12, but in the Methods file this text is in 3.11): "Because Howard codes the effect allele as A1 and MungeSumstats expects it as A2, the input columns were mapped explicitly." | In the original runs (a) and (b), the explicit mapping had **no effect**. The runner swapped the A1/A2 entries of MungeSumstats' mapping table, but MungeSumstats skips a rename when the target name already exists (`standardise_sumstats_column_headers_crossplatform`, line 17). So Howard's A2 was read as the effect allele. The baseline was re-run on 13 October 2026 (c-fixed, d-fixed) from a header-only renamed copy of the input (A1→EFFECT_ALLELE, A2→OTHER_ALLELE) with the same 56 parameters. Suggested wording: "the effect and other allele columns were renamed to EFFECT_ALLELE and OTHER_ALLELE in a header-only copy of the input, which the MungeSumstats default mapping assigns to A2 and A1". Also add that the original runs were kept and superseded. | `gwas-agentic-ai-mss/results/baselines/corrected_2026-10-13/MSS_CORRECTION_2026-10-13.md`; original runner `scripts/baselines/run_mungesumstats_howard.R` lines 28–30 |

## Not contradicted, but worth tightening

| # | Methods says | Record says |
|---|---|---|
| 6 | **Genome-wide run:** the Methods says nothing about genome-wide harmonisation attempts. | The post-freeze case A record has: attempt 1 failed after 57.2 min, attempt 2 failed after 44.2 min, attempt 3 was stopped by the operator after about 9 min (`OPERATOR_STOP.md`). This needs a Methods line only if the post-freeze scaling check is described there. |
| 7 | **Synthetic fixtures** (T1): "Small". | Run 003 had 9,973 variants, of which 155 were planted rows (`input/generation_manifest.json`). |
| 8 | **Model sizes** (T6): approximate sizes 2.5 / 6.6 / 3.3 GB. | B1 recorded a different measure: GPU-resident size (`/api/ps` size_vram) of 3.50 / 8.60 / 4.31 GB. Not a contradiction, but readers may compare the two. |
| 9 | **Supervisor context** (P65): "about 450–900 tokens". | B1 mean input tokens per call were 609, 613 and 655 for the local models. Cloud-model means (1,412 and 1,977) are summed over retry attempts. Consistent per attempt. |

## Cross-reference issue in the v1 Results draft (not the Methods)

- v1 §4.4 says "As stated in Section 3.14". The Methods has no Section 3.14; it ends at 3.13. The statement that passing tests is not evidence of correctness is in **3.11** (P78). v2 uses "Section 3.11", highlighted.
- The v1 note said "4.1 ↔ 3.11, 4.2 ↔ 3.12, 4.3 ↔ 3.13". In the Methods, RQ2 (MungeSumstats, manual effort) is in 3.11, RQ3 is 3.12, and software engineering is 3.13. v2 maps 4.1 and 4.2 ↔ 3.11, 4.3 ↔ 3.12, and 4.4 ↔ 3.13 (highlighted).

## Checked and consistent

These Methods statements match the records:
- Howard build evidence: 9,866 evaluable variants, 0.9997 vs 0.000 (P28).
- Build-reference row counts: 79.4 M and 67.0 M (P22).
- LD panel: 489 samples and 779,354 variants (P24).
- 57,773 gene intervals (P25).
- Clumping parameters (T2).
- Sampling options (T3).
- 0.33 vs 0.05 drop-gate fixture (P47).
- G10 and G14 descriptions (P48).
- r² > 0.1 transitive merge and the 1,000 kb sensitivity analysis (P56).
- VEP not run (P52).
- 36 calls per provider, warm-up excluded, and the secondary 1,024-token condition (P87).
- MungeSumstats versions and the 56 explicit parameters (P80).
