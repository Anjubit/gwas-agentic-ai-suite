"""Governed adapter for the authoritative structured literature retriever."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gwas_agentic_ai.tools.timeouts import EVIDENCE_TIMEOUT_SECONDS, GIT_TIMEOUT_SECONDS
from gwas_agentic_ai.contracts.base import ProvenanceLinkV1, ToolIdentityV1
from gwas_agentic_ai.contracts.evidence import (
    CacheStatus,
    CitationIdentityStatus,
    EvidenceAccessScope,
    EvidenceBundleV2,
    EvidenceItemV2,
    EvidenceQueryV1,
    EvidenceRequestV1,
    EvidenceSource,
    LLMProcessingLocation,
    PeerReviewStatus,
    QueryExpansionMethod,
)

from .errors import EvidenceArtifactError, EvidenceExecutionError, EvidenceInputError
from .interface import EvidenceExecutionV1, EvidencePort
from .validation import artifact_ref, file_uri_path, verify_artifact, verify_json_contract, verify_target_lineage

SUPPORTED_SOURCES = frozenset({EvidenceSource.PUBMED, EvidenceSource.EUROPE_PMC})


def _git(root: Path, *args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True, text=True,
            timeout=GIT_TIMEOUT_SECONDS,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _normal_doi(value: str | None) -> str | None:
    if not value:
        return None
    return re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value.strip(), flags=re.I).lower()


def _sources(value: str) -> list[EvidenceSource]:
    result: list[EvidenceSource] = []
    for raw in re.split(r"\s*;\s*", value):
        normal = raw.strip().lower()
        if normal == "arxiv":
            raise EvidenceArtifactError("arXiv record returned despite the governed arXiv prohibition")
        source = {
            "pubmed": EvidenceSource.PUBMED,
            "europe pmc": EvidenceSource.EUROPE_PMC,
            "europe_pmc": EvidenceSource.EUROPE_PMC,
            "pmc": EvidenceSource.PUBMED_CENTRAL,
        }.get(normal)
        if source is None:
            raise EvidenceArtifactError(f"unexpected authoritative retrieval source: {raw!r}")
        if source not in result:
            result.append(source)
    if not result:
        raise EvidenceArtifactError("retrieved record has no recognized source")
    return result


def _evidence_id(article: dict[str, Any]) -> tuple[str, str]:
    pmid = str(article.get("pmid") or "").strip()
    pmcid = str(article.get("pmcid") or "").strip().upper()
    doi = _normal_doi(article.get("doi"))
    arxiv_id = str(article.get("arxiv_id") or "").strip()
    title = " ".join(str(article.get("title") or "").lower().split())
    if pmid:
        return f"pmid:{pmid}", pmid
    if pmcid:
        return f"pmcid:{pmcid}", pmcid
    if doi:
        return f"doi:{doi}", doi
    if arxiv_id:
        return f"arxiv:{arxiv_id}", arxiv_id
    if title:
        digest = hashlib.sha256(title.encode("utf-8")).hexdigest()
        return f"title-sha256:{digest}", f"title-sha256:{digest}"
    raise EvidenceArtifactError("retrieved record lacks both a title and stable identifier")


def _article_to_item(
    article: dict[str, Any], *, query_id: str, query: str, retrieved_at: datetime
) -> EvidenceItemV2:
    sources = _sources(str(article.get("source") or ""))
    evidence_id, stable_id = _evidence_id(article)
    title = str(article.get("title") or "").strip()
    if not title:
        raise EvidenceArtifactError("retrieved record has no title")
    abstract = str(article.get("abstract") or "").strip() or None
    is_preprint = bool(article.get("is_preprint"))
    if is_preprint:
        scope = EvidenceAccessScope.PREPRINT
        peer_review = PeerReviewStatus.PREPRINT
    elif abstract:
        scope = EvidenceAccessScope.ABSTRACT
        peer_review = PeerReviewStatus.NOT_DETERMINED
    else:
        scope = EvidenceAccessScope.TITLE_ONLY
        peer_review = PeerReviewStatus.NOT_DETERMINED
    access_status = str(article.get("access_status") or "UNKNOWN_ACCESS")
    limitations = [str(value) for value in article.get("retrieval_notes", [])]
    if access_status in {"FULL_TEXT_OA", "OA_LINK_AVAILABLE"}:
        limitations.append("An access link was resolved, but full text was not retrieved by this workflow")
    year = article.get("year")
    return EvidenceItemV2(
        evidence_id=evidence_id,
        source=sources[0],
        sources=sources,
        source_identifier=stable_id,
        pmid=str(article["pmid"]).strip() if article.get("pmid") else None,
        pmcid=str(article["pmcid"]).strip().upper() if article.get("pmcid") else None,
        doi=_normal_doi(article.get("doi")),
        title=title,
        authors=[str(value).strip() for value in article.get("authors", []) if str(value).strip()],
        journal=str(article["journal"]).strip() if article.get("journal") else None,
        publication_year=int(year) if year is not None else None,
        abstract=abstract,
        url=str(article["url"]).strip() if article.get("url") else None,
        retrieval_query_ids=[query_id],
        query=query,
        retrieved_at=retrieved_at,
        access_scope=scope,
        access_status=access_status,
        peer_review_status=peer_review,
        citation_validation=CitationIdentityStatus.CITATION_SOURCE_AVAILABLE,
        limitations=limitations,
    )


def _merge_item(existing: EvidenceItemV2, new: EvidenceItemV2) -> EvidenceItemV2:
    """Merge duplicate identifiers deterministically without inventing metadata."""
    payload = existing.model_dump(mode="python")
    payload["sources"] = list(dict.fromkeys([*existing.sources, *new.sources]))
    payload["retrieval_query_ids"] = list(
        dict.fromkeys([*existing.retrieval_query_ids, *new.retrieval_query_ids])
    )
    payload["limitations"] = list(dict.fromkeys([*existing.limitations, *new.limitations]))
    for field in ("pmid", "pmcid", "doi", "journal", "url"):
        if not payload[field] and getattr(new, field):
            payload[field] = getattr(new, field)
    if len(new.authors) > len(existing.authors):
        payload["authors"] = new.authors
    if len(new.abstract or "") > len(existing.abstract or ""):
        payload["abstract"] = new.abstract
        payload["access_scope"] = new.access_scope
    if existing.title != new.title:
        payload["limitations"].append("Duplicate sources supplied differing titles")
    return EvidenceItemV2.model_validate(payload)


class AuthoritativeEvidenceAdapter(EvidencePort):
    """Invoke the selected retriever through its fixed non-LLM search command."""

    def __init__(
        self,
        *,
        implementation_root: str | Path,
        python_executable: str | Path,
        timeout_seconds: float = EVIDENCE_TIMEOUT_SECONDS,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._timeout = float(timeout_seconds)
        self._root = Path(implementation_root).resolve()
        self._python = Path(python_executable).absolute()

    def _validate_request(self, request: EvidenceRequestV1) -> None:
        result_path = file_uri_path(request.postgwas_result_artifact.uri)
        verify_artifact(result_path, request.postgwas_result_artifact, "PostGWASResultV1 artifact")
        verify_json_contract(result_path, request.postgwas_result, "PostGWASResultV1 artifact")
        verify_target_lineage(request)
        if set(request.requested_sources) != SUPPORTED_SOURCES:
            raise EvidenceInputError(
                "the authoritative search CLI is governed only for a combined PubMed and Europe PMC request"
            )
        policy = request.query_policy
        if policy.expansion_method != QueryExpansionMethod.DETERMINISTIC_RULES:
            raise EvidenceInputError("the authoritative retriever uses visible deterministic query expansion")
        if policy.filters:
            raise EvidenceInputError("the authoritative retriever does not implement governed filters")
        if policy.cache_enabled:
            raise EvidenceInputError("the authoritative retriever has no validated cache implementation")

    def _version(self) -> str:
        try:
            with (self._root / "pyproject.toml").open("rb") as handle:
                return str(tomllib.load(handle)["project"]["version"])
        except (OSError, KeyError, tomllib.TOMLDecodeError) as exc:
            raise EvidenceInputError(f"cannot establish authoritative retriever version: {exc}") from exc

    def retrieve(self, request: EvidenceRequestV1, *, output_dir: Path) -> EvidenceExecutionV1:
        started = time.monotonic()
        self._validate_request(request)
        output = output_dir.resolve()
        if output.exists() and any(output.iterdir()):
            raise EvidenceArtifactError("evidence output directory must be absent or empty")
        output.mkdir(parents=True, exist_ok=True)

        request_path = output / "evidence_request.json"
        request_path.write_text(request.model_dump_json(indent=2), encoding="utf-8")
        request_ref = artifact_ref(
            request_path, artifact_id=f"{request.request_id}:request", role="evidence_request"
        )

        environment = os.environ.copy()
        source = str(self._root / "src")
        environment["PYTHONPATH"] = source + (
            os.pathsep + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""
        )
        raw_refs = []
        queries: list[EvidenceQueryV1] = []
        merged: dict[str, EvidenceItemV2] = {}
        warnings: list[str] = []
        command_records: list[dict[str, Any]] = []

        for target in request.targets:
            target_dir = output / "retrieval" / target.target_id
            command = [
                str(self._python), "-m", "litagent.cli", "search", target.original_query,
                "--out", str(target_dir), "--max-results",
                str(request.query_policy.max_results_per_source), "--include-arxiv", "no",
            ]
            try:
                completed = subprocess.run(
                    command, cwd=self._root, env=environment, text=True, capture_output=True, check=False,
                    timeout=self._timeout,
                )
            except subprocess.TimeoutExpired as exc:
                raise EvidenceExecutionError(
                    f"authoritative retrieval timed out for {target.target_id!r} after {self._timeout:g} s"
                ) from exc
            command_records.append(
                {
                    "target_id": target.target_id,
                    "argv": command[1:],
                    "returncode": completed.returncode,
                    "stdout": completed.stdout,
                    "stderr": completed.stderr,
                }
            )
            if completed.returncode != 0:
                raise EvidenceExecutionError(
                    f"authoritative retrieval failed for {target.target_id!r} with exit code "
                    f"{completed.returncode}: {completed.stderr.strip()}"
                )
            paths = {name: target_dir / name for name in ("query.json", "articles.json", "manifest.json")}
            try:
                query_payload = json.loads(paths["query.json"].read_text(encoding="utf-8"))
                articles = json.loads(paths["articles.json"].read_text(encoding="utf-8"))
                native_manifest = json.loads(paths["manifest.json"].read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise EvidenceArtifactError(f"malformed retrieval artifact for {target.target_id}: {exc}") from exc
            if not isinstance(articles, list) or not isinstance(native_manifest, dict):
                raise EvidenceArtifactError("authoritative retrieval artifacts have unexpected shapes")
            if query_payload.get("query") != target.original_query:
                raise EvidenceArtifactError("authoritative retriever changed the original query invisibly")
            if query_payload.get("include_arxiv") != "no":
                raise EvidenceArtifactError("authoritative retriever did not preserve the arXiv prohibition")
            expanded = query_payload.get("expanded_queries")
            if not isinstance(expanded, list) or not expanded or expanded[0] != target.original_query:
                raise EvidenceArtifactError("query expansion provenance is missing or changed the base query")
            if native_manifest.get("article_count") != len(articles):
                raise EvidenceArtifactError("native article count differs from articles.json")
            requested = set(native_manifest.get("sources_requested", []))
            if requested != {"PubMed", "Europe PMC"}:
                raise EvidenceArtifactError("native source set differs from the governed request")
            errors = native_manifest.get("errors", [])
            if not isinstance(errors, list):
                raise EvidenceArtifactError("native retrieval errors are malformed")
            failed_sources = {
                EvidenceSource.PUBMED if str(error).startswith("PubMed:") else EvidenceSource.EUROPE_PMC
                for error in errors
                if str(error).startswith(("PubMed:", "Europe PMC:"))
            }
            if not articles and failed_sources == SUPPORTED_SOURCES:
                raise EvidenceExecutionError("all governed retrieval sources failed: " + "; ".join(errors))
            if not articles:
                warnings.append(f"No records retrieved for target {target.target_id}")
            warnings.extend(f"{target.target_id}: {error}" for error in errors)
            try:
                retrieved_at = datetime.fromisoformat(str(native_manifest["created_at"]).replace("Z", "+00:00"))
            except (KeyError, ValueError) as exc:
                raise EvidenceArtifactError("native retrieval timestamp is missing or invalid") from exc
            if retrieved_at.tzinfo is None:
                raise EvidenceArtifactError("native retrieval timestamp is not timezone-aware")

            by_source: dict[EvidenceSource, list[str]] = {source: [] for source in SUPPORTED_SOURCES}
            for article in articles:
                if not isinstance(article, dict):
                    raise EvidenceArtifactError("articles.json contains a non-object record")
                provisional_query_id = f"{request.request_id}:{target.target_id}:combined"
                item = _article_to_item(
                    article, query_id=provisional_query_id, query=target.original_query,
                    retrieved_at=retrieved_at,
                )
                article_sources = [source for source in item.sources if source in SUPPORTED_SOURCES]
                if not article_sources:
                    raise EvidenceArtifactError("retrieved record is not attributable to a governed source")
                query_ids = [f"{request.request_id}:{target.target_id}:{source.value.lower()}" for source in article_sources]
                item = item.model_copy(update={"retrieval_query_ids": query_ids})
                for source_name in article_sources:
                    by_source[source_name].append(item.evidence_id)
                if item.evidence_id in merged:
                    merged[item.evidence_id] = _merge_item(merged[item.evidence_id], item)
                else:
                    merged[item.evidence_id] = item

            for source_name in sorted(SUPPORTED_SOURCES, key=lambda value: value.value):
                query_id = f"{request.request_id}:{target.target_id}:{source_name.value.lower()}"
                error = next(
                    (str(value) for value in errors if str(value).lower().startswith(source_name.value.replace("_", " ").lower() + ":")),
                    None,
                )
                queries.append(
                    EvidenceQueryV1(
                        query_id=query_id,
                        target_id=target.target_id,
                        source=source_name,
                        original_query=target.original_query,
                        executed_query=target.original_query,
                        expanded_queries=[str(value) for value in expanded],
                        expansion_method=QueryExpansionMethod.DETERMINISTIC_RULES,
                        searched_at=retrieved_at,
                        result_identifiers=list(dict.fromkeys(by_source[source_name])),
                        retrieval_limit=request.query_policy.max_results_per_source,
                        filters={}, cache_status=CacheStatus.DISABLED, error=error,
                    )
                )
            for name, path in paths.items():
                raw_refs.append(
                    artifact_ref(
                        path,
                        artifact_id=f"{request.request_id}:{target.target_id}:raw:{name}",
                        role=f"authoritative_retrieval_{name}",
                    )
                )

        commit = _git(self._root, "rev-parse", "HEAD")
        dirty = bool(_git(self._root, "status", "--porcelain"))
        tool = ToolIdentityV1(
            name="literature-evidence-agent", version=self._version(),
            repository=str(self._root), git_commit=commit,
        )
        provenance = ProvenanceLinkV1(
            run_id=request.provenance.run_id,
            action_id=request.request_id,
            tool=tool,
            input_artifact_ids=[request.postgwas_result_artifact.artifact_id, request_ref.artifact_id],
            recorded_at=datetime.now(UTC),
        )
        bundle_id = f"{request.request_id}-bundle"
        bundle = EvidenceBundleV2(
            bundle_id=bundle_id,
            bundle_artifact_id=f"{bundle_id}:artifact",
            research_question="; ".join(target.original_query for target in request.targets),
            evidence_request=request,
            retrieval_queries=[target.original_query for target in request.targets],
            query_records=queries,
            evidence_items=list(merged.values()),
            claim_links=[],
            raw_retrieval_artifacts=raw_refs,
            retrieval_tools=[tool],
            prompt_version=None,
            llm_processing_location=LLMProcessingLocation.NOT_USED,
            warnings=list(dict.fromkeys(warnings)),
            provenance=provenance,
        )
        bundle_path = output / "evidence_bundle.json"
        bundle_path.write_text(bundle.model_dump_json(indent=2), encoding="utf-8")
        try:
            reloaded = EvidenceBundleV2.model_validate_json(bundle_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise EvidenceArtifactError(f"written evidence bundle cannot be reloaded: {exc}") from exc
        if reloaded != bundle:
            raise EvidenceArtifactError("written evidence bundle differs after reload")
        bundle_ref = artifact_ref(
            bundle_path, artifact_id=bundle.bundle_artifact_id, role="evidence_bundle"
        )

        integration_root = Path(__file__).resolve().parents[4]
        integration_manifest = {
            "schema_version": "evidence_integration_manifest.v1",
            "request_id": request.request_id,
            "postgwas_result_artifact": request.postgwas_result_artifact.model_dump(mode="json"),
            "evidence_request_artifact": request_ref.model_dump(mode="json"),
            "evidence_bundle_artifact": bundle_ref.model_dump(mode="json"),
            "raw_retrieval_artifacts": [item.model_dump(mode="json") for item in raw_refs],
            "retriever": tool.model_dump(mode="json"),
            "retriever_dirty": dirty,
            "adapter_git_commit": _git(integration_root, "rev-parse", "HEAD"),
            "adapter_dirty": bool(_git(integration_root, "status", "--porcelain")),
            "llm_used": False,
            "commands": command_records,
            "runtime_seconds": time.monotonic() - started,
            "warnings": bundle.warnings,
            "created_at": datetime.now(UTC).isoformat(),
        }
        manifest_path = output / "evidence_integration_manifest.json"
        manifest_path.write_text(
            json.dumps(integration_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        manifest_ref = artifact_ref(
            manifest_path,
            artifact_id=f"{request.request_id}:integration-manifest",
            role="evidence_integration_manifest",
        )
        return EvidenceExecutionV1(
            bundle=bundle,
            bundle_artifact=bundle_ref,
            request_artifact=request_ref,
            integration_manifest_artifact=manifest_ref,
            raw_retrieval_artifacts=tuple(raw_refs),
        )
