# Architecture

## Overall system

```mermaid
flowchart TD
  U[Research request] --> S[Study/input selection agent]
  S --> B[GenomeBuildResolver adapter]
  B --> G{Build guardrail}
  G -->|review| H[Human review]
  G -->|proceed| Z[Deterministic harmoniser]
  Z --> V[Harmonisation validation]
  V --> P[Deterministic post-GWAS]
  P --> L[Literature evidence agent]
  L --> I[Evidence-grounded synthesis]
  I --> C[Critic / evidence validation]
  C --> R[Artifact-linked research report]
```

## AI agents versus deterministic scientific tools

```mermaid
flowchart LR
  subgraph AI[AI control plane]
    A[Select allowlisted action]
    O[Observe structured result]
    E[Synthesise evidence]
  end
  subgraph DET[Deterministic scientific plane]
    B[Build resolver]
    H[Harmoniser]
    P[PLINK / loci / VEP / mapping / ranking]
    Q[Contract + reference validation]
  end
  A --> Q
  Q --> B & H & P
  B & H & P --> O
  O --> A
```

The AI can choose and interpret; deterministic tools own builds, coordinates, alleles, statistics, thresholds, references, and scientific output artifacts.

### Phase 2A build boundary

```mermaid
flowchart LR
  I[Immutable summary + optional metadata] --> P[BuildResolverPort]
  P --> A[Read-only GenomeBuildResolverAdapter]
  A --> T[gwas-build-agent GenomeBuildAgent 1.1.0]
  T --> A
  A --> B[BuildResolutionV1]
  B --> G[Deterministic build gate]
  G -->|allowed| N[Next-stage authorization only]
  G -->|uncertain| H[HumanReviewRequestV1]
  G -->|unsupported/error| X[STOP]
```

The port is the stable dependency. Only the adapter knows implementation-specific dataclasses. The next-stage authorization does not invoke harmonisation in Phase 2A. The future Supervisor Agent may consume `BuildResolutionV1`; it cannot override the gate.

### Phase 3 bounded Supervisor

```mermaid
flowchart TD
  S[SupervisorStateV1] --> R[Deterministic router: legal actions]
  R -->|one legal action| F[Forced deterministic action]
  R -->|several| P[LLMProvider.generate_structured]
  P --> V[SupervisorProposalV1 validation + bounded retry]
  V --> M[Controller builds AgentActionV1]
  F --> M
  M --> G[Guardrails G1–G14]
  G -->|BLOCK| T
  G -->|STOP| X[Terminal state]
  G -->|HUMAN_REVIEW| HR[Persisted pause; resume via external decision]
  G -->|ALLOW| D[Fixed dispatch to typed Ports]
  D --> O[AgentObservationV1 + verified artifacts]
  O --> T[Pure transition + hash-chained decision record]
  T --> S
```

- **AI decision:** the provider proposes one workflow action from the supplied legal set.
- **Deterministic scientific authority:** the build resolver, harmoniser, H1/H2 validation, post-GWAS and evidence retrieval produce and validate every scientific result.

The provider never receives paths, file contents or scientific values. It cannot supply parameters or approvals, and it cannot override a guardrail. See `PHASE3_SUPERVISOR_REPORT.md`.

## Scientific data flow

```mermaid
flowchart LR
  I[Source artifact + hash] --> BR[BuildResolutionV1]
  BR --> HM[HarmonisationManifestV1]
  HM --> H1[Full canonical H1<br/>PASS + REVIEW + EXCLUDED]
  H1 -->|deterministic governed filter| H2[Analysis-ready canonical H2<br/>PASS only]
  H2 --> PG[PostGWASResultV1]
  PG --> EB[EvidenceBundleV2]
  EB --> RP[Report manifest]
  RM[RunManifestV1] -.links.-> I & BR & HM & H1 & H2 & PG & EB & RP
```

The harmonisation boundary owns the H1→H2 filter and records H1/H2 SHA256 lineage and policy version. The Phase 2C edge from the analysis-ready `CanonicalSumstatsV1` to `PostGWASResultV1` is implemented by `PostGWASPort`. Its deterministic adapter verifies both artifacts, exact row lineage, serialized contracts, explicit `snp_id`, LD panel/build/ancestry, and annotation references before invoking the external `gwas-postgwas` CLI. It never reconstructs H2. The adapter is an integration boundary, not an AI agent, and cannot choose references or thresholds.

## Mac / HPC boundary

```mermaid
sequenceDiagram
  participant C as Mac controller
  participant V as Deterministic validator
  participant H as PBS/Nextflow HPC
  C->>V: allowlisted action + typed request
  V->>V: references, schema, policy, hashes
  V->>H: JobSpecV1 (no shell text)
  H-->>C: JobStatusV1
  H-->>V: ResultManifestV1
  V-->>C: verified observation or blocking failure
```

## Human-review flow

```mermaid
stateDiagram-v2
  [*] --> Evaluate
  Evaluate --> Proceed: preconditions satisfied
  Evaluate --> Review: ambiguity/conflict/policy gate
  Evaluate --> Stop: invalid/reference mismatch
  Review --> Proceed: explicit bounded approval
  Review --> Stop: reject or unresolved
  Review --> Review: more evidence requested
```

## Literature evidence flow

```mermaid
flowchart LR
  P[PostGWASResultV1 + hash] --> Q[EvidenceRequestV1]
  Q --> D[EvidencePort / governed search adapter]
  D --> N[PubMed + Europe PMC native artifacts]
  N --> U[Normalize and stable-ID deduplicate]
  U --> B[EvidenceBundleV2 + hash]
  B -.optional future.-> S[Provider-independent synthesis]
  S --> X[Claim-to-evidence links]
  X --> C[Citation corpus check]
  X -.future.-> M[Semantic support evaluation]
  C & M --> F[Explicit validation levels]
```

Phase 2D implements the solid path through the checksummed evidence bundle without an LLM. The retriever is an external/network tool, not an AI agent. Retrieval identity, source availability, literal evidence-span binding, and semantic claim support are distinct states. See `EVIDENCE_ARCHITECTURE.md`.

## Benchmark harness

```mermaid
flowchart TD
  C[Fixed controls] --> H[Harness]
  D[Dataset + truth set] --> H
  H --> S[Scientific suite]
  H --> A[Agent suite]
  H --> M[Model suite]
  H --> P[Compute suite]
  S & A & M & P --> B[Independent BenchmarkResultV1 records]
  B --> T[Statistical analysis tables]
```

## Current state

Build, harmonisation, and deterministic post-GWAS boundaries are frozen through the validated Phase 2C tag. Phase 2D adds a governed structured-retrieval boundary using the existing `literature-evidence-agent-ollama` search implementation for PubMed and Europe PMC plus evidence/citation validation semantics selected from `GWASAgent`. It invokes no LLM and makes no semantic-support claim. Live retrieval remains an explicit opt-in validation gap. Phase 3 adds the bounded Supervisor control plane. It is validated with scripted, replay and deterministic-baseline providers over fixture ports (orchestration validation, not biological validation). No model provider is integrated.
