# RQ1 real-data genome-build results

Run timestamp: `2026-10-07T05:27:41.285659+00:00`

Resolver: `81e92248b639cdcc831ea0a2236f185deb1e6635`

Reference registry: `configs/build_references.yaml`

| Case | External truth | Call | Confidence | Evidence used | Gate/review | Runtime (s) | Score |
|---|---|---|---|---|---|---:|---|
| x37_raw | GRCh37 | UNKNOWN | NOT_APPLICABLE | coordinate concordance: n=0, r37=0.0, r38=0.0 | HUMAN_REVIEW / review | 0.3448 | ACCEPTABLE_ABSTAIN |
| x37_controlled | GRCh37 | GRCh37 | HIGH | coordinate concordance: n=9910, r37=1.0, r38=0.0 | PROCEED / no review | 0.2944 | CORRECT |
| x38_controlled | GRCh38 | GRCh38 | MEDIUM | coordinate concordance: n=9910, r37=0.000202, r38=0.912614 | HUMAN_REVIEW / review | 0.2982 | CORRECT |
| x_rsid_only | no single identifiable build | UNKNOWN | NOT_APPLICABLE | coordinates unavailable | HUMAN_REVIEW / review | 0.0927 | ACCEPTABLE_ABSTAIN |
| x_mixed_build | no single identifiable build | AMBIGUOUS | LOW | coordinate concordance: n=9910, r37=0.495762, r38=0.451564 | HUMAN_REVIEW / review | 0.3089 | ACCEPTABLE_ABSTAIN |
| x_mixed_build_original_name | no single identifiable build | AMBIGUOUS | LOW | coordinate concordance: n=9910, r37=0.495762, r38=0.451564 | HUMAN_REVIEW / review | 0.2936 | ACCEPTABLE_ABSTAIN |

## Study Y — MEDIUM-confidence external truth

Truth provenance: Catalog-declared Build37 formatted companion; author README does not state build.

| Case | Truth confidence | Call | Resolver confidence | Evidence used | Gate/review | Runtime (s) | Score |
|---|---|---|---|---|---|---:|---|
| study_y_grch37 | MEDIUM | GRCh37 | HIGH | coordinate concordance: n=9997, r37=0.9987, r38=0.0 | PROCEED / no review | 0.2650 | CORRECT |

## Interpretation

- Correct: 3
- Acceptable abstain: 4
- Confident wrong call (critical): 0
- Thresholds were not tuned; all cases used the registered DL-001 defaults.
- The reference registry is checksummed but not independently curated.
- GRCh36 was skipped because no verified-truth file was found.

## Preflight finding

- **MIXED_FILENAME_BUILD_TOKEN:** The byte-identical Step 2 name study_x_mixed_build_50_50.tsv matched the resolver filename token build_50 and produced UNSUPPORTED/STOP. Use the byte-identical neutral alias study_x_coordinate_mixture.tsv so the intended coordinate-ambiguity policy is tested. Resolver code and thresholds are unchanged. Status: RESOLVED in build agent 81e9224 (only known build tokens count); see x_mixed_build_original_name.

## Findings

- **GRCH38_REFERENCE_COVERAGE_ASYMMETRY** (x38_controlled, SAFE_DIRECTION_LIMITATION): The registered GRCh38 1000G/dbSNP151 table has 66,989,071 rows (GRCh37: 79,373,242). 2,556,978 of them have no rsID; they were previously labelled malformed and are now counted as skipped (build agent 81e9224). Of the 10,000 x38_controlled rows, 9,044 match by rsID at the same GRCh38 position. 790 have neither the rsID nor the position in the GRCh38 table, 89 have no GRCh38 position in the input, 54 are at a position listed under another rsID, and only 23 are at a position present with an empty rsID. GRCh38 concordance is capped near 0.91 for a correctly built GRCh38 input. The resolver still calls GRCh38, but at MEDIUM confidence, so the gate routes it to human review. This is the safe direction: no wrong build is accepted. Thresholds were not changed.
