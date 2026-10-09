# Reproducibility audit and lock

Audit date: 2026-10-08. No scientific code or configuration changed.

This repository already contained `pyproject.toml`, `requirements-harmonizer-ready.txt`, and `uv.lock`; it had no `requirements.lock.txt`, Poetry lock, Conda environment file, or `renv.lock`. Runtime project dependencies in `pyproject.toml` use exact `==` pins. Build requirements and pytest use ranges. The authoritative exact transitive lock is `uv.lock`, SHA256 `6b49b10fe136a91498245616bfbb240e7bb41618cf435de08201b63db57f1281`; `uv lock --check` passed.

The validated environment used CPython 3.11.15 at source commit `a5a6071fc843326473cc1ceecb665cc556e6a409`. A new CPython 3.11.15 environment was installed with `uv sync --frozen --active --all-groups` and used as `GWAS_HARMONISER_PYTHON` in the hub's deterministic-baseline Howard benchmark-policy run. The workflow completed, and the new H2 SHA256 was `423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d`, matching the validated H2 exactly. Result: **PASS**.

PLINK was not used by this benchmark-scoped rerun. The broader validated workflow identifies PLINK v1.9.0-b.8 with binary SHA256 `8c0b2c211517194932614ba58fb5a9b05dd4f1d600d0a0d7d2ac38646aceea17`; Ollama 0.18.3 and qwen3:4b digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` are recorded from its run manifest.
