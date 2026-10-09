# ADR-009: Provenance requirements

- Status: Accepted for Phase 1
- Decision: Every run records Git/dirty state, input/config/reference hashes, environment, tools/models/prompts, actions, artifacts, warnings/errors, and human interventions.
- Rationale: Current projects cannot be reconstructed reliably from Git alone.
- Consequence: Reports link stage-native immutable artifacts; hashes prove identity, not scientific validity.
