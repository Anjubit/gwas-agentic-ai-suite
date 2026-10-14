# Manual-effort log: MungeSumstats baseline correction (2026-10-13)

This is a separate log; the original `results/baselines/MANUAL_EFFORT_LOG.md` was not edited.
Timestamps are Australia/Brisbane local time (UTC+10). The work was done by the assistant (Claude
Code) under the researcher's approval, in the same way as the original baseline log.

| Timestamp | Kind | Command or decision | Outcome |
|---|---|---|---|
| 2026-10-13 14:40:36 | Command | `date`; `git status`; read the original runner and the comparison script's options | Start of the correction. The comparison script accepts `--baseline-dir`, so it can run unmodified. |
| 2026-10-13 14:40 | Decision | Fix method | Two-step renaming in the mapping table cannot work: the standardiser reads column names once, before its rename loop. Use a header-only renamed copy of the input (`EFFECT_ALLELE`, `OTHER_ALLELE`) with the default mapping instead. |
| 2026-10-13 14:40 | Command | Write `howard_input_header_renamed.tab`; `cmp` the data rows against the original; print the default mapping entries | Data rows are byte-identical. The default mapping sends `EFFECT_ALLELE→A2` and `OTHER_ALLELE→A1`. |
| 2026-10-13 14:41 | Command | Generate `run_mungesumstats_howard_fixed.R` from the original runner; `diff` the two | Only the input path, output folder, mapping block and run names differ. 56 explicit parameters are kept. |
| 2026-10-13 14:41:08–14:43:57 | Command | Run c-fixed (`strand_ambig_filter = FALSE`) and d-fixed (`TRUE`) | Both completed: 107.363 s and 61.682 s. |
| 2026-10-13 14:44 | Command | Read both message logs | Both runs flipped 4,672 rows, against 5,282 in the original runs. Row counts are 5,426 and 4,737. |
| 2026-10-13 14:44 | Decision | Comparison file names | Symlink the fixed outputs to the names the comparison script expects, rather than editing the script. |
| 2026-10-13 14:44 | Command | Run the comparison script with `--baseline-dir corrected_2026-10-13`; summarise | Beta sign and FRQ agree for 4,695/4,695 shared variants in both runs; 0 disagreement rows. |
| 2026-10-13 14:44:23 | Command | Check the timestamps and SHA256 of the original outputs | The original runs and comparison files are unchanged. |
| 2026-10-13 14:45 | Command | Write `MSS_CORRECTION_2026-10-13.md` | Done. |
| 2026-10-13 14:46:00 | — | End of the timed correction | — |

Total recorded correction effort: 5 min 24 s (14:40:36–14:46:00), including 2 min 49 s of automated MungeSumstats runtime; 8 command batches and 2 decisions.

Not included: diagnosing the error earlier on 2026-10-13. That covered tracing the allele relations,
reading the MungeSumstats source and counting reference matches. It was not timed.
