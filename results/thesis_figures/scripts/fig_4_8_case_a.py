"""Figure 4.8 is not produced: no memory/swap time series exists for the genome-wide case A run."""
from common import FIGURES

(FIGURES / "fig_4_8_SKIPPED.txt").write_text(
    "Figure 4.8 (genome-wide case A memory/swap over time) was not produced.\n"
    "Source: OPERATOR_STOP.md for run postfreeze-gcst90016564-2026-10-09 records only point readings "
    "(harmoniser RSS 4.15-5.48 GiB; swap 6.97 of 8 GB during attempt 2) and states that the sampler wrote to a "
    "session scratchpad that became unavailable.\n")
