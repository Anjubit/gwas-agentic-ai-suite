# Synthetic Validation Report — synthetic-validation-003

> **SYNTHETIC VALIDATION RUN — NOT REAL BIOLOGICAL DATA**

- Generated: 2026-10-01T02:47:36.844647+00:00
- Final status: COMPLETED (WORKFLOW_COMPLETE); steps 7; tool execution mode REAL on synthetic data; provider deterministic-baseline
- Variants: 9973; planted rows: 155; seed 20261001
- Build: RESOLVED GRCh37 (HIGH), gate PASS
- Harmonisation: H1 9973 rows; H2 8425; excluded 0; review 1548; DL-003 review False; DL-005 review False

## Truth-set validation (separate categories; no combined score)

| Category | Tested | Correct | Incorrect |
|---|---|---|---|
| classification (reference alignment status) | 155 | 155 | 0 |
| allele transformations (EA/OA + transformation label) | 55 | 55 | 0 |
| beta sign flips | 40 | 40 | 0 |
| odds-ratio reciprocal transformations | 40 | 40 | 0 |
| EAF → 1 − EAF transformations | 40 | 22 | 18 |
| no-change preservation (beta, OR, EAF, alleles) | 65 | 65 | 0 |
| exclusions (EXCLUDED + reason) | 0 | 0 | 0 |
| review assignments (REVIEW + bucket) | 45 | 45 | 0 |
| PASS rows retained in H2 | 110 | 110 | 0 |
| reference-mismatch tests | 15 | 15 | 0 |
| palindromic tests (A/T, C/G) | 20 | 20 | 0 |
| duplicate-variant tests | 10 | 10 | 0 |
| rsID confirmation/backfill | 120 | 120 | 0 |
| p-value preservation | 155 | 155 | 0 |
| derived GRCh38 liftover position | 110 | 110 | 0 |

Post-hoc diagnostics (reported separately; they never replace a pre-specified check):

- EAF → 1 − EAF within float32 representation: 40/40 within rule (abs(expected − observed) ≤ 1e-7 (float32 carries ~7 significant digits; input EAF has 4 decimals)); max |Δ| 4e-08
- Root cause: Investigated after run 003: GWASLab check_range casts EAF to float32 (gwaslab/qc/qc_sanity_check.py, dtype='float32'), e.g. float32(1) − float32(0.8683) = 0.13169998. The strict pre-specified tolerance (1e-9) is kept as the reported result.

Truth set `truth/truth_set.tsv` SHA256 0f5700a61da35c9d521a22b3a9aa07646a390d8fbc5c005ebe6f5c3f9de13284; unchanged: True; withheld from Supervisor/tools: True.

## Transformation examples

- **reference_mismatch** (reference_mismatch-001, PASS): input EA=A OA=T beta=-0.00460499 EAF=0.4159 → output EA=A OA=T beta=-0.00460499 EAF=0.4159; expected EA=A OA=T beta=-0.00460499 EAF=0.4159
- **allele_swap** (allele_swap-001, PASS): input EA=T OA=C beta=0.00460433 EAF=0.4742 → output EA=C OA=T beta=-0.00460433 EAF=0.5258; expected EA=C OA=T beta=-0.00460433 EAF=0.5258
- **aligned** (aligned-001, PASS): input EA=C OA=A beta=-0.00760565 EAF=0.8399 → output EA=C OA=A beta=-0.00760565 EAF=0.8399; expected EA=C OA=A beta=-0.00760565 EAF=0.8399
- **missing_rsid** (missing_rsid-001, PASS): input EA=A OA=G beta=-0.00112519 EAF=0.1584 → output EA=A OA=G beta=-0.00112519 EAF=0.1584; expected EA=A OA=G beta=-0.00112519 EAF=0.1584
- **swap_and_complement** (swap_and_complement-001, FAIL): input EA=G OA=A beta=0.0113827 EAF=0.8683 → output EA=T OA=C beta=-0.0113827 EAF=0.13169998; expected EA=T OA=C beta=-0.0113827 EAF=0.1317
- **strand_complement** (strand_complement-001, PASS): input EA=A OA=C beta=-0.00459912 EAF=0.6452 → output EA=T OA=G beta=-0.00459912 EAF=0.6452; expected EA=T OA=G beta=-0.00459912 EAF=0.6452
- **duplicate_pair** (duplicate_pair-001, PASS): input EA=G OA=T beta=0.00747244 EAF=0.4812 → output EA=G OA=T beta=0.00747244 EAF=0.4812; expected EA=G OA=T beta=0.00747244 EAF=0.4812
- **palindromic_at** (palindromic_at-001, PASS): input EA=T OA=A beta=-0.00861963 EAF=0.2845 → output EA=T OA=A beta=-0.00861963 EAF=0.2845; expected EA=T OA=A beta=-0.00861963 EAF=0.2845
- **palindromic_cg** (palindromic_cg-001, PASS): input EA=G OA=C beta=0.00247967 EAF=0.3902 → output EA=G OA=C beta=0.00247967 EAF=0.3902; expected EA=G OA=C beta=0.00247967 EAF=0.3902
- **genome_wide_significant** (genome_wide_significant-001, PASS): input EA=T OA=C beta=0.0818005 EAF=0.8520 → output EA=T OA=C beta=0.0818005 EAF=0.852; expected EA=T OA=C beta=0.0818005 EAF=0.8520
- **null_pvalue** (null_pvalue-001, PASS): input EA=A OA=G beta=0.00247072 EAF=0.7993 → output EA=A OA=G beta=0.00247072 EAF=0.7993; expected EA=A OA=G beta=0.00247072 EAF=0.7993

