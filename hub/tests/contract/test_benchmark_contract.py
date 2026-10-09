from gwas_agentic_ai.contracts.benchmark import BenchmarkResultV1


def test_benchmark_contract_has_no_composite_ai_accuracy_field():
    assert "composite_ai_accuracy" not in BenchmarkResultV1.model_fields
