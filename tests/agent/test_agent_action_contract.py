from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.agent import AgentActionV1
from gwas_agentic_ai.contracts.enums import AgentActionName


def test_agent_action_rejects_nested_shell_payload():
    with pytest.raises(ValidationError):
        AgentActionV1(
            action_id="action-1",
            run_id="run-1",
            sequence=1,
            action=AgentActionName.RUN_POST_GWAS,
            requested_by="supervisor",
            reason="test",
            input_contract="PostGWASRequestV1",
            parameters={"backend": {"command": "rm -rf anything"}},
            selected_at=datetime.now(UTC),
        )
