# Reproducibility audit and lock

Audit date: 2026-10-08. No scientific code or configuration changed.

Before the audit this repository contained `pyproject.toml` and `environment.yml`; it had no `requirements*.txt`, uv/Poetry lock, or `renv.lock`. Both declarations use minimum-version ranges, and `environment.yml` pins Python only to `3.11`, not a patch version. `requirements.lock.txt` was generated with `pip freeze` from the current standalone `.venv` (CPython 3.10.20); its SHA256 is `b1ec6fbc6be22d511cbf76b3d4ff5e39b787942694df5ebe3fb7c2f59ab131d0`. The editable project entry is fixed to source commit `81e92248b639cdcc831ea0a2236f185deb1e6635`.

In the validated integrated Howard workflow, build resolution executes inside the hub's uv-managed CPython 3.11.15 environment rather than this standalone development `.venv`. The hub `uv.lock` pins the build-agent package and dependencies, and the fresh hub environment was installed with `--all-extras --all-groups`. The deterministic-baseline benchmark-policy rerun completed and produced the expected H2 SHA256 `423eb9656ecae40c7c6b383530fd58a8e7c2360bdb7065ef770818a92362fd1d`. Result: **PASS**.

No named Conda environment corresponding to `gwas-build-agent` existed or produced the validated run, so no unrelated Conda export was substituted for the working environment lock.
