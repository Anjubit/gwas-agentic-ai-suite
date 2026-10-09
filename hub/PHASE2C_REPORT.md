# Phase 2C Report — Deterministic Post-GWAS Integration

## 1. Repository baseline and branches

- Authoritative post-GWAS starting SHA: `5a1ff0fea90fc3d257e0f6f6e2f7595897b200a1` (`v0.2-audit-fixes`).
- Preserved scientific baseline: `f7f707422bf78618b9a0aea5a0baee480762af19` (`audit-baseline-2026-09-30`).
- Post-GWAS working branch: `phase2c/postgwas-integration`.
- Original integration-repository Phase 2C starting SHA: `b31a209feeb1f0b96fefcacbdf857a8853796884`.
- Concurrent approved results-store/run-configuration work advanced clean `main` to `7d25008a003189fe26a16850cd56f63aeebc4134`. The Phase 2C diff was inspected and contained no concurrent uncommitted files.
- For safe separation, the complete tracked/untracked Phase 2C state was placed in a recoverable stash, the unused `phase2c/postgwas-integration` branch was advanced to clean `main` at `7d25008`, and that exact state was reapplied. `main` remains preserved at `7d25008`; `stash@{0}` remains as a transfer backup. Phase 2C now has current-main ancestry without rewriting or squashing main history.
- No authoritative post-GWAS source file was modified in Phase 2C. During the final stop-gate checks, a concurrent process created commit `16c01597d54fa39bd5f5fb039c2bb580631cd453` on the Phase 2C branch with the message `Phase 2C: deterministic post-GWAS integration boundary (Codex session, committed unmodified)`. This session did not create, amend, reset, or rewrite that commit. The final approved review set contains four corrections: this report update, a trailing-blank-line correction, a test-name clarification, and an additional fail-closed check binding actual H1/H2 columns to their contracts.

Concurrent run-configuration/results-store work is committed in the branch ancestry and is not present in the Phase 2C diff.

## 2. Implementation discovered

`gwas-postgwas` is package version `0.1.0`, requires Python 3.11+, and exposes CLI `gwas-postgwas`. Public workflow functions are `clump_summary_statistics`, `map_loci_to_genes`, `prioritise_gene_evidence`, and `run_pipeline`.

The parser accepts plain/gzip delimited files, resolves aliases or explicit mappings, validates chromosome/position/alleles/p-value, and rejects duplicate variant IDs. Its original aliases include `variant_id`, `rsid`, `snp`, `snpid`, and `markername`, but not the Phase 2B field `snp_id`.

PLINK uses the fixed columns `SNP/CHR/BP/P`, checks for PLINK 1.9, requires explicit BED/BIM/FAM, and executes `--bfile`, `--clump`, `--clump-snp-field SNP`, `--clump-field P`, `--clump-p1`, `--clump-p2`, `--clump-r2`, `--clump-kb`, and `--out`. GWAS and panel builds must match. Panel ancestry/source/identifier must be declared.

Local VEP uses offline/cache mode with VCF input, JSON output, explicit assembly, cache parameters, optional FASTA, symbols, and canonical transcripts. VCF generation already refuses missing REF/ALT and explicitly states that EA/OA are not substitutes. Precomputed JSON/JSONL is supported as a separate path.

Gene mapping combines VEP coding/direct-overlap evidence with optional interval-based overlap, nearest, and proximity evidence. Ranking is deterministic: evidence tier, descending locus count, strongest lead p-value, distance, then gene ID. It is a deterministic candidate-gene prioritisation and not a causal probability.

Native manifests checksum inputs/references/selected outputs and record PLINK parameters, build, ancestry, tool versions, and VEP metadata. They do not contain the upstream typed build/harmonisation contracts or all generated files.

## 3. Dataflow and real row trace

The exact mapping and row trace are in `docs/POSTGWAS_DATAFLOW.md`. Phase 2B row `row-000000000001` carries backfilled `snp_id=rs1000019`, GRCh37 `2:61997577`, p-value `0.524194113601`, and EA/OA `C/T`. The governed mapping would write `rs1000019/2/61997577/0.524194113601` to PLINK `SNP/CHR/BP/P`.

The contract now preserves that full Phase 2B harmonised artifact as H1, including its non-passing/review rows. The harmonisation boundary verifies the authority's filtered output against H1 and creates a separately identified, deterministic H2 containing only approved rows. Post-GWAS verifies but never constructs H2.

The filtered Phase 2B rows have missing REF/ALT. Local VEP is therefore blocked; EA/OA cannot be repurposed. No reviewed GRCh37 LD panel was found, so this real Phase 2B artifact was not scientifically executed through PLINK.

