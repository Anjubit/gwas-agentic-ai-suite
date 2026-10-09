"""MachineEnvironmentV2 / RunManifestV2: new runs write V2, V1 manifests still load, unknown versions fail closed."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from gwas_agentic_ai.contracts.provenance import (
    MachineEnvironmentV2,
    RunManifestV1,
    RunManifestV2,
    UnknownRunManifestVersionError,
    parse_run_manifest,
)
from gwas_agentic_ai.provenance.machine import (
    IOREG,
    SW_VERS,
    SYSCTL,
    collect_machine_environment,
    parse_platform_uuid,
    parse_sw_vers,
)

SYSCTL_VALUES = {
    "hw.model": "Mac14,3", "machdep.cpu.brand_string": "Apple M2", "hw.memsize": "17179869184",
    "hw.physicalcpu": "8", "hw.logicalcpu": "8", "hw.perflevel0.physicalcpu": "4", "hw.perflevel1.physicalcpu": "4",
}
SW_VERS_TEXT = "ProductName:\t\tmacOS\nProductVersion:\t\t26.3\nBuildVersion:\t\t25D125\n"
UUID = "12345678-ABCD-4EF0-9876-0123456789AB"
IOREG_TEXT = f'+-o Mac  <class IOPlatformExpertDevice>\n    "IOPlatformUUID" = "{UUID}"\n'
RUNTIME = {"ollama_server_version": "0.18.3", "ollama_placement": [
    {"name": "fixture:latest", "digest": "a" * 64, "size": 7_000_000_000, "size_vram": 7_000_000_000,
     "context_length": 4096, "expires_at": "2026-10-06T12:05:00Z"}]}


def darwin_runner(args):
    if args[0] == SYSCTL:
        return SYSCTL_VALUES.get(args[2], None) and SYSCTL_VALUES[args[2]] + "\n"
    if args[0] == SW_VERS:
        return SW_VERS_TEXT
    if args[0] == IOREG:
        return IOREG_TEXT
    raise AssertionError(args)


def failing_runner(args):
    return None


def v1_machine() -> dict:
    return {"schema_version": "machine_environment.v1", "machine_id": "0123456789abcdef", "execution_backend": "LOCAL",
            "operating_system": "Darwin", "os_version": "25.3.0", "cpu_model": "arm", "cpu_count": 8,
            "ram_bytes": 17179869184, "python_version": "3.11.15"}


def manifest_body(machine: dict, version: str) -> dict:
    artifact = {"artifact_id": "a", "role": "r", "uri": "file:///fixture/a", "sha256": "a" * 64}
    return {"schema_version": version, "run_id": "run", "created_at": "2026-10-01T12:00:00Z",
            "git_repositories": [{"repository": "gwas-agentic-ai", "commit": "abc", "dirty": False}],
            "inputs": [artifact], "config_artifact": artifact, "machine": machine}


def test_darwin_probes_record_hardware_chip_and_os_product_version():
    machine = collect_machine_environment(runtime=RUNTIME, runner=darwin_runner, system="Darwin")
    assert (machine.hardware_model, machine.chip, machine.ram_bytes) == ("Mac14,3", "Apple M2", 17179869184)
    assert (machine.cpu_cores_physical, machine.cpu_cores_logical) == (8, 8)
    assert (machine.cpu_cores_performance, machine.cpu_cores_efficiency) == (4, 4)
    assert (machine.os_name, machine.os_version, machine.os_build) == ("macOS", "26.3", "25D125")
    assert machine.kernel.startswith("Darwin ") and machine.unavailable_fields == []
    assert machine.machine_id_source == "IOPlatformUUID" and UUID not in machine.model_dump_json()
    assert machine.ollama_server_version == "0.18.3"
    assert machine.ollama_placement[0].size_vram_bytes == 7_000_000_000
    assert machine.ollama_placement[0].context_length == 4096


def test_failed_probes_are_recorded_as_unavailable_not_guessed():
    machine = collect_machine_environment(runner=failing_runner, system="Darwin")
    assert machine.hardware_model is None and machine.chip is None and machine.ram_bytes is None
    assert machine.os_version is None and machine.os_build is None and machine.os_name == "Darwin"
    assert {"hardware_model", "chip", "ram_bytes", "os_version", "os_build"} <= set(machine.unavailable_fields)
    assert machine.machine_id_source == "hostname"
    assert machine.ollama_server_version is None and machine.ollama_placement == []


def test_non_numeric_sysctl_values_are_not_coerced():
    def runner(args):
        return "unknown\n" if args[0] == SYSCTL and args[2] == "hw.memsize" else darwin_runner(args)

    machine = collect_machine_environment(runner=runner, system="Darwin")
    assert machine.ram_bytes is None and "ram_bytes" in machine.unavailable_fields


def test_probe_parsers():
    assert parse_sw_vers(SW_VERS_TEXT) == {"ProductName": "macOS", "ProductVersion": "26.3", "BuildVersion": "25D125"}
    assert parse_platform_uuid(IOREG_TEXT) == UUID and parse_platform_uuid("no uuid") is None


def test_machine_id_must_be_a_full_sha256():
    machine = collect_machine_environment(runner=darwin_runner, system="Darwin").model_dump(mode="python")
    with pytest.raises(ValidationError):
        MachineEnvironmentV2.model_validate({**machine, "machine_id_sha256": "0123456789abcdef"})


def test_v1_manifests_still_load_as_v1():
    manifest = parse_run_manifest(json.dumps(manifest_body(v1_machine(), "run_manifest.v1")))
    assert isinstance(manifest, RunManifestV1) and manifest.machine.cpu_model == "arm"


def test_v2_manifest_round_trips_and_rejects_a_v1_machine():
    machine = collect_machine_environment(runtime=RUNTIME, runner=darwin_runner, system="Darwin")
    body = manifest_body(machine.model_dump(mode="json"), "run_manifest.v2")
    manifest = parse_run_manifest(json.dumps(body))
    assert isinstance(manifest, RunManifestV2) and manifest.machine == machine
    with pytest.raises(ValidationError):
        parse_run_manifest(json.dumps(manifest_body(v1_machine(), "run_manifest.v2")))


@pytest.mark.parametrize("version", ["run_manifest.v3", None, 2])
def test_unknown_manifest_versions_fail_closed(version):
    with pytest.raises(UnknownRunManifestVersionError):
        parse_run_manifest(json.dumps(manifest_body(v1_machine(), version)))
