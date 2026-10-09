# Reference Sharing

Large reference assets are intentionally not version-controlled. Share them through Google Drive, institutional shared storage, object storage, or the HPC filesystem.

## Recommended Layout

```text
gwas-harmonization-references/
  grch37/
    fasta/
    dbsnp/
    af/
  grch38/
    fasta/
    dbsnp/
    af/
  chains/
  manifests/
```

## Current Local Bundle

The current local validation bundle is represented by:

```text
reference_bundles/reference-bundle.local.yaml
```

That file contains absolute paths from Santiago's machine. For a collaborator, copy it to a local file and update paths to their machine or to the shared/HPC reference location.

## Practical Sharing Recommendation

For immediate collaboration, share the active validation references first:

- GRCh37 FASTA and `.fai`
- GRCh37 dbSNP VCF/GZ and index
- GRCh37 AF VCF/GZ and index
- GWASLab bundled GRCh37-to-GRCh38 and GRCh38-to-GRCh37 chain files

The complete design bundle also names GRCh38 FASTA, GRCh38 dbSNP, and chromosome-split GRCh38 AF references. Those are useful to preserve, but the currently validated local run path derives GRCh38 by liftover from canonical GRCh37.

## Checksums

Generate checksums before sharing:

```bash
shasum -a 256 /path/to/reference/files/* > manifests/reference-sha256.txt
```

The collaborator should verify after download:

```bash
shasum -a 256 -c manifests/reference-sha256.txt
```

## Git Policy

Store manifests and bundle YAML files in git. Store reference binaries outside git.