## 4. Formal handoff

Added `PostGWASRequestV1`, `PostGWASPort`, `PostGWASExecutionV1`, and `AuthoritativePostGWASAdapter`. The request binds:

- H1 full canonical artifact and SHA256;
- H2 analysis-ready canonical artifact and SHA256;
- H2 parent identity, filtering policy/version, and reconciled row counts;
- typed plus serialized `HarmonisationManifestV1` and SHA256;
- typed plus serialized `BuildResolutionV1` and SHA256;
- original build-resolved input identity;
- explicit configuration;
- checksummed reference identities;
- isolated output directory.

The adapter proves H2 is the exact ordered PASS derivative of H1 and that deterministic regeneration yields H2's SHA256. It then calls the existing package CLI on H2 with a fixed argument vector and configured Python/package root. Scientific implementations were not copied.

## 5. Identifier semantics

PLINK receives the exact `snp_id`. Existing rsIDs, dbSNP-backfilled rsIDs, and explicitly supported non-rs identifiers follow the same policy. Missing or duplicate `snp_id` stops. `original_identifier`, `canonical_rsid`, `identifier_source`, and `rsid_backfilled` remain upstream provenance and never silently replace the canonical key.

## 6. Allele semantics

EA/OA remain association alleles. REF/ALT remain genomic assembly alleles. Local VEP requires non-missing, valid explicit REF/ALT plus a registered FASTA/cache identity. Precomputed VEP may be consumed only with explicit build and checksum identity and is recorded as precomputed, not executed.

## 7. Incompatibilities and corrections

| Finding | Impact | Phase 2C disposition |
|---|---|---|
| Phase 2B `snp_id` is absent from post-GWAS automatic aliases | Direct parsing fails | Fixed at adapter boundary with one exact mapping |
| Phase 2B uses `chr/pos/pvalue`; generic contract vocabulary differs | Silent adaptation risk | Explicit fixed mapping, documented and tested |
| Full Phase 2B artifact includes review/non-passing rows | Needed for audit, unsafe for analysis | H1 explicitly permits accountable PASS/REVIEW/EXCLUDED rows; it is never sent to post-GWAS |
| Filtered Phase 2B artifact lacked a first-class contract identity | Hash/provenance mismatch | H2 now has its own identity/SHA256, H1 parent, policy/version, counts, and provenance |
| DL-005 was stricter than necessary at run level | Valid excluded mismatches could block all downstream work | Reconciled: passing mismatches remain prohibited; correctly excluded/reviewed rows stay in H1 and cannot enter H2 |
| Phase 2B REF/ALT are missing | Local VEP cannot run | Fail closed; EA/OA substitution prohibited |
| The underlying parser can lexically accept `NA` as a DNA string | Invalid VCF risk if invoked carelessly | Adapter treats `NA` as missing before local VEP |
| Native manifests do not bind typed upstream contracts | Provenance gap | Integration manifest binds both contract artifacts and hashes |
| Top-level native manifest omits some generated files | Incomplete output registry | Adapter inventories and hashes every scientific output file |
| No reviewed GRCh37 LD panel is locally registered | No real canonical clumping validation | Scientific test skipped |
| No local VEP executable/cache was found | No real VEP validation | Scientific test skipped |

## 8. PLINK validation

Real executable: `PLINK v1.9.0-b.8 64-bit (22 Oct 2024)` at `<CONDA_ROOT>/bin/plink`.

The preserved historical GRCh36/HapMap run was executed in `/tmp/gwas-postgwas-phase2c.Wdw1mY` with `p1=0.0001`, `p2=0.01`, `r2=0.2`, and `kb=250`. Results:

- 1,113,614 reference variants and 164 people passed existing reference QC;
- PLINK reported 76 heterozygous-haploid genotypes;
- 15 clumps were formed from 43 top variants;
- regenerated clump-input SHA256 exactly matched preserved evidence: `d57328af587dbe0e772dc10375f02a406afe464fc7e5798b46a4d13e78ea21c6`;
- regenerated `.clumped` SHA256 exactly matched: `1a887921b453bcd529ef55f5cef339ab834f9f3d9f67834f51e53fb0a9564d2a`;
- locus scientific columns 1–16 exactly matched preserved output, SHA256 `97b1ad51b9a6bdc1956f17826c224ccf344bcee646003da7f9282c4ba364e9ce`;
- full locus-file hash differed because `command_used` records the temporary output path/executable path.

