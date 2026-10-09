# Literature and Evidence Architecture

## Authority decision

Phase 2D consolidates existing implementations; it does not create another retrieval engine.

| Component | Accepted authority/reuse | Decision |
|---|---|---|
| Structured PubMed and Europe PMC retrieval | `literature-evidence-agent-ollama` 0.2.0, commit `84899f04bc002b4daf45d1afc4e03d2624725128` | Invoked through the governed `search` CLI only |
| Claim/citation provenance semantics | `GWASAgent/src/gwas_agent/tools/provenance.py`, commit `df3140c396e8dfcd620ec8e25ff355d5417bbd30` | Concepts incorporated into typed validation: retrieval identity is distinct from semantic support |
| Semantic support evaluation | `GWASAgent/src/gwas_agent/tools/semantic_support.py` | Deferred; it is Ollama-coupled and model evaluation belongs after the provider boundary is reviewed |
| Vector retrieval/chunking | `GWASAgent` scripts are the strongest reusable implementation | Not required for structured Phase 2D retrieval; retained as a future optional mechanism |
| Integrated co-scientist evidence objects | `GWASAgent/gwas-coscientist-integrated` | Reference only; schema and lexical validation are less complete than the selected combination |
| Project 2 PubMed RAG | `project-2-pubmed-rag-biomedical-assistant` | Prototype/reference only: fixed query/model/collection, dirty worktree, and no test suite |

The external retriever remains the retrieval authority. `gwas-agentic-ai` owns the typed request, target-lineage gate, artifact verification, normalized evidence bundle, and citation-corpus constraints.

## Governed flow

```mermaid
flowchart LR
  P[PostGWASResultV1 + artifact hash] --> R[EvidenceRequestV1]
  R --> G{Lineage + source + policy gate}
  G -->|valid| E[EvidencePort]
  E --> A[AuthoritativeEvidenceAdapter]
  A --> T[litagent search CLI]
  T --> U[PubMed]
  T --> M[Europe PMC]
  T --> N[Native query/articles/manifest artifacts]
  N --> D[Stable-ID normalization and deterministic deduplication]
  D --> B[EvidenceBundleV2]
  B --> V[Citation-corpus and literal-span validation]
  V --> H[Checksummed bundle + integration manifest]
  G -->|invalid| X[Fail closed]
```

No LLM is invoked in this Phase 2D path. The command is fixed to `litagent.cli search`; `ask`, provider selection, synthesis, semantic entailment, and the Supervisor are outside this boundary.

PubMed and Europe PMC are external network services, so the configured literature query is transmitted to those services during a live retrieval. This is distinct from LLM processing and must still be considered when a phenotype or analysis context is sensitive. The deterministic fixture suite makes no network request.

## Retrieval versus reasoning

The retrieval layer owns source requests, result identifiers, metadata, timestamps, deterministic query expansion records, deduplication, native artifacts, and hashes. It cannot generate a scientific claim.

An optional later reasoning layer may expand queries, synthesize claims, or evaluate support through a model-independent provider. It must retain provider/model/parameters, original and expanded queries, local/cloud location, exact evidence IDs and spans, and an honest validation level. A retrieved PMID proves corpus membership only. It does not prove relevance, semantic entailment, biological causality, or correctness.

## Direct structured retrieval and vector retrieval

Direct structured retrieval is sufficient for this phase. ChromaDB, embeddings, and chunk retrieval are therefore not mandatory dependencies. If vector retrieval is later enabled, its embedding model and revision, source hashes, chunking policy, collection identity, top-k, similarity metric, persistence, and non-determinism must be versioned. Vector similarity is a retrieval mechanism, not evidence validation.

## Content semantics

- `TITLE_ONLY`: only bibliographic title/metadata was retrieved.
- `ABSTRACT`: abstract text was retrieved.
- `FULL_TEXT`: actual full-text content or an immutable content artifact was retrieved. An OA link alone is insufficient.
- `PREPRINT`: record is explicitly a preprint and is not relabelled peer reviewed.
- `METADATA`: reserved for governed metadata-only sources.

The selected retriever resolves access links but its `execute_search()` path does not download full text. Phase 2D therefore maps its biomedical publications only to `TITLE_ONLY` or `ABSTRACT`, with a limitation when an OA link exists.

## Deduplication

The authority deduplicates in this order: normalized DOI, PMID, PMCID, arXiv ID, then high-similarity normalized title. The integration boundary assigns stable evidence identity in the more conservative order PMID, PMCID, normalized DOI, arXiv ID, exact normalized-title SHA256. It merges repeated stable identities across targets and preserves all query IDs and sources. It does not make an approximate-title merge itself.

## Current limitations

- The retriever records up to three deterministic expansions but executes only `expanded_queries[0]`, the unchanged original query.
- The selected CLI always searches PubMed and Europe PMC together. The adapter rejects a different source set rather than silently running extra sources.
- The retriever has no validated response cache. Cache-enabled requests are rejected.
- Filtered searches are not exposed by the selected CLI and are rejected at the boundary.
- Peer-review status is not inferred for ordinary PubMed/Europe PMC records.
- No live network retrieval was required for deterministic validation; live tests are explicit opt-in tests and are not biological validation.
- No semantic claim-support model is integrated in Phase 2D.
