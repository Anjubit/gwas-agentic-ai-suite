# Evidence Adapter

## Port

`EvidencePort.retrieve(EvidenceRequestV1, output_dir=...) -> EvidenceExecutionV1` is the stable boundary. Only `AuthoritativeEvidenceAdapter` knows the external package layout or CLI. Downstream code consumes contracts and artifact references, never `litagent.models.Article`.

## Input contract

`EvidenceRequestV1` requires:

- a successful `PostGWASResultV1`;
- an exact checksummed serialized `PostGWASResultV1` artifact;
- an originating analysis ID equal to the post-GWAS analysis ID;
- one or more typed targets;
- for gene/locus/variant targets, an exact post-GWAS output artifact, source field, and identifier present in that field;
- the explicit source set PubMed plus Europe PMC;
- query policy/version, deterministic expansion mode, no unimplemented filters, and disabled cache;
- provenance.

Scientific target identity is therefore derived from a governed post-GWAS artifact, not invented by an LLM.

## External invocation

For every target the adapter executes a fixed argument vector equivalent to:

```text
python -m litagent.cli search <original-query> --out <isolated-target-dir> --max-results <N> --include-arxiv no
```

It does not invoke `ask`, accept shell text, select a model, or enable arXiv. The external source checkout and Python executable are constructor configuration; no `<HOME>` path is embedded in package code.

## External hosts and network provenance

A live run of the search command contacts three external hosts:

| Host | Called by | Data sent | Role |
|---|---|---|---|
| NCBI E-utilities (PubMed) | `litagent.sources.pubmed` | query text; optional `NCBI_EMAIL` | retrieval authority |
| Europe PMC REST | `litagent.sources.europe_pmc` | query text | retrieval authority |
| OpenAlex (`api.openalex.org`) | `litagent.access.resolve_access` | DOI of each retrieved record; optional `OPENALEX_API_KEY` | DOI/access enrichment only |

OpenAlex is an external dependency of the authoritative retriever, not a Phase 2D retrieval authority. It adds no records and does not change identifiers, titles or abstracts. It only informs `access_status` (for example `OA_LINK_AVAILABLE`) and citation counts. The query text is not sent to OpenAlex. Preprints and records without a DOI are not looked up, and a failed lookup leaves an `Access resolution error` note instead of failing the run.

Provenance implications: OpenAlex calls are not recorded as separate query records. `access_status` values can change over time as OpenAlex changes, independent of PubMed/Europe PMC. The retriever subprocess inherits the caller's environment, so optional contact or API-key variables (`NCBI_EMAIL`, `OPENALEX_API_KEY`, `CROSSREF_EMAIL`) reach those hosts when set. They are never written to Supervisor prompts or logs. A controlled live check on 2026-10-01 observed these calls; see `PHASE3_SUPERVISOR_REPORT.md` §15.

## Field mapping

| Native article field | Evidence field | Rule |
|---|---|---|
| `source` | `source`, `sources` | Strict mapping of PubMed/Europe PMC; unexpected sources fail |
| `pmid` | `pmid` | Digits only; preferred stable evidence identity |
| `pmcid` | `pmcid` | Upper-case PMC identifier |
| `doi` | `doi` | DOI URL prefix removed and case normalized |
| `source_id` | input provenance only | Never silently promoted above stable biomedical identifiers |
| `title` | `title` | Required |
| `authors` | `authors` | Preserved list; richer duplicate retained |
| `year` | `publication_year` | Integer, if present |
| `journal` | `journal` | Preserved, if present |
| `abstract` | `abstract`, `access_scope` | Non-empty abstract -> `ABSTRACT`; otherwise `TITLE_ONLY` |
| `is_preprint` | `access_scope`, `peer_review_status` | Explicit true -> `PREPRINT` |
| `access_status` | `access_status`, limitations | Link/access state preserved, never treated as retrieved full text |
| `url` | `url` | Record URL preserved |
| `retrieval_notes` | `limitations` | Preserved |

## Query provenance

The native `query.json` must retain the exact original query as both `query` and the first expanded query. `EvidenceQueryV1` records source, target, original query, actually executed query, all recorded expansions, method, retrieval limit, timestamp, result evidence IDs, cache state, filters, and per-source error. Later LLM expansion would additionally require provider and model; it is not enabled here.

## Citation and claim validation

`CITATION_RETRIEVED`/`CITATION_SOURCE_AVAILABLE` describe identity/access only. A claim must cite evidence IDs in its bundle. A cited ID outside the retrieved corpus causes contract rejection. `CLAIM_HAS_EVIDENCE_SPAN` requires literal spans present in the retrieved title, abstract, or evidence text. `CLAIM_SUPPORT_VALIDATED` additionally requires an identified evaluator. These structural checks do not themselves establish semantic entailment.

## Artifacts

Each successful run writes and reload-validates:

- `evidence_request.json`;
- native `retrieval/<target>/query.json`;
- native `retrieval/<target>/articles.json`;
- native `retrieval/<target>/manifest.json`;
- `evidence_bundle.json`;
- `evidence_integration_manifest.json`.

Every file receives an `ArtifactRefV1` with size and SHA256. `bundle_artifact_id` is the stable logical identity embedded in `EvidenceBundleV2`; the physical artifact SHA256 is carried beside it by `EvidenceExecutionV1` and the integration manifest, avoiding a circular self-hash.

## Failure behavior

- Post-GWAS contract/hash mismatch or absent target lineage -> fail before retrieval.
- Unsupported source, expansion policy, cache, or filter -> fail closed.
- Non-zero CLI exit -> execution failure.
- Missing/malformed native artifact, invisible query rewrite, unexpected sources, count mismatch, or invalid timestamp -> artifact failure.
- All governed APIs fail with no records -> execution failure.
- Partial source failure -> preserved warning and per-query error; available records remain explicit.
- Successful zero-result search -> valid empty bundle plus warning.
- Missing abstract -> `TITLE_ONLY`, not failure and not full text.
- LLM unavailable -> irrelevant to default retrieval because no LLM is invoked.