This is real historical component validation only. GRCh36 is prohibited by the new governed build contract and this run does not validate canonical GRCh37/GRCh38 integration.

## 9. VEP validation

No `vep` executable or suitable local cache was found. Real VEP validation was not performed. Synthetic integration consumed explicitly registered precomputed GRCh37 JSON and labelled it accordingly. VEP execution, version/cache compatibility, and biological annotation concordance remain pending.

## 10. Gene mapping and prioritisation

Authoritative unit tests verify coding, overlap, nearest, proximity, nearest ties, build mismatch, and stable ordering. The synthetic artifact-level adapter run reloaded `gene_prioritisation.tsv`, found `ENSG1` first from missense/overlap evidence, and verified the embedded limitation that prioritisation does not establish causality. Repeatability is covered by order-reversal tests in the authoritative suite.

## 11. Provenance captured

The integration manifest records run/analysis IDs, both H1 and H2 hashes, H2 parent hash and filtering policy/version, build/harmonisation hashes, build, authoritative repository commit/dirty state and pin state, adapter repository commit/dirty state, configuration hash, PLINK version/parameters, LD identity/build/ancestry, VEP metadata/mode, gene-mapping configuration, deterministic-prioritisation label, runtime, warnings, and hashes for every generated scientific artifact. `ResultManifestV1` records acceptance checks and outputs.

## 12. Test results

Baseline before Phase 2C:

- authoritative package: 38 passed;
- integration package: 90 passed, 25 skipped.

Phase 2C-specific:

- contract: 7 passed (including five H1/H2 contract cases);
- regression: 9 passed (identifier semantics plus H1→H2 artifact lineage/determinism);
- adapter integration: 15 passed;
- real canonical GRCh37 PLINK tests: 0 executed, 1 skipped;
- real local VEP tests: 0 executed, 1 skipped;
- manual real historical PLINK component run: 1 completed successfully.

Complete validation after implementation:

- authoritative package: 38 passed, 0 failed, 0 skipped;
- integration package: 130 passed, 0 failed, 27 skipped.
- full contract directory: 48 passed;
- full regression directory: 9 passed;
- full integration directory: 67 passed, 21 skipped;
- full scientific directory: 3 passed, 6 skipped.

The additional 25 non-Phase-2C skips belong to pre-existing build/harmonisation/end-to-end external-reference gates. No aggregate scientific accuracy score was calculated.

## 13. Artifact-level validation

The H1/H2 regression path writes a full artifact with PASS/REVIEW/EXCLUDED rows, writes and reloads deterministic H2, checks exact ordered PASS content and `source_row_id` lineage, and regenerates H2 twice to prove byte-identical SHA256. Separate failure cases reject REVIEW leakage, EXCLUDED leakage, wrong/missing parent identity, count disagreement, lineage failure, and H2 checksum mutation.

The synthetic controlled post-GWAS path invoked the real authoritative Python package with a fake PLINK executable and registered precomputed VEP fixture. It wrote and reloaded PLINK input, loci, gene evidence, gene ranking, report, native manifests, result JSON, adapter configuration, and integration manifest. Tests assert exact `snp_id` propagation (`rs1`, `rs2`), locus membership, first ranked gene (`ENSG1`), limitation text, both H1/H2 hashes, and output SHA256 values.

This validates software contracts and artifact propagation, not biological correctness. A real canonical GRCh37 artifact-level execution remains pending.

## 14. Scientific limitations and unresolved decisions

1. Register and independently review an ancestry-appropriate GRCh37 LD panel with BED/BIM/FAM checksums.
2. Register and test local VEP executable/version/cache/FASTA for the same build.
3. Define whether precomputed VEP evidence is acceptable for the final release or only for regression.
4. Validate identifier overlap between canonical `snp_id` and the selected LD panel; existence/uniqueness alone does not ensure overlap.
5. Pin and review the gene interval reference and proximity window for substantive analysis.
6. Native manifest paths are absolute and therefore machine-specific, although hashes preserve identity.
7. Historical Project 4 ancestry is declared EUR from the prior run; that declaration was not independently revalidated in Phase 2C.
8. The H1→H2 policy is contractually and computationally validated, not independent biological validation of row dispositions.

## 15. Recommended next task

With the principal Phase 2C commit and final four-file review correction accepted, the next scientific task should supply a reviewed GRCh37 ancestry-matched LD panel for one real canonical PLINK artifact-level case, followed separately by pinned VEP/cache/FASTA and an approved REF/ALT population mechanism. Do not begin literature or supervisor integration before these deterministic validation gaps are explicitly accepted or closed.
