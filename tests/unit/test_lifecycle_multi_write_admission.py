"""Each authorised prepare write is bound to its path and contents.

The Olha extract prepares a binary and an archive. An earlier write must not
cause a later, different, authorised write to be refused. A write that is
absent from the authorisation, or that reuses a path with different bytes,
stays refused.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from atestframework.admit.gates import (
    AdmissionError,
    verify_lifecycle_objective_authorisation,
)
from atestframework.amiga_dos_oracle import (
    OLHA_ARCHIVE_PATH,
    OLHA_BINARY_PATH,
    OLHA_COMMAND_ABSOLUTE,
    OLHA_EXPECTED_BYTES,
)
from atestframework.lifecycle.application_lifecycle import (
    seal_lifecycle_objective_authorisation,
)
from atestframework.model.load import load_test_file
from tools.provision_amigaos31_disposable_target import (
    OLHA_0404_EXTRACT_OBJECTIVE,
    objective_grant_scope,
)

REPO = Path(__file__).resolve().parents[2]
SPEC = (
    REPO
    / "examples"
    / "amigaos31-independent-consumer"
    / "specs"
    / "olha_0404_extract.json"
)
RECORD = (
    REPO
    / "docs"
    / "discovery"
    / "fixtures"
    / "olha-0404-extract"
    / "sessions.json"
)

_BINARY = {"path": "RAM:fixture/binary", "data_hex": "00ff"}
_ARCHIVE = {"path": "RAM:fixture/archive", "data_hex": "0102"}


def _seal(prepare):
    return seal_lifecycle_objective_authorisation(
        objective_id="OLHA_0404_EXTRACT",
        target_id="offline-admission",
        session_id="offline-session",
        test_id="admission.multi-write",
        permitted_prepare=[{"op": "write", "args": item} for item in prepare],
        permitted_execute=[
            {"op": "observe_application_lifecycle", "args": {"command": "C:Echo"}}
        ],
        fictional=True,
    )


def test_each_authorised_write_matches_its_own_path_and_contents():
    auth = _seal([_BINARY, _ARCHIVE])
    assert auth.permits("write", _BINARY, stage="prepare") is True
    assert auth.permits("write", _ARCHIVE, stage="prepare") is True


def test_reused_path_with_other_contents_is_refused():
    auth = _seal([_BINARY, _ARCHIVE])
    swapped = {"path": _BINARY["path"], "data_hex": _ARCHIVE["data_hex"]}
    assert auth.permits("write", swapped, stage="prepare") is False


def test_unknown_path_and_wrong_stage_are_refused():
    auth = _seal([_BINARY, _ARCHIVE])
    foreign = {"path": "RAM:fixture/other", "data_hex": _BINARY["data_hex"]}
    assert auth.permits("write", foreign, stage="prepare") is False
    assert auth.permits("write", _ARCHIVE, stage="execute") is False
    extra = {**_ARCHIVE, "mode": "secret"}
    assert auth.permits("write", extra, stage="prepare") is False


def test_a_write_left_out_of_the_authorisation_is_refused():
    auth = _seal([_BINARY])
    assert auth.permits("write", _ARCHIVE, stage="prepare") is False


def test_olha_objective_grants_only_the_extract_command():
    _caps, ops, commands = objective_grant_scope(OLHA_0404_EXTRACT_OBJECTIVE)
    assert commands == (OLHA_COMMAND_ABSOLUTE,)
    assert ops == ("observe_application_lifecycle",)
    assert "qualify_execution_environment" not in ops


def test_olha_spec_admits_both_files_and_refuses_a_changed_archive():
    defn = load_test_file(SPEC)
    writes = [op for op in defn.prepare if op.op == "write"]
    assert [op.args["path"] for op in writes] == [OLHA_BINARY_PATH, OLHA_ARCHIVE_PATH]
    auth = seal_lifecycle_objective_authorisation(
        objective_id=OLHA_0404_EXTRACT_OBJECTIVE,
        target_id="offline-admission",
        session_id="offline-session",
        test_id=defn.id,
        permitted_prepare=[{"op": op.op, "args": dict(op.args)} for op in defn.prepare],
        permitted_execute=[
            {"op": op.op, "args": dict(op.args)} for op in defn.execute
        ],
        permitted_cleanup=[
            {"op": op.op, "args": dict(op.args)} for op in defn.cleanup
        ],
        fictional=True,
    )

    class _Adapter:
        application_lifecycle_contract = True

    verify_lifecycle_objective_authorisation(
        defn,
        adapter=_Adapter(),
        authorisation=auth,
        target_id="offline-admission",
        caps_fictional=True,
    )
    for op in writes:
        ok = auth.permits(op.op, dict(op.args), stage="prepare")
        assert ok, op.args["path"]

    archive = dict(writes[1].args)
    archive["data_hex"] = ("0" if archive["data_hex"][:1] != "0" else "1") + archive[
        "data_hex"
    ][1:]
    assert auth.permits("write", archive, stage="prepare") is False
    with pytest.raises(AdmissionError, match="not permitted"):
        verify_lifecycle_objective_authorisation(
            _with_archive(defn, archive["data_hex"]),
            adapter=_Adapter(),
            authorisation=auth,
            target_id="offline-admission",
            caps_fictional=True,
        )


def test_recorded_olha_extract_keeps_bytes_and_reclamation_apart():
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    extract = record["extract"]
    refusal = record["admission_refusal"]
    assert hashlib.sha256(OLHA_EXPECTED_BYTES).hexdigest() == record["payload_sha256"]
    assert extract["destination_sha256"] == record["payload_sha256"]
    assert extract["assertions"] == "passed"
    assert extract["return_code_capture"] == "if_warn"
    assert extract["if_warn"] is False
    assert extract["recorded_classification"] == 0
    assert extract["functional"] == "FAIL"
    assert extract["cleanup"] == "CLEANUP_FAILED"
    assert extract["tainted"] is True
    assert extract["cleanup_recovered_bytes"] == 111592
    assert extract["final_free_bytes"] - extract["execute_free_bytes"] == 111592
    assert extract["reclamation_shortfall_bytes"] == 17848
    assert extract["baseline_free_bytes"] - extract["final_free_bytes"] == 17848
    assert (
        extract["baseline_free_bytes"]
        - extract["execute_free_bytes"]
        - extract["cleanup_recovered_bytes"]
        == 17848
    )
    assert refusal["functional"] == "NOT_EXECUTED"
    assert refusal["infrastructure"] == "PREREQUISITE_BLOCKED"
    assert refusal["tainted"] is False
    assert refusal["refused_path"] == OLHA_ARCHIVE_PATH
    assert refusal["session_id"] != extract["session_id"]


def _with_archive(defn, data_hex: str):
    """Return a definition whose archive write carries different bytes."""
    from atestframework.model.types import Operation, TestDefinition

    prepare = []
    replaced = False
    for op in defn.prepare:
        args = dict(op.args)
        if op.op == "write" and args.get("path") == OLHA_ARCHIVE_PATH:
            args["data_hex"] = data_hex
            replaced = True
        prepare.append(Operation(op=op.op, args=args))
    assert replaced
    return TestDefinition(
        id=defn.id,
        description=defn.description,
        environment=defn.environment,
        required_capabilities=defn.required_capabilities,
        resources=defn.resources,
        safety=defn.safety,
        prepare=tuple(prepare),
        execute=defn.execute,
        assertions=defn.assertions,
        evidence=defn.evidence,
        cleanup=defn.cleanup,
        cleanup_verify=defn.cleanup_verify,
    )