## Plots

- Manhattan plot (H2 analysis-ready rows): `plot:manhattan` (SHA256 1de744ad6908085ea8fde22b027b06df227321dc79952dc1170431073086d13a); source `synthetic-validation-003:harmonisation:1:analysis-ready`; filter: all H2 analysis-ready (PASS) rows; no further filtering; lines at 5e-8 and 1e-5; values 8425
- QQ plot (H2 analysis-ready rows): `plot:qq` (SHA256 e79dd76f3f53023ebfc67f30c04a8a754b985326d75c567eb21fd091d49717c9); source `synthetic-validation-003:harmonisation:1:analysis-ready`; filter: all H2 analysis-ready (PASS) rows; no further filtering; values 8425
- P-value distribution (H2): `plot:pvalue_hist` (SHA256 54bf7156c1e69d46643b8b2e62fc838939cd06444481d1cef57cb5f3f2631c73); source `synthetic-validation-003:harmonisation:1:analysis-ready`; filter: all H2 analysis-ready (PASS) rows; no further filtering; 20 bins on [0, 1]; values 8425
- BETA distribution (H2, harmonised orientation): `plot:beta_hist` (SHA256 8fd46dd8d8b0d4d8fd79254a16894c24fae8741ead67c18530bc40655f231634); source `synthetic-validation-003:harmonisation:1:analysis-ready`; filter: all H2 analysis-ready (PASS) rows; no further filtering; 40 bins on [−0.0918918, 0.0918918]; values 8425
- EAF distribution (H2, harmonised effect allele): `plot:eaf_hist` (SHA256 12908d4c05371e7727126a12b5d4fa15a446d2b9f9d65844067b6172c86c00c8); source `synthetic-validation-003:harmonisation:1:analysis-ready`; filter: all H2 analysis-ready (PASS) rows; no further filtering; 20 bins on [0, 1]; values 8425
- H1 row disposition (governed H1→H2 rule): `plot:qc_status` (SHA256 d4d66b13c0e6ab0574f83207865ca5ad8f6e10574641cac155cba081530d1f01); source `synthetic-validation-003:harmonisation:1:canonical`; filter: all H1 rows; disposition by the hub's governed row_disposition rule; values 9973
- H1 reference-alignment status: `plot:alignment_status` (SHA256 70225822147776b612c5b2947dcee364489a323c86f4405c9c433c5ae2dec79f); source `synthetic-validation-003:harmonisation:1:canonical`; filter: all H1 rows; values 9973
- Top-ranked synthetic genes (post-GWAS rank): `plot:top_genes` (SHA256 9452bb5b4887370e0aa378c9f1d4542c0470bad1defd6815c138f238d35205d0); source `native-output-4`; filter: first 10 rows in the tool's rank order; bar length = N + 1 − rank; values 5

## Literature evidence (live)

