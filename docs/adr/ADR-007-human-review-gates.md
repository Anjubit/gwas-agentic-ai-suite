# ADR-007: Human-review gates

- Status: Accepted for Phase 1
- Decision: Build ambiguity/conflict, reference mismatch, missing required panels/ancestry, invalid schema, repeated failure, and unsupported claims trigger typed review or STOP.
- Rationale: These conditions cannot be safely resolved by model preference.
- Consequence: Reviews are blocking, bounded, identity/timestamp/rationale recorded, and cannot mutate prior artifacts.
