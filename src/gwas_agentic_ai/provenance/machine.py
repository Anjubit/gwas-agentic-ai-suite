"""Machine identity for run provenance (`MachineEnvironmentV2`).

Probes are read-only, fixed-executable subprocesses with a timeout. A probe that fails leaves its field None and
names it in `unavailable_fields`; nothing is guessed. The machine ID is a SHA256, never the raw identifier.
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import subprocess
import sys
from collections.abc import Callable, Mapping
from typing import Any

from gwas_agentic_ai.contracts.provenance import MachineEnvironmentV2, OllamaPlacementV1

SYSCTL = "/usr/sbin/sysctl"
SW_VERS = "/usr/bin/sw_vers"
IOREG = "/usr/sbin/ioreg"
PROBE_TIMEOUT_SECONDS = 5
SYSCTL_KEYS = {
    "hardware_model": "hw.model",
    "chip": "machdep.cpu.brand_string",
    "ram_bytes": "hw.memsize",
    "cpu_cores_physical": "hw.physicalcpu",
    "cpu_cores_logical": "hw.logicalcpu",
    "cpu_cores_performance": "hw.perflevel0.physicalcpu",
    "cpu_cores_efficiency": "hw.perflevel1.physicalcpu",
}
INT_FIELDS = {"ram_bytes", "cpu_cores_physical", "cpu_cores_logical", "cpu_cores_performance", "cpu_cores_efficiency"}
Runner = Callable[[list[str]], "str | None"]


def run_probe(args: list[str]) -> str | None:
    """Run one fixed read-only probe; None on any failure (missing tool, non-zero exit, timeout)."""
    try:
        completed = subprocess.run(args, capture_output=True, text=True, timeout=PROBE_TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return completed.stdout if completed.returncode == 0 else None


def parse_sw_vers(text: str | None) -> dict[str, str]:
    """`sw_vers` output ('ProductName:\\tmacOS' lines) -> {ProductName, ProductVersion, BuildVersion}."""
    result = {}
    for line in (text or "").splitlines():
        key, sep, value = line.partition(":")
        if sep and value.strip():
            result[key.strip()] = value.strip()
    return result


def parse_platform_uuid(text: str | None) -> str | None:
    match = re.search(r'"IOPlatformUUID"\s*=\s*"([0-9A-Fa-f-]{36})"', text or "")
    return match.group(1) if match else None


def placement_from_runtime(runtime: Mapping[str, Any] | None) -> tuple[str | None, list[OllamaPlacementV1]]:
    if not runtime:
        return None, []
    placement = [
        OllamaPlacementV1(name=str(item["name"]), digest=item.get("digest"), size_bytes=item.get("size"),
                          size_vram_bytes=item.get("size_vram"), context_length=item.get("context_length"),
                          expires_at=None if item.get("expires_at") is None else str(item["expires_at"]))
        for item in runtime.get("ollama_placement") or [] if item.get("name")
    ]
    version = runtime.get("ollama_server_version")
    return (str(version) if version else None), placement


def collect_machine_environment(*, runtime: Mapping[str, Any] | None = None, runner: Runner = run_probe,
                                system: str | None = None) -> MachineEnvironmentV2:
    """Collect the current machine's identity; `runtime` is a provider's `runtime_info()` (Ollama), if any."""
    system = system or platform.system() or "unknown"
    values: dict[str, Any] = {}
    unavailable: list[str] = []
    darwin = system == "Darwin"
    for field, key in SYSCTL_KEYS.items():
        raw = runner([SYSCTL, "-n", key]) if darwin else None
        value = raw.strip() if raw else ""
        if value and field in INT_FIELDS:
            values[field] = int(value) if value.isdigit() and int(value) > 0 else None
        else:
            values[field] = value or None
        if values[field] is None:
            unavailable.append(field)
    if values["cpu_cores_logical"] is None and os.cpu_count():
        values["cpu_cores_logical"] = os.cpu_count()
        unavailable.remove("cpu_cores_logical")

    versions = parse_sw_vers(runner([SW_VERS])) if darwin else {}
    os_name = versions.get("ProductName") or system
    os_version = versions.get("ProductVersion") or (None if darwin else platform.version() or None)
    os_build = versions.get("BuildVersion")
    for field, value in (("os_version", os_version), ("os_build", os_build)):
        if value is None:
            unavailable.append(field)

    uuid = parse_platform_uuid(runner([IOREG, "-rd1", "-c", "IOPlatformExpertDevice"])) if darwin else None
    identity, source = (uuid, "IOPlatformUUID") if uuid else (platform.node() or "unknown", "hostname")
    server_version, placement = placement_from_runtime(runtime)
    return MachineEnvironmentV2(
        machine_id_sha256=hashlib.sha256(identity.encode("utf-8")).hexdigest(), machine_id_source=source,
        execution_backend="LOCAL", cpu_architecture=platform.machine() or "unknown",
        os_name=os_name, os_version=os_version, os_build=os_build,
        kernel=f"{system} {platform.release()}".strip(), python_version=sys.version.split()[0],
        python_implementation=platform.python_implementation(),
        ollama_server_version=server_version, ollama_placement=placement, unavailable_fields=unavailable, **values,
    )