- EvidencePort REAL; retrieval LIVE; PubMed LIVE; Europe PMC LIVE; timestamp 2026-10-01T02:45:07.795194+00:00; retriever literature-evidence-agent 0.2.0 @ 84899f04bc00
- Results PubMed 15, Europe PMC 0; unique 5; bundle synthetic-validation-003-evidence-1-bundle:artifact SHA256 c1560f1abdc10021728526d3f646e1dd141a620d1535ca2535cc207c6105048c
- Hosts: eutils.ncbi.nlm.nih.gov (PubMed E-utilities), www.ebi.ac.uk/europepmc (Europe PMC REST), api.openalex.org: contacted for 5 DOI-bearing record(s)
- Data sent: PubMed and Europe PMC: query strings only (synthetic gene identifier + synthetic trait text + the fixed policy template words 'genome-wide association study'); OpenAlex: the DOIs of 5 public record(s) returned by the searches (retriever access enrichment). No synthetic rows, variants, alleles, effect sizes, truth data, local paths or hashes were sent.
- Search engines may relax or drop unmatched query terms (e.g. the synthetic gene identifiers); retrieved records are therefore not evidence about the synthetic genes.
- Query sent (EUROPE_PMC): `SYNGENE006 synthetic validation trait genome-wide association study` → 0
- Query sent (PUBMED): `SYNGENE006 synthetic validation trait genome-wide association study` → 5
- Query sent (EUROPE_PMC): `SYNGENE016 synthetic validation trait genome-wide association study` → 0
- Query sent (PUBMED): `SYNGENE016 synthetic validation trait genome-wide association study` → 5
- Query sent (EUROPE_PMC): `SYNGENE020 synthetic validation trait genome-wide association study` → 0
- Query sent (PUBMED): `SYNGENE020 synthetic validation trait genome-wide association study` → 5
- Live literature retrieval validates retrieval and provenance behaviour only. It does not validate biological relevance, semantic claim support, evidence quality or causality.

## Supervisor decisions

| Step | Proposed by | Action | Guardrail | Rule | Result |
|---|---|---|---|---|---|
| 1 | deterministic-baseline | RESOLVE_BUILD | ALLOW | ALLOW | PASS |
| 2 | deterministic-baseline | HARMONISE | ALLOW | ALLOW | PASS |
| 3 | deterministic-baseline | VALIDATE_HARMONISATION | ALLOW | ALLOW | PASS |
| 4 | deterministic-baseline | RUN_POST_GWAS | ALLOW | ALLOW | PASS |
| 5 | deterministic-baseline | SEARCH_LITERATURE | ALLOW | ALLOW | PASS |
| 6 | deterministic-baseline | GENERATE_REPORT | ALLOW | ALLOW | PASS |
| 7 | deterministic policy (single legal action) | STOP | ALLOW | ALLOW | STOP: WORKFLOW_COMPLETE |

Human review events: 0.

## Provenance

- Supervisor report `synthetic-validation-003:final-report` SHA256 2433aab6471d0a3889bd79eb697c669b46fbcc83887910b5f81c8f1f9c38ff4d
- Run SHA256SUMS verified: True; decision-log chain: True

## Limitations

- All summary statistics are synthetic (fixed-seed generator); only the variant sites, alleles, rsIDs and reference sequences are real GRCh37 reference facts. This is software/orchestration validation, not biological validation.
- The LD panel, gene intervals and VEP-format annotations are SYNTHETIC; VEP was not executed. Post-GWAS loci, gene mapping and ranking therefore describe synthetic structure only.
- Truth expectations come from the documented harmoniser semantics and reference facts, fixed and hashed before any tool ran; agreement shows conformance to those semantics on planted cases, not general correctness.
- Liftover-failure cases were not planted (no independent reference-backed failure sites).
- This report documents Supervisor orchestration. It is not biological validation.
- All scientific results were produced and validated by deterministic tools; the Supervisor only selected workflow actions within a deterministic policy.
- Gene ranking is deterministic prioritisation, not causal inference.
- Effect/other alleles (EA/OA) are never interpreted as genomic REF/ALT.
- Literature retrieval establishes retrieval provenance only, not claim support, relevance, entailment, evidence quality or causality.
- Model-stated action reasons are recorded only in the decision log and are not report facts.
- Tool execution modes (REAL/FIXTURE/MOCK) are operator declarations recorded in the hashed run state.
