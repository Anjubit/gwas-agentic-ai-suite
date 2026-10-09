"""Structured locus construction independent of an LD-clumping backend."""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from gwas_postgwas.loci.lead_variants import classify_locus


@dataclass(frozen=True)
class ParsedClump:
    chromosome: str
    lead_variant: str
    position: int
    lead_p: float
    members: tuple[str, ...]


@dataclass(frozen=True)
class LocusRecord:
    locus_id: str
    lead_variant: str
    chromosome: str
    position: int
    lead_p: float
    clump_members: tuple[str, ...]
    number_of_members: int
    locus_label: str
    clump_p1: float
    clump_p2: float
    clump_r2: float
    clump_kb: int
    reference_panel: str
    ancestry: str
    genome_build: str
    method: str
    command_used: tuple[str, ...]

    def to_dict(self) -> dict:
        result = asdict(self)
        result["clump_members"] = list(self.clump_members)
        result["command_used"] = list(self.command_used)
        return result


def construct_loci(
    clumps: Iterable[ParsedClump],
    *,
    p1: float,
    p2: float,
    r2: float,
    kb: int,
    reference_panel: str,
    ancestry: str,
    genome_build: str,
    method: str,
    command_used: Iterable[str],
    genome_wide_threshold: float = 5e-8,
    suggestive_threshold: float = 1e-5,
) -> list[LocusRecord]:
    ordered = sorted(clumps, key=lambda row: (row.lead_p, row.chromosome, row.position, row.lead_variant))
    command = tuple(command_used)
    records: list[LocusRecord] = []
    for index, clump in enumerate(ordered, start=1):
        members = tuple(dict.fromkeys((clump.lead_variant, *clump.members)))
        records.append(
            LocusRecord(
                locus_id=f"L{index:04d}",
                lead_variant=clump.lead_variant,
                chromosome=clump.chromosome,
                position=clump.position,
                lead_p=clump.lead_p,
                clump_members=members,
                number_of_members=len(members),
                locus_label=classify_locus(
                    clump.lead_p, genome_wide_threshold, suggestive_threshold
                ).value,
                clump_p1=p1,
                clump_p2=p2,
                clump_r2=r2,
                clump_kb=kb,
                reference_panel=reference_panel,
                ancestry=ancestry,
                genome_build=genome_build,
                method=method,
                command_used=command,
            )
        )
    return records


def write_loci(records: Iterable[LocusRecord], path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fields = [field.name for field in LocusRecord.__dataclass_fields__.values()]
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for record in records:
            row = asdict(record)
            row["clump_members"] = ";".join(record.clump_members)
            row["command_used"] = " ".join(record.command_used)
            writer.writerow(row)
    return output


def read_loci(path: str | Path) -> list[LocusRecord]:
    records: list[LocusRecord] = []
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            records.append(
                LocusRecord(
                    locus_id=row["locus_id"],
                    lead_variant=row["lead_variant"],
                    chromosome=row["chromosome"],
                    position=int(row["position"]),
                    lead_p=float(row["lead_p"]),
                    clump_members=tuple(filter(None, row["clump_members"].split(";"))),
                    number_of_members=int(row["number_of_members"]),
                    locus_label=row["locus_label"],
                    clump_p1=float(row["clump_p1"]),
                    clump_p2=float(row["clump_p2"]),
                    clump_r2=float(row["clump_r2"]),
                    clump_kb=int(row["clump_kb"]),
                    reference_panel=row["reference_panel"],
                    ancestry=row["ancestry"],
                    genome_build=row["genome_build"],
                    method=row["method"],
                    command_used=tuple(row["command_used"].split()),
                )
            )
    return records

