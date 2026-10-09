# Reference Setup

Recommended external layout:

```text
gwas-harmonization-references/
  grch37/
    fasta/
      human_g1k_v37.fasta
      human_g1k_v37.fasta.fai
    dbsnp/
      GCF_000001405.25.gz
      GCF_000001405.25.gz.tbi
    af/
      ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz
      ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz.tbi
  chains/
    hg19ToHg38.over.chain.gz
    hg38ToHg19.over.chain.gz
```

Copy the included template:

```bash
cp reference_bundles/reference-bundle.canonical.template.yaml \
   reference_bundles/reference-bundle.local.yaml
```

Edit only the `bundle_root` and paths for your machine/HPC.

Do not commit large references or machine-specific local manifests.
