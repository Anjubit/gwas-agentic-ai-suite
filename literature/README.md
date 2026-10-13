Part of gwas-agentic-ai-suite; see root README.

# Literature Evidence Agent v0.2 — Ollama-first

This version adds local Ollama synthesis and optional cloud-provider benchmarking to the provenance-aware v0.1 retrieval package.

**Flow:** PubMed / Europe PMC / arXiv → deterministic evidence records → Ollama (default) or optional cloud model → citation-identifier validation → professional HTML report.

## Ollama quick start
```bash
ollama pull llama3.2:3b
ollama pull qwen3:4b
ollama pull gemma3:4b
ollama serve
pip install -e .
litagent ask "What evidence supports SNCA in Parkinson disease?" --provider ollama --model qwen3:4b
```

## Benchmark
```bash
litagent benchmark benchmarks/example_gwas.jsonl --provider ollama --models llama3.2:3b,qwen3:4b,gemma3:4b
```

Optional providers implemented: `gemini`, `groq`, `openrouter`, `mistral`. Cloud keys are optional and never required for local mode.

See `docs/MODEL_STRATEGY.md` and `docs/BENCHMARKING.md`.

---

# Literature Evidence Agent

A thesis-oriented, provenance-aware literature agent for biomedical and GWAS interpretation.

## What this package does

The agent separates **literature discovery**, **legal access resolution**, **evidence extraction**, and **scientific synthesis**.

It can search:

- PubMed via NCBI E-utilities
- Europe PMC (biomedical literature, abstracts, metadata, open-access full text where available)
- arXiv (automatically useful for AI / LLM / agent questions)
- Crossref (DOI metadata)
- OpenAlex (open-access locations and scholarly metadata)

The design deliberately **does not bypass paywalls**. A paper can be discovered even when its full text cannot legally be retrieved. The report records the access state explicitly.

## Scientific design principles

1. **No citation without a real source record.**
2. **Preprints are labelled separately from peer-reviewed articles.**
3. **Abstract-only evidence is never presented as full-text evidence.**
4. **Retrieval is deterministic; synthesis can be agentic.**
5. **Every run writes a manifest for reproducibility.**
6. **arXiv is included for AI/LLM questions but is not treated as equivalent to peer-reviewed biomedical evidence.**
7. **Open-access discovery uses legal repositories and OA metadata only.**

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -e .

litagent search "SNCA Parkinson disease" --max-results 10
litagent search "LLM agents for biomedical research" --include-arxiv auto --max-results 15
litagent report outputs/latest
```

The generated report is:

```text
outputs/latest/index.html
```

Open that file in a browser.

## Recommended environment variables

```bash
export NCBI_EMAIL="you@example.org"
export CROSSREF_EMAIL="you@example.org"
export OPENALEX_API_KEY=""        # optional
export LITAGENT_USER_AGENT="LiteratureEvidenceAgent/0.1 your@email.org"
```

## Typical output structure

```text
outputs/<run-id>/
├── index.html
├── articles.json
├── evidence.json
├── query.json
├── manifest.json
└── fulltext/
    └── PMCxxxx.xml
```

## Thesis-ready evaluation ideas

Compare:

1. PubMed abstract-only baseline
2. Multi-source retrieval
3. Multi-source + full-text evidence
4. Optional external agent/skill integrations

Measure:

- Precision@K
- Recall@K
- DOI/PMID/PMCID resolution rate
- open/full-text coverage
- citation validity
- claim-support accuracy
- hallucinated citation rate
- runtime
- memory/compute use

## Important limitation

This is a research package, not a clinical decision-support system. Evidence ranking is heuristic unless you replace it with a formally validated appraisal framework.
