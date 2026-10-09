# Howard run e — manifest/artifact-only audit

Run: `howard2019-10k-2026-10-06-e`

Method: read-only inspection of the finalized manifest and written artifacts; the pipeline was not re-run. Every entry in `SHA256SUMS` verified successfully.

| Item | Result |
|---|---:|
| Rows in | 10,000 |
| PASS / analysis-ready | 8,378 |
| REVIEW | 1,622 |
| EXCLUDED (governed final disposition) | 0 |
| Review reasons | 1,488 palindromic only; 73 dbSNP mismatch only; 15 dbSNP mismatch + palindromic; 46 indel-ID coding + dbSNP no-match |
| Allele swap / strand complement / swap+complement | 3,943 / 0 / 0 |
| Beta sign flip / OR inversion / EAF inversion | 3,943 / 0 / 3,943 |
| Palindromic quarantined / multiallelic / duplicates | 1,503 / 0 / 0 |
| rsIDs confirmed / backfilled / mismatch / no-match | 9,866 / 0 / 88 / 46 |
| Liftover GRCh37→GRCh38 | 10,000 lifted; 0 unmapped; derived output not independently reference-revalidated |
| Build call | GRCh37, HIGH, coordinate concordance; 9,863/9,866 GRCh37 matches vs 0/9,866 GRCh38 |
| Runtime | 43.265 s overall timestamp span; 0.338 s build adapter; 24.770 s harmonisation adapter; 23.094 s harmoniser internal |
| Provenance completeness | **PARTIAL** |

The apparent “excluded” discrepancy is terminology, not a row-count mismatch: the QC file calls 1,622 rows `qc_excluded_rows`/`failed_filtered`, while the governed full-artifact contract retains them as `REVIEW`; they are removed from the analysis-ready artifact. The final contract therefore reconciles as 8,378 PASS + 1,622 REVIEW + 0 EXCLUDED = 10,000.

Main provenance gaps: there is no explicit manual-intervention ledger; the orchestration repository was dirty and unpinned; reference source URLs/independent curation are absent; the FASTA identity says `MANUAL_PIN_RECOMMENDED`; the GRCh38 build index reports 2,556,978 malformed rows; and overall runtime is derived from timestamps rather than stored directly. Reference file paths, byte sizes, checksums, tool commits, package versions, transformation counts, and output hashes are otherwise recorded in the companion JSON.

Detailed machine-readable result: [HOWARD_RUN_E_ARTIFACT_AUDIT.json](HOWARD_RUN_E_ARTIFACT_AUDIT.json)
