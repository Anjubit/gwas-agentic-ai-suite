# Reproducibility audit and lock

Audit date: 2026-10-08. No scientific code or configuration changed.

This repository already contained `pyproject.toml` and `uv.lock`; it had no `requirements*.txt`, Poetry lock, Conda environment file, or `renv.lock`. Direct runtime and development requirements are lower-bound ranges rather than exact `==` pins. The authoritative exact transitive lock is `uv.lock`, SHA256 `01be4176da88bc884f40ffa4fd8215ff5887a7827ab77ac5b690ed461f4f6306`; `uv lock --check` passed.

The validated environment used CPython 3.11.15 at source commit `ba98efcb476672ea6d160a877ffb3bd77e418a57`. The fresh Howard audit used the benchmark policy, which ends after harmonisation validation and therefore did not execute post-GWAS. PLINK provenance from the validated full workflow is v1.9.0-b.8 64-bit (22 Oct 2024), binary SHA256 `8c0b2c211517194932614ba58fb5a9b05dd4f1d600d0a0d7d2ac38646aceea17`.
