"""Bounded subprocess limits for every external tool invocation (cross-cutting infrastructure).

Each adapter accepts a constructor override; these named defaults are operational limits, not
scientific thresholds, and a timeout never changes a scientific result: it raises the adapter's typed
execution error (or, for provenance-only git calls, records the value as unknown).
"""

GIT_TIMEOUT_SECONDS = 30.0
HARMONISER_TIMEOUT_SECONDS = 4 * 3600.0
POSTGWAS_TIMEOUT_SECONDS = 2 * 3600.0
EVIDENCE_TIMEOUT_SECONDS = 15 * 60.0
