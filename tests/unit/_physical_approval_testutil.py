"""Tests-only helpers for planting approval shapes.

Not part of the production admission surface. Production explicitly refuses
``unit_test_nominal_only`` records. Real physical execution requires durable
real issuance (``simulated_issuance=False``), not a Boolean freeze toggle.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from atestframework.adapt.amigent.physical_authorisation import (
    IssuedSessionApproval,
    SessionAuthorisation,
    approval_path,
    requires_issued_approval,
    validate_authorisation_id,
    validate_session_id_for_claim,
)


def plant_nominal_test_approval_record(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
) -> IssuedSessionApproval:
    """Plant a durable approval marked ``unit_test_nominal_only`` (tests only).

    Production admission and claim paths must refuse these records.
    """
    if not requires_issued_approval(authorisation):
        raise PermissionError(
            "nominal test approval plant requires non-fictional physical shape"
        )
    validate_authorisation_id(authorisation.authorisation_id)
    validate_session_id_for_claim(authorisation.session_id)
    root = Path(authoritative_root).resolve()
    interpreter = str(Path(runtime_interpreter).expanduser().absolute())
    xdg = str(Path(dedicated_xdg_config_home).resolve())
    path = approval_path(root, authorisation.authorisation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = IssuedSessionApproval(
        authorisation_id=authorisation.authorisation_id,
        session_id=authorisation.session_id,
        contract_digest=authorisation.contract_digest(),
        framework_target_id=authorisation.framework_target_id,
        contact_mode=authorisation.contact_mode,
        fictional=authorisation.fictional,
        path_verification=authorisation.path_verification,
        runtime_interpreter=interpreter,
        dedicated_xdg_config_home=xdg,
        runtime_identity_digest=authorisation.runtime_identity_digest,
        simulated_issuance=False,
        issued_at=datetime.now(timezone.utc).isoformat(),
        status="issued",
        unit_test_nominal_only=True,
    )
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as e:
        raise PermissionError(
            f"authorisation {authorisation.authorisation_id!r} already issued"
        ) from e
    try:
        os.write(fd, (json.dumps(record.to_dict(), sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    return record
