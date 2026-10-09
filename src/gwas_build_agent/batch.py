from __future__ import annotations

from pathlib import Path

from gwas_build_agent.agent import GenomeBuildAgent

SUPPORTED_SUFFIXES = (
    ".tsv", ".txt", ".csv", ".sumstats", ".tsv.gz", ".txt.gz", ".csv.gz", ".sumstats.gz",
    ".tsv.bgz", ".txt.bz2", ".tsv.bz2", ".txt.xz", ".tsv.xz"
)


def iter_sumstats(root: str | Path):
    root = Path(root)
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        lower = path.name.lower()
        if "-meta.yaml" in lower or lower.endswith((".yaml", ".yml")):
            continue
        if any(lower.endswith(s) for s in SUPPORTED_SUFFIXES):
            yield path


def scan_folder(
    root: str | Path,
    *,
    infer_coordinates: bool = False,
    grch37_reference: str | Path | None = None,
    grch38_reference: str | Path | None = None,
    sample_size: int = 10000,
    min_evaluable: int = 1000,
    min_match_rate: float = 0.70,
    min_match_rate_difference: float = 0.10,
) -> list[dict]:
    agent = GenomeBuildAgent()
    rows: list[dict] = []
    for path in iter_sumstats(root):
        result = agent.detect(
            path,
            infer_coordinates=infer_coordinates,
            grch37_reference=grch37_reference,
            grch38_reference=grch38_reference,
            sample_size=sample_size,
            min_evaluable=min_evaluable,
            min_match_rate=min_match_rate,
            min_match_rate_difference=min_match_rate_difference,
        )
        rows.append({
            "file": str(path),
            "metadata": result.diagnostics.get("metadata_path"),
            **result.to_dict(),
        })
    return rows
