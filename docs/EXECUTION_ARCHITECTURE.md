# Mac / HPC Execution Architecture

## Boundary

The Mac control environment owns the supervisor, local Ollama or explicitly approved cloud adapters, literature retrieval, benchmark coordination, reporting, run registry, approvals, and orchestration state. The HPC compute environment owns deterministic large-file processing through maintained PBS and Nextflow assets: harmonisation, PLINK, VEP, and later approved deterministic workloads.

The LLM never emits or edits a command. It may propose an allowlisted workflow action. A deterministic job builder converts validated contracts into `JobSpecV1`; a backend adapter maps a known `workflow` and `workflow_version` to maintained templates.

```mermaid
flowchart LR
  subgraph Mac[Mac control environment]
    A[Supervisor] --> P[Deterministic policy]
    P --> J[Validated JobSpecV1]
    L[Literature / LLM adapters] --> A
    R[Run registry and reports] --- A
  end
  subgraph HPC[HPC compute environment]
    B[PBS adapter] --> N[Versioned Nextflow workflow]
    N --> D[Deterministic tools]
    D --> M[ResultManifestV1]
  end
  J --> B
  M --> V[Checksum + contract validation]
  V --> A
```

## Contracts

- `JobSpecV1`: job/run identity, allowlisted workflow ID/version, backend, checksummed inputs, reference identities, parameter-schema ID and values, expected outputs, resources, environment ID, creator, timestamp, and provenance. There is deliberately no command/shell/script field.
- `JobStatusV1`: validated/submitted/queued/running/succeeded/failed/cancelled/blocked lifecycle, scheduler ID and timestamps, exit code, warnings, and errors.
- `ResultManifestV1`: final status, checksummed outputs, output-contract mapping, tool versions, acceptance checks, warnings/errors, timestamp, and provenance.

Workflow-specific parameter schemas must be added with adapters in Phase 2. The generic `parameters` object is not trusted until validated against the named schema. Result collection must reject unexpected paths, missing outputs, checksum mismatches, and invalid contracts.

## Failure and review behavior

Submission is blocked if inputs, references, configuration, workflow version, environment, or expected outputs are not resolvable. Queue time is distinct from run time. Tool failure may be retried only within configured bounds; repeated failure creates a human-review request. Scheduler success alone is not scientific success.
