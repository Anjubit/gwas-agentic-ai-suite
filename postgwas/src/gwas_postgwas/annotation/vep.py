"""Build-checked local Ensembl VEP execution and response parsing."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from gwas_postgwas.exceptions import AnnotationError, ExternalToolError
from gwas_postgwas.io.schemas import CanonicalVariant, normalize_genome_build
from gwas_postgwas.loci.clumping import require_matching_builds


DEFAULT_PROTEIN_ALTERING_CONSEQUENCES = frozenset(
    {
        "transcript_ablation",
        "splice_acceptor_variant",
        "splice_donor_variant",
        "stop_gained",
        "frameshift_variant",
        "stop_lost",
        "start_lost",
        "inframe_insertion",
        "inframe_deletion",
        "missense_variant",
        "protein_altering_variant",
    }
)


@dataclass(frozen=True)
class VEPGeneConsequence:
    gene_id: str
    gene_symbol: str
    consequences: tuple[str, ...]
    impact: str | None
    canonical: bool
    protein_altering: bool
    overlaps_gene: bool
    distance: int | None

    def to_dict(self) -> dict:
        result = asdict(self)
        result["consequences"] = list(self.consequences)
        return result


@dataclass(frozen=True)
class VEPAnnotation:
    variant_id: str
    chromosome: str
    position: int
    end: int
    allele_string: str | None
    genome_build: str
    most_severe_consequence: str | None
    gene_consequences: tuple[VEPGeneConsequence, ...]

    def to_dict(self) -> dict:
        result = asdict(self)
        result["gene_consequences"] = [item.to_dict() for item in self.gene_consequences]
        return result


@dataclass(frozen=True)
class VEPConfig:
    genome_build: str
    executable: str = "vep"
    cache_dir: str | None = None
    cache_version: str | None = None
    fasta: str | None = None

    def __post_init__(self) -> None:
        normalize_genome_build(self.genome_build)


@dataclass(frozen=True)
class VEPExecution:
    backend: str
    vep_version: str
    genome_build: str
    cache_version: str | None
    fasta: str | None
    command: tuple[str, ...]
    run_at: str
    output_path: str
    stdout: str
    stderr: str

    def to_dict(self) -> dict:
        result = asdict(self)
        result["command"] = list(self.command)
        return result


def parse_vep_json(path: str | Path) -> list[VEPAnnotation]:
    """Parse a VEP JSON array or VEP JSON-lines output."""
    input_path = Path(path)
    if not input_path.is_file():
        raise AnnotationError(f"VEP JSON not found: {input_path}")
    text = input_path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        payload = json.loads(text)
        raw_records = payload if isinstance(payload, list) else [payload]
    except json.JSONDecodeError:
        raw_records = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                raw_records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise AnnotationError(f"Malformed VEP JSON line {line_number}") from exc

    annotations: list[VEPAnnotation] = []
    for index, record in enumerate(raw_records, start=1):
        try:
            variant_id = str(record.get("id") or record.get("input")).strip()
            build = normalize_genome_build(record["assembly_name"]).value
            chromosome = str(record["seq_region_name"]).removeprefix("chr")
            position = int(record["start"])
            end = int(record.get("end", position))
        except (KeyError, TypeError, ValueError) as exc:
            raise AnnotationError(f"VEP record {index} lacks identity/build/coordinate fields") from exc
        if not variant_id:
            raise AnnotationError(f"VEP record {index} has no variant identifier")

        consequences: list[VEPGeneConsequence] = []
        seen: set[tuple] = set()
        for item in record.get("transcript_consequences", []) or []:
            gene_id = str(item.get("gene_id") or "").strip()
            gene_symbol = str(item.get("gene_symbol") or gene_id).strip()
            if not gene_id and not gene_symbol:
                continue
            terms = tuple(sorted(set(item.get("consequence_terms", []) or [])))
            key = (gene_id, gene_symbol, terms, item.get("impact"))
            if key in seen:
                continue
            seen.add(key)
            non_overlap_terms = {"upstream_gene_variant", "downstream_gene_variant", "intergenic_variant"}
            raw_distance = item.get("distance")
            try:
                distance = int(raw_distance) if raw_distance is not None else None
            except (TypeError, ValueError):
                distance = None
            consequences.append(
                VEPGeneConsequence(
                    gene_id=gene_id or gene_symbol,
                    gene_symbol=gene_symbol or gene_id,
                    consequences=terms,
                    impact=item.get("impact"),
                    canonical=str(item.get("canonical", "")).lower() in {"1", "true", "yes"},
                    protein_altering=bool(DEFAULT_PROTEIN_ALTERING_CONSEQUENCES.intersection(terms)),
                    overlaps_gene=bool(terms) and not set(terms).issubset(non_overlap_terms),
                    distance=distance,
                )
            )
        annotations.append(
            VEPAnnotation(
                variant_id=variant_id,
                chromosome=chromosome,
                position=position,
                end=end,
                allele_string=record.get("allele_string"),
                genome_build=build,
                most_severe_consequence=record.get("most_severe_consequence"),
                gene_consequences=tuple(consequences),
            )
        )
    return annotations


def write_vep_vcf(variants: Iterable[CanonicalVariant], path: str | Path) -> Path:
    """Write VCF only when explicit REF/ALT alleles are available."""
    output = Path(path)
    rows = list(variants)
    if not rows:
        raise AnnotationError("No variants were supplied for VEP")
    builds = {variant.genome_build.value for variant in rows}
    if len(builds) != 1:
        raise AnnotationError("VEP input contains multiple genome builds")
    for variant in rows:
        if not variant.reference_allele or not variant.alternate_allele:
            raise AnnotationError(
                "Local VEP requires explicit reference_allele and alternate_allele; "
                "effect/other alleles are not assumed to be REF/ALT"
            )
        if variant.reference_allele == variant.alternate_allele:
            raise AnnotationError(f"REF and ALT are identical for {variant.variant_id}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as handle:
        handle.write("##fileformat=VCFv4.2\n")
        handle.write(f"##reference={next(iter(builds))}\n")
        handle.write("#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n")
        for variant in rows:
            handle.write(
                f"{variant.chromosome}\t{variant.position}\t{variant.variant_id}\t"
                f"{variant.reference_allele}\t{variant.alternate_allele}\t.\t.\t.\n"
            )
    return output


class LocalVEPBackend:
    name = "local_vep"

    def __init__(self, config: VEPConfig) -> None:
        self.config = config

    def resolve_executable(self) -> str:
        executable = shutil.which(self.config.executable)
        if not executable:
            raise ExternalToolError(f"VEP executable not found: {self.config.executable}")
        return executable

    def version(self, executable: str | None = None) -> str:
        binary = executable or self.resolve_executable()
        completed = subprocess.run([binary, "--help"], text=True, capture_output=True, check=False)
        text = completed.stdout or completed.stderr
        for line in text.splitlines():
            if "version" in line.lower() and "vep" in line.lower():
                return line.strip()
        return "version_not_reported"

    def build_command(self, input_vcf: str | Path, output_json: str | Path) -> list[str]:
        command = [
            self.config.executable,
            "--input_file", str(input_vcf),
            "--output_file", str(output_json),
            "--format", "vcf",
            "--json",
            "--offline",
            "--cache",
            "--assembly", normalize_genome_build(self.config.genome_build).value,
            "--force_overwrite",
            "--symbol",
            "--canonical",
        ]
        if self.config.cache_dir:
            command.extend(["--dir_cache", self.config.cache_dir])
        if self.config.cache_version:
            command.extend(["--cache_version", self.config.cache_version])
        if self.config.fasta:
            command.extend(["--fasta", self.config.fasta])
        return command

    def execute(
        self,
        input_vcf: str | Path,
        output_json: str | Path,
        *,
        gwas_build: str,
    ) -> VEPExecution:
        require_matching_builds(gwas_build, self.config.genome_build, "VEP annotation")
        executable = self.resolve_executable()
        command = self.build_command(input_vcf, output_json)
        command[0] = executable
        Path(output_json).parent.mkdir(parents=True, exist_ok=True)
        completed = subprocess.run(command, text=True, capture_output=True, check=False)
        if completed.returncode != 0:
            raise ExternalToolError(
                f"VEP failed with exit code {completed.returncode}: {completed.stderr.strip()}"
            )
        if not Path(output_json).is_file():
            raise ExternalToolError("VEP completed without creating its JSON output")
        return VEPExecution(
            backend=self.name,
            vep_version=self.version(executable),
            genome_build=normalize_genome_build(self.config.genome_build).value,
            cache_version=self.config.cache_version,
            fasta=self.config.fasta,
            command=tuple(command),
            run_at=datetime.now(timezone.utc).isoformat(),
            output_path=str(output_json),
            stdout=completed.stdout,
            stderr=completed.stderr,
        )
