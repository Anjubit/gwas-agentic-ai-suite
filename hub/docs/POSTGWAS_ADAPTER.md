# Post-GWAS Adapter

## Boundary

`PostGWASPort.run(PostGWASRequestV1) -> PostGWASExecutionV1` is the stable integration interface. `AuthoritativePostGWASAdapter` is the only integration module that knows the external CLI. It invokes a fixed argument vector through a configured Python interpreter and package root; it does not accept a shell command.

`PostGWASExecutionV1` contains `PostGWASResultV1`, `ResultManifestV1`, and the written integration-manifest path.

## Preconditions and failure closure

Before scientific execution, the adapter verifies:

- `BuildResolutionV1` is `RESOLVED` and `PROCEED`, and is not GRCh36;
- the build contract equals the one embedded in `HarmonisationManifestV1`;
- harmonisation succeeded and produced both a full H1 artifact and an analysis-ready H2 artifact;
- H1 may account for PASS, REVIEW, and EXCLUDED rows; H2 must contain only PASS rows;
- H2 names H1 by exact artifact identity/SHA256 and declares the supported filtering policy/version;
- H1/H2 counts reconcile, H2 is the exact ordered PASS subset, `source_row_id` lineage is intact, and deterministic H2 regeneration yields the declared SHA256;
- build values agree across build resolution, harmonisation, canonical data, configuration, LD panel, annotation, and gene reference;
- serialized build and harmonisation artifacts match their declared SHA256 values and supplied typed contracts;
- the original build-resolved source file still matches its upstream hash;
- both canonical artifact URIs, sizes, SHA256 values and row counts match their contracts; H2 required columns, row IDs, identifiers, and QC state are valid;
- canonical `snp_id` values are non-empty and unique;
- every LD BED/BIM/FAM and annotation/gene resource exists in the checksummed reference registry;
- LD ancestry exactly matches registered metadata;
- local VEP has registered REF/ALT, FASTA, cache directory/version, and build.

Unexpected states raise typed adapter errors. The adapter does not repair identifiers, infer ancestry/build, choose thresholds, derive REF/ALT, or retry with another reference.

Post-GWAS never creates or reconstructs H2. Deterministic filtering and H2 serialization are owned by the harmonisation boundary. The adapter rejects a missing/wrong parent, unsupported policy, count mismatch, lineage failure, review/excluded leak, or checksum mismatch.

## Identifier policy

PLINK receives the exact canonical `snp_id`. Existing rsIDs, dbSNP-backfilled rsIDs, and explicitly supported unique non-rs identifiers use the same field. Missing or duplicate values stop execution. `original_identifier`, `canonical_rsid`, `identifier_source`, and `rsid_backfilled` remain in the immutable canonical artifact and are not silently substituted.

## Allele policy

EA/OA describe association orientation; REF/ALT describe a genomic reference representation. The boundary never equates them. Local VEP is blocked if explicit valid REF/ALT is missing. Approved build-matched precomputed VEP JSON can support mapping without rerunning VEP, but is clearly recorded as precomputed evidence.

## Written artifacts

The authoritative package writes its PLINK input/output, loci, annotation/mapping outputs, ranking, report, native manifests, and result. The adapter checks native manifest hashes, inventories and hashes every written scientific file, writes `adapter_config.yaml` and `integration_manifest.json`, then returns versioned result contracts. The integration manifest records both H1 and H2 hashes plus the parent and filtering-policy identity. A successful synthetic integration test reloads loci and ranking TSVs and checks their exact values and hashes.

## Validation status

- Synthetic/contract integration: executed with the real authoritative Python workflow and a fake PLINK executable plus precomputed VEP fixture.
- Real PLINK component: PLINK `v1.9.0-b.8` reran the preserved historical GRCh36/HapMap case and reproduced the 15 clumps plus byte-identical `.clumped` and clump-input artifacts. This is historical component evidence only.
- Real canonical GRCh37 PLINK: not run because no reviewed ancestry-matched GRCh37 panel is registered locally.
- Real local VEP: not run because no local VEP executable/cache was found.

Neither synthetic fixtures nor historical GRCh36 evidence establish biological validity of the GRCh37/GRCh38 integration.
