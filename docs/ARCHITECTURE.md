# Architecture

```text
User / GWAS pipeline
        |
        v
Query Planner
        |
        v
Source Router
  |---------|-----------|---------|
  v         v           v         v
PubMed   Europe PMC   arXiv    Crossref/OpenAlex
  |         |           |         |
  +---------+-----------+---------+
                    |
                    v
               Deduplicator
                    |
                    v
             Access Resolver
          OA / abstract / paywall
                    |
                    v
           Evidence Normalizer
                    |
                    v
          Evidence Quality Layer
                    |
                    v
          Citation / Provenance
                    |
                    v
             HTML Report
```

## Why arXiv is conditional

arXiv is particularly valuable for fast-moving AI/ML/LLM/agent research, where important work may appear before journal publication. It should therefore be **enabled automatically for AI-related queries** and clearly labelled `PREPRINT`.

For biomedical or clinical questions, arXiv can still be searched if explicitly requested, but preprints must remain separated from peer-reviewed evidence.

## Access-state model

- `FULL_TEXT_OA` — legal open-access full text retrieved
- `OA_LINK_AVAILABLE` — legal OA location found, but file not downloaded
- `ABSTRACT_ONLY` — abstract available, no legal full text retrieved
- `PAYWALLED_OR_RESTRICTED` — metadata exists but no OA copy found
- `PREPRINT_AVAILABLE` — preprint source identified
- `UNKNOWN_ACCESS` — unresolved

## Agent / skill boundary

The package intentionally keeps network retrieval deterministic. An LLM may plan a search or summarize evidence, but it should not fabricate identifiers or silently alter provenance.

A future LangGraph/CrewAI layer can call these modules as tools while preserving the same evidence objects and run manifest.
