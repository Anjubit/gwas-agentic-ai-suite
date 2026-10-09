# Reproducibility audit and lock

Audit date: 2026-10-08. No scientific code or configuration changed.

Before the audit this repository contained only `pyproject.toml`; it had no `requirements*.txt`, uv/Poetry lock, Conda environment file, or `renv.lock`. Direct runtime, optional RAG, and development requirements are minimum-version ranges rather than exact `==` pins. `requirements.lock.txt` was generated with `pip freeze` from the current working `.venv` (CPython 3.13.12); its SHA256 is `f4c506e0bd50e0d221b4a02b79eb7ca1f083abc86f1d4cc962758d703a8c73ee`. The editable project line records the local checkout that was frozen; source identity for the validated run is commit `84899f04bc002b4daf45d1afc4e03d2624725128`.

The validated run manifest records Ollama server 0.18.3 and qwen3:4b digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. The server was stopped during this audit, so these are provenance values rather than a live probe. The requested fresh Howard run used the deterministic baseline provider and benchmark policy, which does not execute literature retrieval.
