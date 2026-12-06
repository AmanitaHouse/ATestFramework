"""Managed emulator session lifecycle with mandatory, verified teardown."""

from atestframework.session._platform import ProcessIdentity, process_identity
from atestframework.session.managed import (
    SESSION_RECORD_ENV,
    BoundProcess,
    Endpoint,
    ManagedSession,
    SessionCancelled,
    SessionError,
    SessionLaunchError,
    SessionRefused,
    SessionSpec,
    SessionTeardownError,
    TeardownReport,
    close_verified_process,
    load_session_records,
    reap_orphaned_sessions,
    require_managed_session,
)

__all__ = [
    "SESSION_RECORD_ENV",
    "BoundProcess",
    "Endpoint",
    "ManagedSession",
    "ProcessIdentity",
    "SessionCancelled",
    "SessionError",
    "SessionLaunchError",
    "SessionRefused",
    "SessionSpec",
    "SessionTeardownError",
    "TeardownReport",
    "close_verified_process",
    "load_session_records",
    "process_identity",
    "reap_orphaned_sessions",
    "require_managed_session",
]
