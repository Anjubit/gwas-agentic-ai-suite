# Harmonisation adapter

## Boundary

`HarmonisationPort` consumes a `HarmonisationRequestV1` and returns `HarmonisationManifestV1`. `AuthoritativeHarmonisationAdapter` invokes the fixed allowlisted runner in `<REPO_ROOT>/harmoniser`; it does not duplicate harmonisation science or accept free-form commands.

## Preconditions

- `BuildResolutionV1.status == RESOLVED`
- `BuildResolutionV1.gate_decision == PROCEED`
- input build is GRCh37
- the build-resolution input SHA256 equals the harmonisation input SHA256
- mapping, study, QC, bundle and input files exist
- every reference required by the bundle is present in the supplied reference registry and matches its SHA256
- output directory is absent or empty
- the mapping declares `pvalue_scale: raw | neglog10`; the scale is never inferred from a column name (audit C3)

If input p-values contradict the declared scale at column level (DL-002: raw values outside [0, 1] in at least 5 rows and at least 0.1 % of p-values, or any negative -log10 value), the runner writes `<prefix>.escalation.json` and exits with code 3 before writing any artifact. The adapter raises `HarmonisationEscalationError` carrying that payload (`requires_human_review: true`). No rows are silently dropped.

GRCh38, GRCh36, unknown, ambiguous, conflicting, unsupported, failed, and human-review build decisions fail before execution. This does not alter the authoritative GenomeBuildResolver and does not introduce another detector.

## Output validation

The adapter requires the real compressed full canonical artifact (H1), reloads it with a TSV parser, validates mandatory columns and unique non-empty `source_row_id` values, and checks its hash remains stable. It validates that the authoritative filtered output is the exact ordered approved subset, then creates a separately named byte-deterministic analysis-ready artifact (H2). `HarmonisationManifestV1` carries both `CanonicalSumstatsV1` contracts; H2 records H1 as parent plus policy/version and reconciled retained/excluded/review counts. H1 is never overwritten.

Review rows are counted separately from excluded and included rows. A row with any harmonisation review bucket or dbSNP review state is classified as review for the dataset contract.

## Palindrome EAF rule (run flag)

`HarmonisationRequestV1.palindrome_eaf_rule` (default `false`) is passed to the runner as `--palindrome-eaf-rule on|off` and recorded in `HarmonisationManifestV1.run_flags`. The runner's `qc_metrics.json` records `palindrome_policy.enabled` and `source`. When the flag is on, the bundle's 1000 Genomes Phase 3 AF VCF and index (`grch37_af`, `grch37_af_index` in `benchmarks/truth_sets/harmonisation/reference_checksums.yaml`) must match the checksummed registry before execution.

## Drop gate (DL-003)

The adapter reads the harmoniser's `drop_gate` stage from `<prefix>.qc_metrics.json` and fails closed if it is missing. It copies the gate into the manifest warnings (`drop_gate={...}`), and adds `drop_gate_requires_review=true` when more than 5 % of input variants were excluded for non-palindrome reasons.

## Provenance

The manifest records the input artifact hash, governing build-resolution artifact, reference identities, authoritative repository/commit, output hash, transformations, run/action IDs, runtime warning, and dirty-worktree warning. The runner also records the hash of the governing serialized build-resolution contract passed by the adapter.

## Current validation boundary

The deterministic GRCh37 component has real reference-backed regression evidence. The fully governed adapter has also been executed with the locally checksummed five-asset registry and the real written artifact was reloaded. Those assets are checksummed but not independently curated, complement/swap+complement loci remain pending, and this is not end-to-end system validation.
