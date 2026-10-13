# How it works

This page walks through the pipeline in plain language. Words in *italics* are explained
in the [glossary](GLOSSARY.md). Detailed design records are in `hub/docs/` (for example
`ARCHITECTURE.md`, `GUARDRAILS.md`, `DECISION_LOG.md`).

## The big picture

A GWAS *summary-statistics* file lists, for each genetic variant, its position, its two
alleles and how strongly it is associated with a trait. Before such a file can be compared
with other data, someone must check which *genome build* its coordinates use, put every
variant into a consistent orientation (*harmonisation*), remove or flag doubtful rows, and
only then look for associated regions and genes.

The suite does these steps with deterministic tools and puts one bounded *Supervisor* in
charge of the order of steps:

```text
summary statistics
   │
   ▼
1. Build resolution      build-resolver/   which genome build? (GRCh37 / GRCh38 / unknown)
   │  build gate: only a HIGH-confidence GRCh37 call continues
   ▼
2. Harmonisation         harmoniser/       align alleles to the GRCh37 reference
   │  writes H1 (every row, with PASS / REVIEW / EXCLUDED) and H2 (PASS rows only)
   ▼
3. QC gates              hub/              drop gate, reference-mismatch gate, H1/H2 checks
   │  a failed gate pauses the run for human review
   ▼
4. Post-GWAS             postgwas/         LD clumping, loci, positional gene mapping, ranking
   ▼
5. Literature            literature/       PubMed / Europe PMC retrieval for ranked genes
   ▼
6. Report                hub/              deterministic report + hash-chained provenance
```

## The steps

**1. Build resolution.** A label such as "hg19" in a file name is treated as a claim, not
evidence. The resolver samples variants (seeded, so it is repeatable) and checks whether
their rsID and position match a GRCh37 or a GRCh38 reference table. It returns a build with
a confidence (HIGH, MEDIUM, LOW) or says UNKNOWN / AMBIGUOUS. Under decision DL-001 the hub
lets only HIGH continue; anything else goes to human review.

**2. Harmonisation.** The harmoniser maps the input columns explicitly (no guessing),
checks every variant against the GRCh37 reference with GWASLab, and records what it did to
each row: no change, *allele swap* (effect and other allele exchanged, beta negated, *EAF*
replaced by 1 − EAF), strand complement, or swap plus complement. *Palindromic* variants
(A/T, C/G) cannot be oriented safely and are quarantined for review. Two files come out:
**H1**, the full record of all input rows, and **H2**, the analysis-ready PASS rows.

**3. QC gates.** The hub refuses to hand data on if anything is inconsistent:
- *DL-003 drop gate*: if more than 5 % of rows are excluded, the run pauses for review.
- *DL-005 reference-mismatch gate*: no reference-mismatch row may reach H2.
- H1/H2 lineage and checksums must match; a verdict that contradicts its own numbers
  pauses the run (`QC_GATE_INCONSISTENT`).

**4. Post-GWAS.** PLINK 1.9 groups associated variants into *clumps* using *LD* from an
ancestry-matched reference panel, defines loci, maps nearby genes by position (VEP
annotation was not run in the validated configuration: `positional_only`), and ranks
candidate genes by explicit evidence tiers. A ranking is a list of hypotheses, not proof
that a gene is causal.

**5. Literature.** For the top-ranked genes, the evidence adapter retrieves PubMed and
Europe PMC records with full query provenance and checks that every cited identifier was
actually returned. In the validated path no language model writes the evidence summary.

**6. Report.** The hub writes a deterministic report, a run manifest and a decision log.
Every artifact has a SHA256 checksum, and every Supervisor decision is hash-chained to the
one before it.

## The Supervisor loop

At each step:

1. A deterministic **router** lists the legal next actions for the current state, for
   example `RESOLVE_BUILD`, `HARMONISE`, `VALIDATE_HARMONISATION`, `RUN_POST_GWAS`,
   `GENERATE_REPORT`, plus `REQUEST_HUMAN_REVIEW` and `STOP`. If only one action is
   legal it runs without asking the model (`FORCED_SINGLE_ACTION`).
2. The **provider** proposes one action from that list as schema-checked JSON. Providers
   are interchangeable: a deterministic baseline, scripted or replayed decisions, or a
   local Ollama model such as qwen3:4b with a pinned digest.
3. **Guardrails** check the proposal before anything runs.
4. A fixed **executor** calls the matching tool adapter. The model never supplies
   parameters, paths or commands.
5. The result is recorded, and the loop continues until the report is written, the run
   stops, or a human review is needed. A paused run resumes only after a recorded human
   decision; the Supervisor and models can never approve their own reviews.

### Guardrails (from `hub/docs/GUARDRAILS.md`)

| ID | Check | On failure |
|---|---|---|
| G1 | action is in the allowlist | block |
| G2 | action is legal from the current state | block |
| G3 | action carries no parameters | block |
| G4 | artifact IDs are registered and exactly the required set | block |
| G5 | referenced artifacts re-hash to their recorded SHA256 and size | stop (integrity) |
| G6/G8 | prerequisite stage passed; an unapproved review gate needs review | block / human review |
| G7 | an open scientific gate allows only review or stop | block |
| G9 | too many identical consecutive actions | human review |
| G10 | too many tool failures | human review |
| G11 | step budget (checked before calling the model) | stop |
| G12 | too many consecutive blocks | stop |
| G13 | a stop before completion is never reported as success | — |
| G14 | cloud model without explicit approval | stop before any call |

The deterministic baseline provider follows the same loop with no model. That is why the
Howard H2 checksum can be reproduced exactly with `--provider baseline`.
