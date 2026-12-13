from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


ALLOWED_ENVIRONMENTS = frozenset({
    "cli_without_workbench",
    "workbench",
    "installed_application",
})

ALLOWED_WRITE_SCOPES = frozenset({
    "none",
    "ram_volatile",
})

# Physical EXEC-style ops remain blocked while AmiGent Area C is incomplete.
BLOCKED_PHYSICAL_OPS = frozenset({
    "exec",
    "amiga_exec",
    "physical_exec",
})

KNOWN_OPS = frozenset({
    "mkdir",
    "rmdir",
    "write",
    "echo",
    "noop",
    "consume_memory",
    "observe_directory_listing",
    "observe_amiga_dos_command",
    "observe_amiga_dos_regression",
    "observe_apolloos_native_coverage",
    "observe_confined_shell_app",
    "observe_application_lifecycle",
    "diagnose_reclamation",
    "qualify_execution_environment",
    "diagnose_shell_return_code",
})

# Read-only structured observation ops (never mutate target scratch).
OBSERVATION_OPS = frozenset({
    "observe_directory_listing",
})

# Confined behavioural ops (may use owned RAM: staging under ram_volatile).
BEHAVIOURAL_OPS = frozenset({
    "observe_amiga_dos_command",
    "observe_amiga_dos_regression",
    "observe_apolloos_native_coverage",
    "observe_confined_shell_app",
})

# Stateful application-lifecycle ops (generic contract; not micro-app locked).
LIFECYCLE_OPS = frozenset({
    "observe_application_lifecycle",
})

# Reclamation diagnostics: instrumented disposable workload, never acceptance.
DIAGNOSTIC_OPS = frozenset({
    "diagnose_reclamation",
    "qualify_execution_environment",
    "diagnose_shell_return_code",
})

KNOWN_ASSERTIONS = frozenset({
    "output_equals",
    "output_contains",
    "return_code_equals",
    "path_absent",
    "path_present",
    "always_pass",
    "always_fail",
    "observation_entry_count_equals",
    "observation_empty_directory_equals",
    "observation_path_equals",
    "observation_recursive_equals",
    "avail_memory_table_valid",
    "file_bytes_equals",
})

KNOWN_EVIDENCE = frozenset({
    "stdout",
    "baseline",
    "paths",
    "directory_listing_observation",
    "application_lifecycle",
})

KNOWN_CLEANUP_VERIFY = frozenset({
    "path_absent",
    "memory_restored",
})


@dataclass(frozen=True)
class ResourceRequirements:
    min_free_bytes: int = 0
    max_scratch_bytes: int = 0


@dataclass(frozen=True)
class SafetyConstraints:
    write_scope: str = "none"
    allow_unclassified_writes: bool = False


@dataclass(frozen=True)
class Operation:
    op: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AssertionSpec:
    kind: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EvidenceReq:
    kind: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CleanupVerifySpec:
    kind: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TestDefinition:
    id: str
    description: str
    environment: str
    required_capabilities: tuple[str, ...]
    resources: ResourceRequirements
    safety: SafetyConstraints
    prepare: tuple[Operation, ...]
    execute: tuple[Operation, ...]
    assertions: tuple[AssertionSpec, ...]
    evidence: tuple[EvidenceReq, ...]
    cleanup: tuple[Operation, ...]
    cleanup_verify: tuple[CleanupVerifySpec, ...]
