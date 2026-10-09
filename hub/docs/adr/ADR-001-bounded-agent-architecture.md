# ADR-001: Bounded agent architecture

- Status: Accepted for Phase 1
- Decision: Agents select only from a versioned finite action registry, consume structured observations, use finite steps/retries, and escalate defined conditions.
- Rationale: This demonstrates tool-use agency while keeping authority and failure modes auditable.
- Consequence: Free-form code or shell execution is out of scope; new actions require contract, policy, test, and review changes.
