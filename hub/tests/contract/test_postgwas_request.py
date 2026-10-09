from pathlib import Path

import pytest

from gwas_agentic_ai.tools.postgwas.interface import PostGWASRequestV1
from postgwas_helpers import make_request


def test_postgwas_request_is_versioned_and_strict(tmp_path):
    request = make_request(tmp_path)
    assert request.schema_version == "post_gwas_request.v1"
    with pytest.raises(ValueError):
        PostGWASRequestV1(**request.model_dump(), unexpected=True)


def test_output_cannot_be_an_input_directory(tmp_path):
    request = make_request(tmp_path)
    values = request.model_dump()
    values["output_dir"] = Path(request.analysis_ready_artifact_path).parent
    with pytest.raises(ValueError, match="must not be"):
        PostGWASRequestV1(**values)
