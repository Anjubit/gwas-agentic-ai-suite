# Reference data

Reference files are large and are **not** in this repository. Put them anywhere on your
machine and point the variables below at them (in `.env`, read by `setup_env.sh`).

Sources, versions and checksums below are copied from the committed registries named in
each section. Where a registry gives no download location, none is given here; ask the
data owner or the thesis author. Checksums identify file bytes only; the registries mark
these resources as `CHECKSUMMED_NOT_INDEPENDENTLY_CURATED`.

## 1. Build-resolver references — `GWAS_BUILD_REFERENCE_ROOT`

Registry: [`hub/configs/build_references.yaml`](../hub/configs/build_references.yaml)
(registry `local-1kg-dbsnp151-2026-08-28`). Used by build resolution (decision DL-001).

| File (directly under the root) | Content | Version | SHA256 | Size (bytes) |
|---|---|---|---|---|
| `grch37_1kg_dbsnp151.txt.gz` | 1000 Genomes sites with dbSNP 151 identifiers (GRCh37) | dbSNP151-1kg | `5d51c118a26adb08f255cff278329ba6ffa7d45fe6d90d6c25dc925d20d2d99c` | 1,007,653,095 |
| `grch37_1kg_dbsnp151.r2.gbaidx` | position index of the GRCh37 table | built with gwas-build-agent `81e9224` | `994028af9cc72442d99474c5a458386e1b24dfe0107e08622efb19004d8d52ed` | 1,586,531,392 |
| `grch38_1kg_dbsnp151.txt.gz` | 1000 Genomes sites with dbSNP 151 identifiers (GRCh38) | dbSNP151-1kg | `8c48997ba0074adb1a6135756d4a81c2796788f51eb00eb02eb03bc844927783` | 867,253,596 |
| `grch38_1kg_dbsnp151.r2.gbaidx` | position index of the GRCh38 table | built with gwas-build-agent `81e9224` | `d968b5ef6e8468557836ac33845aa3ea0644aa5ba3b2fa8f246c660474ecb037` | 1,288,642,560 |

Source/download location of the two tables: source not recorded; files dated 2026-08-28.
The `.gbaidx` indexes can be rebuilt from the tables with the build agent.

## 2. Harmoniser references — `GWAS_HARMONISATION_REFERENCE_ROOT`

Template: [`harmoniser/reference_bundles/reference-bundle.anju.template.yaml`](../harmoniser/reference_bundles/reference-bundle.anju.template.yaml)
(bundle `gwas-harmonization-active-shared`, version `v0.1-active-validation`).
`setup_env.sh` writes the usable bundle `reference-bundle.anju.yaml` (ignored by Git) from
this template, with your root filled in.

| Path under the root | Content | Version (from the bundle) | SHA256 (from the bundle) |
|---|---|---|---|
| `grch37/fasta/human_g1k_v37.fasta` (+ `.fai`) | GRCh37 FASTA | `MANUAL_PIN_RECOMMENDED` | `2f9cd9e853a9284c53884e6a551b1c7284795dd053f255d630aeeb114d1fa81f` (index `04aa12dc…180ab`) |
| `grch37/dbsnp/GCF_000001405.25.gz` (+ `.tbi`) | dbSNP | build 157; GRCh37.p13 | `13c9973947067c9ffbade53c0c53975614ce4f187e9dc4214ee3852b33dc4d3a` |
| `grch37/af/ALL.wgs.phase3_shapeit2_mvncall_integrated_v5c.20130502.sites.vcf.gz` (+ `.tbi`) | 1000 Genomes Phase 3 sites VCF | 20130502 | `381d2eceacd38edbd1c3d11774ec066cc3b4fcbf76a046159adef5446443b7f2` † |
| `grch38/fasta/GRCh38_full_analysis_set_plus_decoy_hla.fa` (+ `.fai`) | GRCh38 FASTA | `MANUAL_PIN_RECOMMENDED` | Not provided ‡ |
| `grch38/dbsnp/GCF_000001405.40.gz` (+ `.tbi`) | dbSNP | build 157; GRCh38.p14 | Not provided ‡ |
| `grch38/af/1kGP_high_coverage_Illumina.chr*.filtered.SNV_INDEL_SV_phased_panel.vcf.gz` | 1000 Genomes high-coverage panel | `MANUAL_PIN_RECOMMENDED` | Not provided ‡ |
| `chains/hg19ToHg38.over.chain.gz` | liftover chain GRCh37→GRCh38 | bundled with gwaslab 4.1.6 | `5c0598e500ceb5a78c73086929e8ef993aec309bcafb595139b53d440b125a1d` |
| `chains/hg38ToHg19.over.chain.gz` | liftover chain GRCh38→GRCh37 | bundled with gwaslab 4.1.6 | `14a712e8e147d9fc8e9d87d51977b46f6f8ddb93efbe5d0843d86b6205f587b1` † |

† Not in the bundle; computed on 2026-10-13 with `shasum -a 256` on the author's local
file at the path shown, relative to `GWAS_HARMONISATION_REFERENCE_ROOT`.

‡ Not provided: not used in any validated run. The local GRCh38 dbSNP download failed
(990-byte NCBI error page); re-download before GRCh38 harmonisation.

The validated Howard run used only the GRCh37 FASTA, GRCh37 dbSNP and the GRCh37→GRCh38
chain (palindrome EAF rule off, so the allele-frequency VCF was not needed).

## 3. Post-GWAS references — `GWAS_POSTGWAS_REFERENCE_ROOT`

Registry: [`hub/configs/postgwas_references.yaml`](../hub/configs/postgwas_references.yaml)
(registry `postgwas-grch37-2026-10-06`). Paths are relative to the root; there is no default.

| Path under the root | Content | Version / source | Checksums |
|---|---|---|---|
| `grch37/ld/1000G_EUR_Phase3_plink/1000G.EUR.QC.1.{bed,bim,fam}` | 1000 Genomes Phase 3 EUR PLINK panel, chromosome 1 only (489 samples, 779,354 variants) | `1000G_Phase3_plinkfiles` from Zenodo record 10515792 (https://zenodo.org/records/10515792), archive `1000G_Phase3_plinkfiles.tgz` | archive SHA256 `18383e998035521270d158b0aa4e546d269fc938f6e8490ff6916b644330f5df`; `.bed` `13daae3e…94287`, `.bim` `871f2a94…c4a0`, `.fam` `a9d7b791…1c0ce` |
| `grch37/genes/genes_grch37_ensembl87.tsv` | Ensembl GRCh37 release-87 gene intervals | built from https://ftp.ensembl.org/pub/grch37/release-87/gtf/homo_sapiens/Homo_sapiens.GRCh37.87.gtf.gz | `fb2be2a86eb3f8c44786afcadd41039f1de351cd8c8c05f5750722ef3f6ede57` |

The LD panel is EUR ancestry and chromosome 1 only, which matches the chromosome-1
validation extracts but not genome-wide or non-EUR data.

## 4. Tools

| Tool | Variable | Version used in validation | Checksum |
|---|---|---|---|
| PLINK 1.9 | `GWAS_PLINK` | v1.9.0-b.8 64-bit (22 Oct 2024) | binary SHA256 `8c0b2c211517194932614ba58fb5a9b05dd4f1d600d0a0d7d2ac38646aceea17` |
| Ollama + qwen3:4b (optional; only for `--provider ollama`) | — | Ollama 0.18.3 | model digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |

Sources: `hub/docs/REPRODUCIBILITY.md`.
