# ADR-008: Benchmark separation

- Status: Accepted for Phase 1
- Decision: Scientific, agent, model, and compute suites emit independent metrics under controlled conditions.
- Rationale: Resolver accuracy, transformation correctness, model grounding, and runtime are different constructs.
- Consequence: No composite “AI accuracy” score; failures and missing measurements remain explicit records.
