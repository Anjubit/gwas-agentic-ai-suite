# Harmonisation transformation semantics

`check_ref()` classifies reference relationship in GWASLab `STATUS`. `flip_allele_stats()` performs the supported transformation. The correction function is called exactly once after reference classification, and its result is the authoritative state copied to output.

| State | Alleles | Beta/Z | OR | EAF | Policy |
|---|---|---|---|---|---|
| No change | unchanged | unchanged | unchanged | unchanged | Include if all other QC gates pass |
| Allele swap | EA and OA exchanged | sign inverted | reciprocal | `1 - EAF` | Apply once from GWASLab status category 3 |
| Strand complement | both allele strings complemented, identity order retained | unchanged | unchanged | unchanged | Apply only when reference classification supports category 4 |
| Swap + complement | complement and exchange EA/OA | sign inverted | reciprocal | `1 - EAF` | Apply once from category 5 |
| Palindromic A/T or C/G | no silent strand inference | unchanged unless a separately validated policy resolves orientation | unchanged | unchanged | Human review; excluded from filtered artifact |
| Multiallelic style | no biallelic coercion | unchanged | unchanged | unchanged | Human review; excluded from filtered artifact |
| Reference mismatch | no guessed correction | unchanged | unchanged | unchanged | Exclude/fail closed |
| Liftover | coordinates only | unchanged | unchanged | unchanged | Derived output; requires separate allele/reference validation |
| rsID reconciliation | identifiers only | unchanged | unchanged | unchanged | Preserve original ID; record canonical rsID, source, version and backfill status |

Complement alone must not invert EAF because the effect-allele identity has not been exchanged. Swap and swap-plus-complement do invert it. The adapter never independently repeats these transformations.

## Beta and odds ratio

If source beta exists, it remains the primary signed effect. If beta is absent and a positive source OR exists, the legacy normalizer derives beta as `log(OR)` and records that OR use in run summaries. OR remains a source field and is inverted by GWASLab when effect-allele identity is exchanged. No beta is derived from OR when beta is already present, and OR is not derived from beta.

When both beta and OR are independently provided, both are preserved. A scientifically reviewed numerical consistency tolerance has not yet been approved, so Phase 2B does not silently reconcile disagreement; truth-set case 20 remains unresolved.

## REF/ALT semantics

Effect/other alleles are association semantics. Reference/alternate alleles are genomic semantics. Phase 2B does not populate REF/ALT from EA/OA order, even after `check_ref()`. Populating REF/ALT requires an explicit, validated reference-backed mapping contract in a later phase.
