# Reproducibility audit and lock

Audit date: 2026-10-08. No scientific code, MungeSumstats parameter, or baseline output changed.

This worktree contains the hub's `pyproject.toml` and `uv.lock`; direct Python requirements use bounded ranges, while `uv.lock` resolves exact versions. It had no Poetry lock, Conda environment file, or `renv.lock`. The exact R environment used for runs (a), (b), and diagnostic (c) is recorded in `docs/validation/mungesumstats-r-packages.lock.tsv`, SHA256 `29dc4c56179d012135072fb9f2a967c4ec355e97e9b5225bb157bee8a4e746b0`.

The baseline ran with R 4.3.2 and Bioconductor 3.18 in the isolated worktree-local library. Key packages are MungeSumstats 1.10.1, BSgenome.Hsapiens.1000genomes.hs37d5 0.99.1, and SNPlocs.Hsapiens.dbSNP155.GRCh37 0.99.24. The version table includes all isolated packages plus the R system/recommended packages visible to that execution; its `library` column distinguishes them. A version table was chosen instead of retrofitting `renv` after validation.

For shared pipeline provenance: CPython was 3.11.15; PLINK was v1.9.0-b.8 with binary SHA256 `8c0b2c211517194932614ba58fb5a9b05dd4f1d600d0a0d7d2ac38646aceea17`; the validated run recorded Ollama 0.18.3 and qwen3:4b digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.

The fresh uv environments for the hub and harmoniser passed the Howard deterministic-baseline benchmark-policy rerun. The resulting H2 SHA256 was `423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d`, identical to the H2 used by the baseline comparison.

## Thesis freeze

The validated scientific runs used the pre-lock commits below. Each `v1.0-thesis` lock commit has identical scientific code to its validated commit: `git diff <validated>..<lock>` contains only `docs/REPRODUCIBILITY.md` and, for the build and literature repositories, `requirements.lock.txt`.

| Tool | Validated scientific commit | `v1.0-thesis` lock commit | Lock-only additions |
|---|---|---|---|
| Build agent | `81e92248b639cdcc831ea0a2236f185deb1e6635` | `53e08ac80bb5719e570727916e87ffa358c70a49` | documentation, pip lock |
| Harmoniser | `a5a6071fc843326473cc1ceecb665cc556e6a409` | `b6c84756aaae6d37afadaa6819a14b081881eb1a` | documentation |
| Post-GWAS | `ba98efcb476672ea6d160a877ffb3bd77e418a57` | `5db7bb34e8118f9db7601ec8d4e131e0294ffa0c` | documentation |
| Literature agent | `84899f04bc002b4daf45d1afc4e03d2624725128` | `68f0cc2856e08075306238d07b2dc0f1bc6b7731` | documentation, pip lock |

The tool repositories' main branches contain the validated branches. Their annotated `v1.0-thesis` tags point directly to the lock commits listed above. Hub `configs/tool_pins.yaml` resolves those tags and exact commits.

The hub main branch merges `phase3c/final-report` and `baseline/mungesumstats`. Both merges completed without conflicts.

Release verification passed:

- full hub suite: 619 passed, 36 explicitly skipped, 0 failed in 160.09 seconds;
- run ID: `thesis-freeze-qwen3-4b-20261008`;
- provider/model: local Ollama 0.18.3, `qwen3:4b`, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`;
- policy: production `phase3-bounded-supervisor@1.0.0`;
- post-GWAS: explicit `configs/postgwas/positional_only_grch37.yaml`;
- terminal status: `COMPLETED` / `WORKFLOW_COMPLETE`, with no run-manifest errors or warnings;
- H2 SHA256: `423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d`, exactly matching the validated Howard output.
