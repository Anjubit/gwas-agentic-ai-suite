"""Canonical summary-statistics schemas and typed validation models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class GenomeBuild(str, Enum):
    GRCH36 = "GRCh36"
    GRCH37 = "GRCh37"
    GRCH38 = "GRCh38"


_BUILD_ALIASES = {
    "grch36": GenomeBuild.GRCH36,
    "hg18": GenomeBuild.GRCH36,
    "build36": GenomeBuild.GRCH36,
    "36": GenomeBuild.GRCH36,
    "grch36/hg18": GenomeBuild.GRCH36,
    "grch37": GenomeBuild.GRCH37,
    "hg19": GenomeBuild.GRCH37,
    "build37": GenomeBuild.GRCH37,
    "37": GenomeBuild.GRCH37,
    "grch37/hg19": GenomeBuild.GRCH37,
    "grch38": GenomeBuild.GRCH38,
    "hg38": GenomeBuild.GRCH38,
    "build38": GenomeBuild.GRCH38,
    "38": GenomeBuild.GRCH38,
    "grch38/hg38": GenomeBuild.GRCH38,
}


def normalize_genome_build(value: str | GenomeBuild) -> GenomeBuild:
    """Normalize a declared build; never infer one from data or filenames."""
    if isinstance(value, GenomeBuild):
        return value
    normalized = str(value).strip().lower().replace("_", "").replace("-", "")
    try:
        return _BUILD_ALIASES[normalized]
    except KeyError as exc:
        raise ValueError(f"Unsupported or missing genome build declaration: {value!r}") from exc


@dataclass(frozen=True)
class ColumnMapping:
    chromosome: str
    position: str
    variant_id: str
    effect_allele: str
    other_allele: str
    p_value: str
    reference_allele: str | None = None
    alternate_allele: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return asdict(self)


@dataclass(frozen=True)
class CanonicalVariant:
    chromosome: str
    position: int
    variant_id: str
    effect_allele: str
    other_allele: str
    p_value: float
    genome_build: GenomeBuild
    reference_allele: str | None = None
    alternate_allele: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["genome_build"] = self.genome_build.value
        return result


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str
    row_number: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InspectionResult:
    status: str
    valid: bool
    input_path: str
    genome_build: str
    delimiter: str | None = None
    columns: list[str] = field(default_factory=list)
    column_mapping: dict[str, str | None] = field(default_factory=dict)
    rows_read: int = 0
    valid_rows: int = 0
    duplicate_variant_ids: int = 0
    issues: list[ValidationIssue] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["issues"] = [issue.to_dict() for issue in self.issues]
        return result

