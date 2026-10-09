"""Declarative bounded action registry; this module executes nothing."""

from __future__ import annotations

from pydantic import Field

from gwas_agentic_ai.contracts.base import ContractModel
from gwas_agentic_ai.contracts.enums import AgentActionName


class ActionDefinitionV1(ContractModel):
    action: AgentActionName
    input_contract: str
    output_contract: str
    allowed_preconditions: list[str] = Field(min_length=1)
    success_state: str
    failure_state: str
    human_review_conditions: list[str] = Field(default_factory=list)
    provenance_requirements: list[str] = Field(min_length=1)


COMMON_PROVENANCE = [
    "run_id",
    "action_id",
    "tool/model identity and version",
    "input artifact SHA256",
    "output artifact SHA256 when created",
]


ACTION_REGISTRY: dict[AgentActionName, ActionDefinitionV1] = {
    AgentActionName.DISCOVER_STUDIES: ActionDefinitionV1(
        action=AgentActionName.DISCOVER_STUDIES,
        input_contract="StudySearchRequestV1",
        output_contract="StudyCandidateSetV1",
        allowed_preconditions=["trait or approved study query is present"],
        success_state="STUDY_CANDIDATES_OBSERVED",
        failure_state="BLOCKED",
        human_review_conditions=["no compatible study is observed"],
        provenance_requirements=COMMON_PROVENANCE + ["catalog endpoint", "query", "retrieval timestamp"],
    ),
    AgentActionName.SELECT_STUDY: ActionDefinitionV1(
        action=AgentActionName.SELECT_STUDY,
        input_contract="StudyCandidateSetV1",
        output_contract="StudySelectionV1",
        allowed_preconditions=["candidate metadata and deterministic compatibility observations exist"],
        success_state="STUDY_SELECTED",
        failure_state="WAITING_FOR_HUMAN_REVIEW",
        human_review_conditions=["multiple materially different compatible candidates", "partial support only"],
        provenance_requirements=COMMON_PROVENANCE + ["selection criteria", "observed accession"],
    ),
    AgentActionName.ACQUIRE_INPUT: ActionDefinitionV1(
        action=AgentActionName.ACQUIRE_INPUT,
        input_contract="StudySelectionV1 + AcquisitionPolicyV1",
        output_contract="ArtifactRefV1",
        allowed_preconditions=["resource URL was deterministically resolved", "download permission is explicit"],
        success_state="INPUT_ACQUIRED",
        failure_state="BLOCKED",
        human_review_conditions=["permission absent", "resource identity changed"],
        provenance_requirements=COMMON_PROVENANCE + ["source URL", "accession", "download timestamp"],
    ),
    AgentActionName.INSPECT_INPUT: ActionDefinitionV1(
        action=AgentActionName.INSPECT_INPUT,
        input_contract="ArtifactRefV1",
        output_contract="InputInspectionV1",
        allowed_preconditions=["input artifact exists and checksum is verified"],
        success_state="INPUT_INSPECTED",
        failure_state="BLOCKED",
        human_review_conditions=["unsupported format", "unresolvable schema"],
        provenance_requirements=COMMON_PROVENANCE,
    ),
    AgentActionName.RESOLVE_BUILD: ActionDefinitionV1(
        action=AgentActionName.RESOLVE_BUILD,
        input_contract="BuildResolverRequestV1",
        output_contract="BuildResolutionV1",
        allowed_preconditions=["input inspection succeeded"],
        success_state="BUILD_RESOLVED",
        failure_state="BLOCKED",
        human_review_conditions=["UNKNOWN", "AMBIGUOUS", "CONFLICT", "unsupported GRCh36"],
        provenance_requirements=COMMON_PROVENANCE + ["reference bundle identity"],
    ),
    AgentActionName.REQUEST_HUMAN_REVIEW: ActionDefinitionV1(
        action=AgentActionName.REQUEST_HUMAN_REVIEW,
        input_contract="HumanReviewRequestV1",
        output_contract="HumanReviewDecisionV1",
        allowed_preconditions=["a blocking or policy-defined review condition exists"],
        success_state="REVIEW_RECORDED",
        failure_state="WAITING_FOR_HUMAN_REVIEW",
        provenance_requirements=COMMON_PROVENANCE + ["reviewer identity", "decision rationale"],
    ),
    AgentActionName.HARMONISE: ActionDefinitionV1(
        action=AgentActionName.HARMONISE,
        input_contract="BuildResolutionV1 + HarmonisationRequestV1",
        output_contract="HarmonisationManifestV1",
        allowed_preconditions=["build gate is PROCEED", "reference bundle validated"],
        success_state="HARMONISED",
        failure_state="BLOCKED",
        human_review_conditions=["reference mismatch", "ambiguous variants above approved policy"],
        provenance_requirements=COMMON_PROVENANCE + ["reference checksums", "transformation counts"],
    ),
    AgentActionName.VALIDATE_HARMONISATION: ActionDefinitionV1(
        action=AgentActionName.VALIDATE_HARMONISATION,
        input_contract="HarmonisationManifestV1",
        output_contract="StageResultV1",
        allowed_preconditions=["harmonisation produced an artifact-backed result"],
        success_state="HARMONISATION_VALIDATED",
        failure_state="BLOCKED",
        human_review_conditions=["correction propagation not demonstrated", "schema invalid"],
        provenance_requirements=COMMON_PROVENANCE + ["validation rule versions"],
    ),
    AgentActionName.RUN_POST_GWAS: ActionDefinitionV1(
        action=AgentActionName.RUN_POST_GWAS,
        input_contract="PostGWASRequestV1",
        output_contract="PostGWASResultV1",
        allowed_preconditions=["harmonisation validated", "build explicit", "required references validated"],
        success_state="POST_GWAS_COMPLETE",
        failure_state="BLOCKED",
        human_review_conditions=["ancestry missing", "LD panel missing or incompatible", "REF/ALT unavailable for VEP"],
        provenance_requirements=COMMON_PROVENANCE + ["PLINK/VEP versions", "reference panel checksums"],
    ),
    AgentActionName.SEARCH_LITERATURE: ActionDefinitionV1(
        action=AgentActionName.SEARCH_LITERATURE,
        input_contract="EvidenceRequestV1",
        output_contract="EvidenceBundleV2",
        allowed_preconditions=["query is derived from observed study/locus/gene artifacts"],
        success_state="EVIDENCE_RETRIEVED",
        failure_state="BLOCKED",
        human_review_conditions=["provider policy or data classification requires consent"],
        provenance_requirements=COMMON_PROVENANCE + ["queries", "retrieval timestamp", "source identifiers"],
    ),
    AgentActionName.SYNTHESISE_EVIDENCE: ActionDefinitionV1(
        action=AgentActionName.SYNTHESISE_EVIDENCE,
        input_contract="EvidenceBundleV2",
        output_contract="EvidenceSynthesisV1",
        allowed_preconditions=["retrieved evidence items have stable identifiers"],
        success_state="EVIDENCE_SYNTHESISED",
        failure_state="BLOCKED",
        human_review_conditions=["insufficient evidence for requested claim"],
        provenance_requirements=COMMON_PROVENANCE + ["provider/model", "prompt version", "evidence IDs"],
    ),
    AgentActionName.VALIDATE_EVIDENCE: ActionDefinitionV1(
        action=AgentActionName.VALIDATE_EVIDENCE,
        input_contract="EvidenceSynthesisV1 + EvidenceBundleV2",
        output_contract="EvidenceValidationV1",
        allowed_preconditions=["synthesis contains explicit claim-to-evidence links"],
        success_state="EVIDENCE_VALIDATED",
        failure_state="EVIDENCE_FLAGGED",
        human_review_conditions=["UNSUPPORTED or semantically uncertain claim"],
        provenance_requirements=COMMON_PROVENANCE + ["citation checks", "entailment assessment"],
    ),
    AgentActionName.GENERATE_REPORT: ActionDefinitionV1(
        action=AgentActionName.GENERATE_REPORT,
        input_contract="SupervisorStateV1",
        output_contract="SupervisorReportV1",
        allowed_preconditions=["all included claims and artifacts carry validation status"],
        success_state="REPORT_GENERATED",
        failure_state="BLOCKED",
        human_review_conditions=["unresolved scientific warning", "unsupported claim"],
        provenance_requirements=COMMON_PROVENANCE + ["linked native reports", "limitations"],
    ),
    AgentActionName.STOP: ActionDefinitionV1(
        action=AgentActionName.STOP,
        input_contract="SupervisorStateV1",
        output_contract="SupervisorStateV1",
        allowed_preconditions=["terminal success, safety stop, or unrecoverable bounded failure"],
        success_state="STOPPED",
        failure_state="STOPPED",
        provenance_requirements=COMMON_PROVENANCE + ["terminal reason"],
    ),
}
