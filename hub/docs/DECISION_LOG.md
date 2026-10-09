# Decision Log

Scientific and policy decisions that change pipeline behaviour or benchmark expectations. Each entry records the rationale
and whether it still needs confirmation.

## DL-001 — Label-only build → HUMAN_REVIEW_REQUIRED

- **Date:** 2026-09-30
- **Status:** Adopted for development. **To confirm with supervisor:** the policy itself and the thresholds below.
- **Decision:** A genome-build label from metadata, a header or a filename is a claim, not evidence. The resolver reports it
  as `LOW` confidence with `requires_review` (`label_only_unvalidated`) unless reference coordinate validation confirms it.
  The hub never lets `LOW` proceed. Coordinate validation (and inference when no label exists) is on by default, and both
  references are then required.
- **Thresholds (engineering defaults, not calibrated):**
  - HIGH requires a best match rate ≥ 0.95 on one build and a margin ≥ 0.20 to the other ("clearly lower").
  - MEDIUM requires ≥ 0.70 with a margin ≥ 0.10.
  - At least 1,000 evaluable variants.
  - The gate policy proceeds on HIGH only.
- **Rationale:** Mislabelled build metadata is a known failure mode in public summary statistics. Previously a sidecar YAML
  alone yielded HIGH → PROCEED (audit C2). Also, a requested validation that could not reach a verdict silently returned the
  label at HIGH (audit C1). The thesis method establishes the build through rsID/position concordance against both builds.
- **Consequences:**
  - Build truth set v2: four label-only fixtures now expect `HUMAN_REVIEW_REQUIRED`, and validated twins expect
    `ALLOW_NEXT_STAGE`.
  - `gwas-build-agent` 1.1.0.
  - Real runs need the paired reference registry `configs/build_references.yaml`.
- **Reversal:** check out tag `truth-set-v1` with `gwas-build-agent` 1.0.0.

## DL-002 — P-value scale: column-level contradiction escalates, isolated values are excluded

- **Date:** 2026-09-30
- **Status:** Adopted. **To confirm with supervisor:** the thresholds.
- **Decision:** The mapping declares `pvalue_scale: raw | neglog10`; nothing is inferred from column names (audit C3).
  - `raw`: if values outside [0, 1] number at least **5** *and* at least **0.1 %** of non-missing p-values, the run stops
    with `<prefix>.escalation.json` (exit 3 → `HarmonisationEscalationError`). Fewer are isolated invalid values: the row
    is excluded with reason `invalid_pvalue` and its source value is kept for review. Missing and unparseable p-values are
    always row-level exclusions.
  - `neglog10`: any negative value escalates, because −log10(p) cannot be negative, so the column is signed or raw-log.
  - Thresholds: `thresholds.pvalue_scale_contradiction_min_fraction` / `_min_count` in the QC profile.
- **Rationale:** A scale error is a column-level fault. Under the null hypothesis about 10 % of −log10 values exceed 1, so
  a mis-declared column yields hundreds to millions of contradictions in a real GWAS. One corrupted value is not a scale
  error, and truth case `19_invalid_p_value` (a single p = 1.2) expects that row alone to be excluded. The minimum count
  keeps small fixtures from escalating on one bad row, since 1 of 20 rows already exceeds any fraction.
- **Known limitation:** in a very small file, a mis-declared −log10 column can have fewer than 5 values > 1. Those rows
  are excluded, but its values ≤ 1 would pass as raw p-values. Real GWAS files are far above this size; the escalation
  payload and QC counts report every contradiction.

## DL-003 — Excluded-variant (drop) gate at 5 %

- **Date:** 2026-09-30
- **Status:** Adopted. **To confirm with supervisor:** the 5 % threshold.
- **Decision:** After QC and the review policy, the harmoniser computes `drop_gate` (`qc_metrics.json` stage `drop_gate`,
  and the metadata QC summary).
  - A row counts as excluded when it fails the filtered output for any reason other than palindromic quarantine;
    quarantined palindromes are reported separately as `palindromic_quarantined_rows`.
  - `requires_review = excluded / total input rows > max_excluded_fraction` (default 0.05, QC profile
    `thresholds.max_excluded_fraction`; strictly greater, so exactly 5 % passes).
  - The report includes a per-reason breakdown. One row can carry several reasons, so the reason counts can sum to
    more than the excluded rows.
  - The hub adapter fails closed if the gate is missing. It copies the gate into `HarmonisationManifestV1.warnings`
    (`drop_gate=…`) and adds `drop_gate_requires_review=true` when triggered.
- **Rationale:** Losing more than about 5 % of variants in QC usually signals a systematic problem (wrong column
  mapping, wrong build or reference, format corruption) rather than isolated bad rows. Palindromes are excluded from the
  numerator because they are a known, expected, method-driven loss (roughly 10–15 % of SNPs). Counting them would trip
  the gate on every study and hide real problems.
- **Consequence:** A gate that fires does not block the run on its own. It requires human review before the canonical
  artifact is used downstream (orchestrator gate, `contracts_proposal.md` G6).

## DL-005 — Reference-mismatch handoff: excluded mismatches do not block; I/D indels; SNV mismatch gate

- **Date:** 2026-09-30
- **Status:** Adopted (decided by the project lead). **To confirm with supervisor:** the 1 % threshold.
- **Decision:**
  - **Hard invariant:** zero `REFERENCE_MISMATCH` rows may pass the filter into the analysis-ready canonical output.
    If any do, the adapter raises and the run is recorded as `FAILED`.
  - Mismatch rows that the harmoniser already excluded (with a logged reason) do **not** block the handoff.
  - I/D-coded indels (alleles `I`/`D`, as in Howard et al. 2019) cannot be reference-checked. They are excluded with
    their own reason `indel_id_coding`, and `reference_alignment_status` is `INDEL_ID_CODING`, never a mismatch.
  - `reference_mismatch_gate`: if excluded **SNV** reference mismatches (indels not counted) exceed **1 %** of input
    rows, `requires_review = true` (possible build or strand problem). This is reported in `qc_metrics.json` and the
    run's `qc_report.json`, and the pipeline status becomes `HUMAN_REVIEW_REQUIRED`. The threshold is
    `thresholds.max_snv_reference_mismatch_fraction`, compared strictly.
- **Rationale:** The previous rule (any mismatch row anywhere fails the run) rejected every real Howard 2019 run,
  because of 46 I/D-coded indels (0.46 %) the harmoniser had already excluded. Isolated excluded mismatches are expected
  in real data. A high SNV mismatch rate is the actual warning sign of a wrong build, reference or strand convention.
- **Evidence:** Howard 2019 test extract (10,000 variants) through the governed pipeline: `COMPLETED`, 46
  `indel_id_coding`, 0 SNV mismatches.
