"""Post-GWAS LD-panel registry: env-var root, checksum verification, explicit ancestry/build metadata."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest
import yaml

from gwas_agentic_ai.tools.postgwas.errors import PostGWASInputError
from gwas_agentic_ai.tools.postgwas.references import ROOT_ENV, load_ld_panel
from gwas_agentic_ai.tools.postgwas.validation import reference_artifacts

REPO = Path(__file__).resolve().parents[3]
REGISTRY = REPO / "configs" / "postgwas_references.yaml"
PANEL = "ld_panel_eur_grch37_chr1"


def fake_registry(tmp_path: Path, *, ancestry: str = "EUR") -> tuple[Path, Path]:
    root = tmp_path / "refs"
    (root / "ld").mkdir(parents=True)
    files = {}
    for suffix in ("bed", "bim", "fam"):
        path = root / "ld" / f"panel.{suffix}"
        path.write_bytes(f"fixture {suffix}\n".encode())
        files[suffix] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size_bytes": path.stat().st_size}
    registry = tmp_path / "registry.yaml"
    registry.write_text(yaml.safe_dump({
        "schema_version": "postgwas_reference_registry.v1", "registry_id": "fixture",
        "references": {"panel": {"kind": "ld_panel", "name": "fixture panel", "version": "1", "genome_build": "GRCh37",
                                 "prefix": "ld/panel", "metadata": {"ancestry": ancestry}, "files": files}},
    }), encoding="utf-8")
    return registry, root


def test_registered_panel_resolves_under_the_root(tmp_path):
    registry, root = fake_registry(tmp_path)
    prefix, identity = load_ld_panel("panel", registry_path=registry, root=root)
    assert prefix == (root / "ld" / "panel").resolve()
    assert identity.reference_id == "fixture:panel" and identity.genome_build == "GRCh37"
    assert identity.metadata["ancestry"] == "EUR"
    assert [a.role for a in identity.artifacts] == ["ld_panel_bed", "ld_panel_bim", "ld_panel_fam"]
    assert len(reference_artifacts([identity])) == 3  # the adapter's own registry check accepts it


def test_root_comes_from_the_environment_and_has_no_default(tmp_path, monkeypatch):
    registry, root = fake_registry(tmp_path)
    monkeypatch.delenv(ROOT_ENV, raising=False)
    with pytest.raises(PostGWASInputError, match=ROOT_ENV):
        load_ld_panel("panel", registry_path=registry)
    monkeypatch.setenv(ROOT_ENV, str(root))
    assert load_ld_panel("panel", registry_path=registry)[0] == (root / "ld" / "panel").resolve()


def test_changed_file_fails_the_checksum(tmp_path):
    registry, root = fake_registry(tmp_path)
    (root / "ld" / "panel.bim").write_text("altered\n", encoding="utf-8")
    with pytest.raises(PostGWASInputError, match="checksum"):
        load_ld_panel("panel", registry_path=registry, root=root)


def test_missing_file_and_missing_ancestry_fail_closed(tmp_path):
    registry, root = fake_registry(tmp_path)
    (root / "ld" / "panel.fam").unlink()
    with pytest.raises(PostGWASInputError, match="missing"):
        load_ld_panel("panel", registry_path=registry, root=root)
    registry, root = fake_registry(tmp_path / "b", ancestry="")
    with pytest.raises(PostGWASInputError, match="ancestry"):
        load_ld_panel("panel", registry_path=registry, root=root)


def test_committed_registry_has_relative_paths_and_explicit_panel_metadata():
    text = REGISTRY.read_text(encoding="utf-8")
    assert "/Users/" not in text and "default_root" not in text
    entry = yaml.safe_load(text)["references"][PANEL]
    assert not entry["prefix"].startswith("/")
    assert entry["genome_build"] == "GRCh37" and entry["metadata"]["ancestry"] == "EUR"
    assert entry["metadata"]["archive_md5"] == "a7773ab485827b533cb300c76356d76b"
    assert entry["metadata"]["chromosomes"] == ["1"]


@pytest.mark.scientific_external
def test_real_registered_eur_panel_verifies():
    if not os.environ.get(ROOT_ENV):
        pytest.skip(f"{ROOT_ENV} is not set; the registered LD panel lives outside the repository")
    prefix, identity = load_ld_panel(PANEL)
    assert identity.metadata["ancestry"] == "EUR" and identity.genome_build == "GRCh37"
    bim = Path(f"{prefix}.bim")
    with bim.open(encoding="utf-8") as handle:
        rows = [line.split("\t") for line in handle]
    assert len(rows) == identity.metadata["variants"] == 779354
    assert {row[0] for row in rows} == {"1"} and all(row[1].startswith("rs") for row in rows)
    assert [(row[0], row[3]) for row in rows if row[1] == "rs3131972"] == [("1", "752721")]
    assert len({row[1] for row in rows}) == len(rows)  # unique rsIDs (PLINK clump keys)
    assert sum(1 for _ in Path(f"{prefix}.fam").open(encoding="utf-8")) == identity.metadata["samples"] == 489
