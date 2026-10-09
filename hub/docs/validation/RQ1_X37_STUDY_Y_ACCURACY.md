# x37_controlled and study_y_grch37 accuracy check — runs anj-x37_controlled, anj-study_y_grch37, 2026-10-08

> Validation record (summary only). This is the same exhaustive H2-vs-input check and independent GRCh37 FASTA
> check used for Howard ([HOWARD_ACCURACY.md](HOWARD_ACCURACY.md)). Scripts and outputs are kept locally and not
> committed. It checks software accuracy against the run's own input and the GRCh37 reference; it is not biological
> validation.

Both runs used `run_agent.py` with the benchmark policy and qwen3:4b (configs at commit fc0535b), with the harmoniser
pinned at a5a6071. Both are finalised in the local, gitignored store `results/my_tests`.

## Inputs

| Item | x37_controlled (GCST90270927, gastric ulcer) | study_y_grch37 (GCST003766, subjective well-being) |
|---|---|---|
| Input extract | `study_x37_controlled_chr1_10000.tsv`, 10,000 rows, SHA256 `3e9faa88…ad55acd80` | `study_y_author_chr1_10000.tsv`, 10,000 rows, SHA256 `547047d0…5f48` |
| Build call | RESOLVED GRCh37 HIGH (match rate 1.0 vs 0.0) | RESOLVED GRCh37 HIGH (0.9987 vs 0.0) |
| H2 (analysis-ready) | 8,638 rows, SHA256 `1112659f14baab05677f37d361bbb7bfc74d0f54425100024d0f1665be4d6f10` | 8,498 rows, SHA256 `50a2af4c28ed2581cdfb662860f343a0fcd7b1c38f105de7804ee5c8eb1cb708` |
| H1 (full) | 10,000 rows, SHA256 `60bd2490d11eeee444c9d4f5ccecdddf0d6bc774d5ade69bb0414b485d6087d1` | 10,000 rows, SHA256 `af8afb058d5a3465683a41e1df63451ea23cf252b61c7517605802e204375087` |
| FASTA | `human_g1k_v37.fasta`, SHA256 `2f9cd9e8…d1fa81f` | same |

Each H2 row is matched to its input row through `source_row_id`. Expected values per transformation class are
computed independently from the input, as for Howard:
- NO_CHANGE: EA = effect allele, OA = other allele, beta and EAF unchanged.
- ALLELE_SWAP: alleles swapped, beta negated, EAF = 1 − EAF.

The only difference from the Howard script is the input column names. The extracts have no per-variant N and the
study configs declare none, so `n_cases`/`n_controls` are checked to be `NA` instead of equal to an input N.

## (i) Exhaustive H2-vs-input comparison (all H2 rows)

| Check | x37 NO_CHANGE (5,859) | x37 ALLELE_SWAP (2,779) | study_y NO_CHANGE (4,359) | study_y ALLELE_SWAP (4,139) |
|---|---|---|---|---|
| Identifier, chromosome, position (and original position) | 0 errors | 0 errors | 0 errors | 0 errors |
| Effect / other allele | 0 | 0 | 0 | 0 |
| Beta sign | 0 | 0 | 0 | 0 |
| Beta magnitude (rel. tol. 1e-9) | 0; max dev. 0.0 | 0; max 0.0 | 0; max 0.0 | 0; max 0.0 |
| EAF (abs. tol. 1e-6) | 0; max dev. 0.0 | 0; max 4e-8 | 0; max 0.0 | 0; max 4e-8 |
| Standard error (exact decimal) | 0 | 0 | 0 | 0 |
| p-value (exact decimal) | 0 | 0 | 0 | 0 |
| n_cases / n_controls = NA | 0 | 0 | 0 | 0 |

**Total: 0 errors in 17,136 rows.** The strand-complement classes do not occur (0 rows), so they are not validated
here.

H1-vs-H2 swap reconciliation: the manifest counts ALLELE_SWAP over H1 (x37 2,797; study_y 4,142). Of these, 18 and 3
rows are REVIEW, not PASS, so they are not in H2:
- x37: 18 `multiallelic_requires_review`
- study_y: 1 `dbsnp_mismatch` and 2 `dbsnp_no_match`

## (ii) Independent GRCh37 reference check (all H2 SNVs)

All H2 rows are SNVs. The GRCh37 base at CHR:POS is compared with `other_allele`, as for Howard.

| Reader | x37 SNVs | Mismatches | study_y SNVs | Mismatches |
|---|---|---|---|---|
| pysam 0.22.1 `FastaFile.fetch` (harmoniser environment) | 8,638 | **0** | 8,498 | **0** |
| Independent pure-Python `.fai` offset reader (hub environment) | 8,638 | **0** | 8,498 | **0** |

## (iii) Quarantined palindromic variants (from H1)

| | x37 | study_y |
|---|---|---|
| Palindromic rows quarantined (REVIEW, 0 in H2) | 1,307 | 1,496 |
| … with p < 5e-8 / p < 1e-5 | 0 / 0 | 0 / 0 |
| p-value in H1 equals input (exact) | 1,307 / 1,307 | 1,496 / 1,496 |

Unlike Howard, where 87 genome-wide-significant palindromes were quarantined, neither extract loses a significant
signal to palindrome quarantine.

## Limitations

- The extracts are 10,000 chromosome-1 rows each, so complement classes and indels are not exercised.
- N/Neff are NA by design (no per-variant N), so sample-size propagation is not tested here; Howard run c covers it.
- `x38_controlled` is not included: it paused at the build gate (GRCh38, MEDIUM) and produced no H1/H2.
