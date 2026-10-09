"""Registry entries for Phase 3 allowlisted actions must name contracts that exist."""

import gwas_agentic_ai.contracts as contracts
import gwas_agentic_ai.contracts.supervisor as supervisor_contracts
from gwas_agentic_ai.orchestration.actions import ACTION_REGISTRY
from gwas_agentic_ai.tools.build_resolver.interface import BuildResolverRequestV1
from gwas_agentic_ai.tools.harmonisation.interface import HarmonisationRequestV1
from gwas_agentic_ai.tools.postgwas.interface import PostGWASRequestV1
from tests.supervisor_helpers import policy

KNOWN = {
    **{name: getattr(contracts, name) for name in contracts.__all__},
    **{name: getattr(supervisor_contracts, name) for name in dir(supervisor_contracts) if name.endswith("V1")},
    "BuildResolverRequestV1": BuildResolverRequestV1,
    "HarmonisationRequestV1": HarmonisationRequestV1,
    "PostGWASRequestV1": PostGWASRequestV1,
    "EvidenceRequestV1": contracts.EvidenceRequestV1,
}


def test_allowlisted_actions_reference_existing_contracts():
    for action in policy().allowed_actions:
        definition = ACTION_REGISTRY[action]
        for contract in (definition.input_contract, definition.output_contract):
            names = [part.strip() for part in contract.split("+")]
            assert all(name in KNOWN for name in names), (action, contract)


def test_search_literature_keeps_its_name_and_uses_the_v2_bundle():
    definition = ACTION_REGISTRY["SEARCH_LITERATURE"]
    assert (definition.input_contract, definition.output_contract) == ("EvidenceRequestV1", "EvidenceBundleV2")
