from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from gwas_build_agent.reference import build_sqlite_reference


@pytest.fixture
def reference_pair(tmp_path: Path):
    ref37 = tmp_path / "ref37.tsv"
    ref38 = tmp_path / "ref38.tsv"
    lines37 = ["variant_id\tchromosome\tposition"]
    lines38 = ["variant_id\tchromosome\tposition"]
    for i in range(1, 301):
        chrom = str(((i - 1) % 22) + 1)
        lines37.append(f"rs{i}\t{chrom}\t{100000+i}")
        lines38.append(f"rs{i}\t{chrom}\t{200000+i}")
    ref37.write_text("\n".join(lines37) + "\n")
    ref38.write_text("\n".join(lines38) + "\n")
    db37 = tmp_path / "grch37.sqlite"
    db38 = tmp_path / "grch38.sqlite"
    build_sqlite_reference(ref37, db37)
    build_sqlite_reference(ref38, db38)
    return db37, db38


@pytest.fixture
def sumstats_factory(tmp_path: Path):
    def factory(build="37", *, n=150, gzip_output=False, with_rsid=True, filename="study.tsv"):
        path = tmp_path / (filename + (".gz" if gzip_output else ""))
        header = "SNP\tCHR\tBP\tA1\tA2" if with_rsid else "CHR\tBP\tA1\tA2"
        rows = [header]
        for i in range(1, n + 1):
            chrom = str(((i - 1) % 22) + 1)
            pos = (100000 if build == "37" else 200000) + i
            if with_rsid:
                rows.append(f"rs{i}\t{chrom}\t{pos}\tA\tG")
            else:
                rows.append(f"{chrom}\t{pos}\tA\tG")
        content = "\n".join(rows) + "\n"
        if gzip_output:
            with gzip.open(path, "wt") as handle:
                handle.write(content)
        else:
            path.write_text(content)
        return path
    return factory
