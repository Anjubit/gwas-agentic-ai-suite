# Post-GWAS Dataflow

## Authoritative implementation

`<REPO_ROOT>/postgwas` at starting commit `5a1ff0fea90fc3d257e0f6f6e2f7595897b200a1` is the deterministic authority. Its installed package version is `0.1.0`; its CLI entry point is `gwas-postgwas = gwas_postgwas.cli:main`. No LLM participates.

The public workflow functions are `clump_summary_statistics`, `map_loci_to_genes`, `prioritise_gene_evidence`, and `run_pipeline`. Supporting public objects include `LDReferencePanel`, `ClumpConfig`, `Plink19Backend`, `LocalVEPBackend`, `VEPConfig`, `CanonicalVariant`, `LocusRecord`, `GeneEvidence`, `GenePriority`, and `RunManifest`.

## Exact Phase 2B handoff

The harmonisation boundary preserves the full governed artifact as `HarmonisationManifestV1.canonical_output` (H1), validates the authority's filtered output, and emits `analysis_ready_output` (H2) by deterministic policy `gwas_agentic_ai.harmonisation.analysis_ready@1.0.0`. H1 is not overwritten. H2 records H1's full `ArtifactRefV1`, both row-disposition counts removed from H1, and its filtering policy.

The post-GWAS adapter verifies both H1 and H2, exact ordered `source_row_id` lineage, content-derived counts, and byte-deterministic H2 regeneration. It executes the authoritative package on H2 only. It never opens the original raw GWAS as scientific input; that file is read solely to verify its upstream hash.

| Phase 2B field | Post-GWAS canonical field | Scientific use |
|---|---|---|
| `source_row_id` | boundary identity only | Must be non-empty and unique; not passed to PLINK as a variant identifier |
| `original_identifier` | retained in immutable source artifact | Never substituted into PLINK input |
| `snp_id` | `variant_id` | Exact value written to PLINK `SNP`; must be non-empty and unique |
| `canonical_rsid` | retained provenance | Does not silently replace `snp_id` |
| `identifier_source` / `rsid_backfilled` | retained provenance | Identifies input versus dbSNP-backed identifier state |
| `chr` | `chromosome` | Written to PLINK `CHR` |
| `pos` | `position` | Written to PLINK `BP` |
| `pvalue` | `p_value` | Written to PLINK `P` without scale inference |
| `effect_allele` / `other_allele` | EA/OA | Validated but not written to the four-column clump input |
| `reference_allele` / `alternate_allele` | REF/ALT | Used for local VEP VCF only when explicitly present and valid |
| `genome_build` | governing build | Must agree with all three versioned contracts and configured references |

The existing post-GWAS alias table does not contain `snp_id`, so automatic parsing of the Phase 2B artifact fails. The adapter supplies the fixed, documented mapping above. It does not fall back to `original_identifier`, `canonical_rsid`, coordinates, or EA/OA.

## Row trace

The accepted Phase 2B H2 artifact contains `row-000000000001`, whose dbSNP-backfilled canonical identifier is `rs1000019`, coordinate is GRCh37 `2:61997577`, EA/OA is `C/T`, and p-value is `0.524194113601`. At the boundary:

1. H1 and H2 hashes, parent identity, policy version, counts, exact PASS subset, and `source_row_id` lineage are checked; then H2 `source_row_id` and `snp_id` are checked for uniqueness.
2. `snp_id=rs1000019` becomes the authoritative package's in-memory `CanonicalVariant.variant_id`.
3. PLINK input would contain `SNP=rs1000019`, `CHR=2`, `BP=61997577`, and `P=0.524194113601`.
4. PLINK selects clump leads and members using the explicitly configured ancestry/build-matched panel and thresholds.
5. The PLINK parser constructs `ParsedClump`; `construct_loci` sorts by p-value/coordinate and creates `LocusRecord` with a deterministic `L####` label.
6. Only selected clump members move to annotation. Local VEP input requires explicit genomic REF/ALT. This row has missing REF/ALT, so local VEP is blocked; its EA/OA cannot be substituted.
7. Approved precomputed VEP JSON may instead be consumed only when its build, checksum, and reference identity are registered.
8. VEP consequences plus optional build-matched gene intervals create overlap, coding, nearest, and proximity `GeneEvidence`.
9. `prioritise_genes` applies deterministic evidence tiers and stable tie breakers; the output is candidate-gene prioritisation, not causal inference.
10. TSV/report artifacts and native manifests are written, reloaded/checksummed by the adapter, and exposed through `PostGWASResultV1` plus `ResultManifestV1`.

This specific Phase 2B row was not run through PLINK because no reviewed GRCh37 ancestry-matched LD panel is locally registered. The executable artifact-level integration uses a synthetic contract fixture and is not biological validation.

## PLINK path

The package writes `SNP/CHR/BP/P` and executes PLINK 1.9 with `--bfile`, `--clump`, `--clump-snp-field SNP`, `--clump-field P`, `--clump-p1`, `--clump-p2`, `--clump-r2`, `--clump-kb`, and `--out`. It resolves the executable, requires a PLINK 1.9 version string, requires BED/BIM/FAM, stops on non-zero exit, and parses `.clumped` `CHR/SNP/BP/P/SP2` fields. Loci produced by this route are LD clumps; the implementation does not relabel distance grouping as LD clumping.

## VEP, mapping, and ranking path

Local VEP is offline/cache mode using VCF input, JSON output, explicit assembly, optional cache directory/version and FASTA, plus `--symbol` and `--canonical`. The adapter additionally requires a registered FASTA and explicit cache identity. Precomputed VEP is recorded as precomputed and is not described as an execution.

Mapping uses transcript consequences and optionally a build-matched interval table. Ranking orders by evidence tier, number of supporting loci, strongest lead p-value, minimum distance, and stable gene ID. It is deterministic and non-probabilistic.
