"""PLINK 1.9 LD-clumping backend and output parser."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from gwas_postgwas.exceptions import (
    ExternalToolError,
    GenomeBuildMismatchError,
    ReferencePanelError,
)
from gwas_postgwas.io.schemas import normalize_genome_build
from gwas_postgwas.loci.locus_definition import ParsedClump


@dataclass(frozen=True)
class LDReferencePanel:
    path: str
    genome_build: str
    ancestry: str
    source: str
    reference_identifier: str

    def __post_init__(self) -> None:
        normalize_genome_build(self.genome_build)
        for name in ("path", "ancestry", "source", "reference_identifier"):
            if not str(getattr(self, name)).strip():
                raise ReferencePanelError(f"Reference panel {name} must be explicitly declared")

    def to_dict(self) -> dict:
        result = asdict(self)
        result["genome_build"] = normalize_genome_build(self.genome_build).value
        return result

    def require_plink_files(self) -> None:
        missing = [
            f"{self.path}{suffix}"
            for suffix in (".bed", ".bim", ".fam")
            if not Path(f"{self.path}{suffix}").is_file()
        ]
        if missing:
            raise ReferencePanelError("Missing PLINK reference files: " + ", ".join(missing))


@dataclass(frozen=True)
class ClumpConfig:
    p1: float = 5e-8
    p2: float = 1e-5
    r2: float = 0.1
    kb: int = 250
    genome_wide_threshold: float = 5e-8
    suggestive_threshold: float = 1e-5

    def __post_init__(self) -> None:
        if not 0 < self.p1 <= 1 or not 0 < self.p2 <= 1:
            raise ValueError("p1 and p2 must be in (0, 1]")
        if self.p1 > self.p2:
            raise ValueError("p1 must be less than or equal to p2")
        if not 0 <= self.r2 <= 1:
            raise ValueError("r2 must be in [0, 1]")
        if self.kb <= 0:
            raise ValueError("kb must be positive")
        if not 0 < self.genome_wide_threshold <= self.suggestive_threshold <= 1:
            raise ValueError("significance thresholds must satisfy genome-wide <= suggestive")


@dataclass(frozen=True)
class ClumpExecution:
    command: tuple[str, ...]
    executable_version: str
    output_prefix: str
    stdout: str
    stderr: str


class ClumpingBackend(Protocol):
    name: str

    def build_command(
        self,
        clump_input: str | Path,
        reference: LDReferencePanel,
        output_prefix: str | Path,
        config: ClumpConfig,
    ) -> list[str]: ...

    def execute(
        self,
        clump_input: str | Path,
        reference: LDReferencePanel,
        output_prefix: str | Path,
        config: ClumpConfig,
    ) -> ClumpExecution: ...


def require_matching_builds(gwas_build: str, resource_build: str, resource: str) -> str:
    gwas = normalize_genome_build(gwas_build)
    other = normalize_genome_build(resource_build)
    if gwas != other:
        raise GenomeBuildMismatchError(
            f"GWAS build {gwas.value} does not match {resource} build {other.value}"
        )
    return gwas.value


class Plink19Backend:
    """PLINK 1.9 backend; PLINK 2 can implement the same protocol later."""

    name = "plink1.9"

    def __init__(self, executable: str = "plink") -> None:
        self.executable = executable

    def resolve_executable(self) -> str:
        resolved = shutil.which(self.executable)
        if not resolved:
            raise ExternalToolError(f"PLINK 1.9 executable not found: {self.executable}")
        return resolved

    def version(self, executable: str | None = None) -> str:
        binary = executable or self.resolve_executable()
        completed = subprocess.run(
            [binary, "--version"], text=True, capture_output=True, check=False
        )
        text = (completed.stdout or completed.stderr).strip()
        if completed.returncode != 0 or not text:
            raise ExternalToolError("Unable to determine PLINK version")
        if "PLINK v1.9" not in text and "PLINK 1.9" not in text:
            raise ExternalToolError(f"Expected PLINK 1.9, found: {text.splitlines()[0]}")
        return text.splitlines()[0]

    def build_command(
        self,
        clump_input: str | Path,
        reference: LDReferencePanel,
        output_prefix: str | Path,
        config: ClumpConfig,
    ) -> list[str]:
        return [
            self.executable,
            "--bfile",
            reference.path,
            "--clump",
            str(clump_input),
            "--clump-snp-field",
            "SNP",
            "--clump-field",
            "P",
            "--clump-p1",
            str(config.p1),
            "--clump-p2",
            str(config.p2),
            "--clump-r2",
            str(config.r2),
            "--clump-kb",
            str(config.kb),
            "--out",
            str(output_prefix),
        ]

    def execute(
        self,
        clump_input: str | Path,
        reference: LDReferencePanel,
        output_prefix: str | Path,
        config: ClumpConfig,
    ) -> ClumpExecution:
        reference.require_plink_files()
        executable = self.resolve_executable()
        version = self.version(executable)
        command = self.build_command(clump_input, reference, output_prefix, config)
        command[0] = executable
        Path(output_prefix).parent.mkdir(parents=True, exist_ok=True)
        completed = subprocess.run(command, text=True, capture_output=True, check=False)
        if completed.returncode != 0:
            raise ExternalToolError(
                f"PLINK clumping failed with exit code {completed.returncode}: "
                f"{completed.stderr.strip()}"
            )
        return ClumpExecution(
            command=tuple(command),
            executable_version=version,
            output_prefix=str(output_prefix),
            stdout=completed.stdout,
            stderr=completed.stderr,
        )


_MEMBER_SUFFIX = re.compile(r"\(\d+\)$")


def parse_plink_clumped(path: str | Path) -> list[ParsedClump]:
    clumped_path = Path(path)
    if not clumped_path.is_file():
        raise ExternalToolError(f"PLINK clump output not found: {clumped_path}")
    lines = [line.strip() for line in clumped_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines or lines == ["No significant --clump results."]:
        return []
    header = lines[0].split()
    required = {"CHR", "SNP", "BP", "P"}
    if not required.issubset(header):
        raise ExternalToolError("PLINK clump output is missing CHR/SNP/BP/P columns")
    records: list[ParsedClump] = []
    for line_number, line in enumerate(lines[1:], start=2):
        values = line.split()
        if len(values) < len(header):
            values.extend([""] * (len(header) - len(values)))
        row = dict(zip(header, values))
        try:
            raw_members = row.get("SP2", "")
            members = tuple(
                _MEMBER_SUFFIX.sub("", member.strip())
                for member in raw_members.split(",")
                if member.strip() and member.strip().upper() != "NONE"
            )
            records.append(
                ParsedClump(
                    chromosome=row["CHR"].removeprefix("chr"),
                    lead_variant=row["SNP"],
                    position=int(row["BP"]),
                    lead_p=float(row["P"]),
                    members=members,
                )
            )
        except (KeyError, ValueError) as exc:
            raise ExternalToolError(
                f"Malformed PLINK clump row {line_number}: {exc}"
            ) from exc
    return records
