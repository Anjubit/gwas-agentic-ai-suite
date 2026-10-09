from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.orchestration.actions import ACTION_REGISTRY


def test_every_allowlisted_action_has_a_complete_definition():
    assert set(ACTION_REGISTRY) == set(AgentActionName)
    for definition in ACTION_REGISTRY.values():
        assert definition.input_contract
        assert definition.output_contract
        assert definition.allowed_preconditions
        assert definition.success_state
        assert definition.failure_state
        assert definition.provenance_requirements


def test_action_space_contains_no_shell_execution():
    prohibited = {"SHELL", "COMMAND", "EXEC", "PYTHON", "SCRIPT"}
    assert all(not any(term in action.value for term in prohibited) for action in AgentActionName)
