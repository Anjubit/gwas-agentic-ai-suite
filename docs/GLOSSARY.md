# Glossary

**GWAS (genome-wide association study).** A study that tests millions of genetic variants
for association with a trait. Its *summary statistics* list, per variant, the position,
the two alleles, the effect size (beta or odds ratio), its standard error and a p-value.

**Variant / SNP / rsID.** A position where people differ in DNA sequence. An SNV or SNP
changes one base. An rsID (for example `rs12345`) is the dbSNP identifier of a variant.

**Indel.** An insertion or deletion of bases. Some files code indels as `I`/`D`; others
write the sequences (for example `CAGGGT`/`CGGT`).

**Genome build (assembly).** The version of the human reference genome that coordinates
refer to, mainly GRCh37 (hg19) or GRCh38 (hg38). The same variant has different positions
in different builds, so mixing builds silently puts data in the wrong place.

**Build resolution.** Deciding which build a file uses, here by checking sampled rsID and
position pairs against GRCh37 and GRCh38 reference tables.

**Harmonisation.** Putting every variant into one consistent, reference-based
representation: the same build, the same allele orientation and the same column meanings,
so that different studies can be compared.

**Effect allele / other allele.** The allele that the effect size refers to, and the other
one. Flipping which is the effect allele flips the sign of beta.

**Allele swap.** The input's effect and other alleles are the reverse of the reference
orientation. Harmonisation exchanges them, negates beta (inverts an odds ratio) and
replaces EAF by 1 − EAF.

**Strand complement.** The alleles are reported on the opposite DNA strand (A↔T, C↔G).

**Palindromic variant.** A variant whose two alleles are complements of each other (A/T or
C/G). Its strand cannot be told from the alleles alone, so its orientation is ambiguous.
Here such variants are quarantined for review.

**EAF (effect allele frequency).** How common the effect allele is in the study sample.

**H1 / H2.** The two harmonisation outputs. **H1** is the full record: every input row with
its fate (PASS, REVIEW or EXCLUDED) and reasons. **H2** is the analysis-ready file with only
the PASS rows, used downstream. H2 is byte-reproducible, so its SHA256 can be compared
between runs.

**QC gate.** An automatic check that stops or pauses the run if quality is not acceptable,
for example the DL-003 drop gate (more than 5 % rows excluded) or the DL-005
reference-mismatch gate.

**LD (linkage disequilibrium).** Nearby variants tend to be inherited together, so their
alleles are correlated (measured by r²). LD comes from a reference panel of genotypes of a
matching ancestry.

**Clumping.** Grouping significant variants that are in LD with a stronger *lead* variant,
so that one signal is reported once. Done here with PLINK 1.9.

**Locus.** A genomic region containing an association signal.

**Guardrail.** A rule checked before every Supervisor action (for example: the action must
be in the allowlist; artifacts must match their checksums). A failed guardrail blocks the
action, stops the run or asks for human review. See [HOW_IT_WORKS](HOW_IT_WORKS.md).

**Supervisor.** The bounded controller that decides the next pipeline step. A *provider*
(a deterministic baseline or a local language model) proposes one action from a legal list;
guardrails check it; a fixed executor runs the corresponding tool. The Supervisor cannot
change data, parameters or thresholds.

**Provider.** The source of Supervisor decisions: `baseline` (deterministic, no model),
scripted or replayed decisions, or `ollama` (a local model such as qwen3:4b).

**Human review.** A pause that only a recorded human decision can resume. The Supervisor
and models can never approve a review.

**Provenance.** The record of where each output came from: inputs, tools, versions,
references, checksums and decisions, so a run can be audited and repeated.

**SHA256.** A fingerprint of a file's exact bytes. Identical SHA256 values mean identical files.
