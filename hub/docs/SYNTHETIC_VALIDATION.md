# Synthetic end-to-end validation

> **SYNTHETIC VALIDATION DATA — NOT REAL BIOLOGICAL DATA.** This is software and orchestration validation against a
> planted truth set. It is not biological validation.

## Method

1. **Reference sites** (`scripts/synthetic_validation/select_reference_sites.py`, harmoniser environment, read-only):
   - Sites are taken by fixed stride from the build agent's GRCh37 1000 Genomes / dbSNP 151 table, with 5 dense
     40-site signal windows.
   - Only autosomal, non-multiallelic biallelic SNVs are used.
   - Each site is kept only if the GRCh37 FASTA REF equals the table's REF and the harmoniser's dbSNP 157 VCF has
     the same REF, ALT and rsID.
   - The unique GRCh38 position is recorded when one exists (3,468 of 9,968 sites have none and carry no liftover
     expectation).
2. **Generator** (`gwas_agentic_ai.synthetic.generator`, seed 20261001):
   - Synthetic effects, SEs, EAFs and p-values; OR = exp(beta).
   - About 50% of background rows are written in swapped orientation.
   - Planted cases: aligned, allele swap, strand complement, swap+complement, palindromic A/T and C/G, reference
     mismatch, duplicate pairs, missing rsID (dbSNP backfill), null p, genome-wide-significant leads, and optionally
     missing SE and invalid p.
3. **Truth set:**
   - Expected outcomes come from the documented harmoniser semantics (`docs/HARMONISATION_TRANSFORMATIONS.md`, the
     palindrome, duplicate and dbSNP policies, and the hub's `row_disposition`) and from the reference facts.
   - It is written and hashed (`truth/truth_manifest.json`) before any tool runs, stored only under `truth/`, and
     never given to a tool or the Supervisor.
   - After the run, a scan confirms that no Supervisor-visible file mentions its path, name or hash.
4. **Synthetic post-GWAS references** (no GRCh37 LD panel, VEP or gene reference exists locally):
   - a deterministic synthetic PLINK panel (500 individuals, LD only inside signal windows);
   - `SYNGENE###` intervals;
   - VEP-format synthetic annotation JSON (VEP not executed).

   All of these are labelled synthetic in their identities.
5. **Run** (`scripts/synthetic_validation/run_synthetic_validation.py run`):
   - Phase 3 Supervisor with the `DeterministicBaselineProvider`.
   - The real `GenomeBuildResolverAdapter`, `AuthoritativeHarmonisationAdapter`, `AuthoritativePostGWASAdapter`
     (gwas-postgwas 0.1.0 with PLINK 1.9) and `AuthoritativeEvidenceAdapter`, the last with live PubMed and
     Europe PMC.
   - All four are declared `REAL`.
6. **Evaluate** (`... evaluate`): per-category truth comparison (no combined score), row-level table, deterministic
   SVG plots from H1/H2 and the gene ranking, a report embedding the hash-verified Supervisor report, and a
   top-level `SHA256SUMS`.

## Runs (all retained, none overwritten)

| Directory | Outcome | Cause |
|---|---|---|
| `results/synthetic_validation/` (run 001) | Paused at `REPEATED_TOOL_FAILURE` review after 3 identical harmoniser failures | **Harmoniser defect:** GWASLab `basic_check` silently removes rows with p > 1 or missing SE. The harmoniser's row-identity check then aborts (`GWASLabStateError`) instead of excluding them row by row as its QC profile and DL-002 document. The pending review is left for a human. |
| `results/synthetic_validation_002/` | Paused at `REPEATED_TOOL_FAILURE` review after 3 post-GWAS failures | **Harness error:** a relative LD-panel path was passed to a tool running in another working directory. Fixed (absolute paths). |
| `results/synthetic_validation_003/` | **COMPLETED / WORKFLOW_COMPLETE**, 7 steps | Missing-SE and invalid-p cases were not planted (explicit flag, reason recorded). Otherwise identical method. |

## Run 003 results (planted rows: 155)

| Category | Tested | Correct | Incorrect |
|---|---|---|---|
| Classification (reference alignment status) | 155 | 155 | 0 |
| Allele transformations (EA/OA + label) | 55 | 55 | 0 |
| Beta sign flips | 40 | 40 | 0 |
| OR reciprocal transformations | 40 | 40 | 0 |
| EAF → 1 − EAF (pre-specified abs ≤ 1e-9) | 40 | 22 | **18** |
| No-change preservation | 65 | 65 | 0 |
| Exclusions | 0 | – | – (not planted; see run 001) |
| Review assignments | 45 | 45 | 0 |
| PASS rows retained in H2 | 110 | 110 | 0 |
| Reference mismatch | 15 | 15 | 0 |
| Palindromic A/T and C/G | 20 | 20 | 0 |
| Duplicate variants | 10 | 10 | 0 |
| rsID confirmation / backfill | 120 | 120 | 0 |
| p-value preservation | 155 | 155 | 0 |
| Derived GRCh38 liftover position | 110 | 110 | 0 |

**EAF finding:** all 18 failures differ by at most 4e-8. GWASLab's `check_range` casts EAF to float32
(`float32(1) − float32(0.8683) = 0.13169998`). A post-hoc, separately labelled diagnostic confirms all 40 values
fall within float32 representation (≤ 1e-7). The pre-specified result is still reported as 22/40.

**Live retrieval:** queries contained only `SYNGENE### synthetic validation trait genome-wide association study`.
- PubMed returned 5 records per query (the same 5 generic papers, because the search relaxed the unknown
  identifiers); Europe PMC returned 0.
- OpenAlex received the 5 public DOIs for access enrichment.
- These results validate retrieval and provenance behaviour only, not relevance.

## Integration defect found and fixed (Phase 3)

The evidence-target policy (v1.0.0) selected genes by a `prioritisation_score` column that the real
`gwas-postgwas` ranking does not produce. Policy v1.1.0 selects by the tool's own `rank`, with ties broken by
symbol. Fixtures now emit the real tool's columns.

## Limitations

- Synthetic statistics and synthetic post-GWAS references: loci, gene mapping and ranking describe synthetic
  structure only.
- Liftover-failure cases and the exclusion categories were not validated in run 003.
- Agreement shows conformance to documented semantics on planted cases, not general correctness.
