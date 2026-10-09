# AI and agent boundary

`gwas-postgwas` is the deterministic scientific tool layer.

An external orchestrator may:

- gather explicit configuration;
- call allow-listed package commands;
- monitor execution;
- present structured outputs;
- explain limitations.

An LLM must not:

- infer or change genome builds, ancestry or reference identity;
- change p-values, clumping parameters, loci or locus labels;
- manufacture VEP annotations;
- change variant-to-gene evidence;
- modify evidence tiers or scientific tables;
- claim that a prioritised gene is causal.

No LLM or autonomous agent is implemented in v0.1.

