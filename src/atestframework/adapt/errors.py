"""Adapter-independent failure classifications for the lifecycle engine."""

from __future__ import annotations

from typing import Any


class AdapterError(Exception):
    """Base class for target-adapter failures."""


class CommunicationsError(AdapterError):
    """Transport / communications loss at a lifecycle boundary."""


class ResourceBreach(AdapterError):
    """Runtime resource budget breached (provisional / simulated or reported)."""


class BaselineError(AdapterError):
    """Initial-state capture failed."""


class CleanupError(AdapterError):
    """Cleanup operation failed while the target remained reachable."""


class ClassifiedLifecycleError(AdapterError):
    """Lifecycle failure carrying a shared FailureClassification (public detail only).

    The runner applies ``classification.infrastructure``, cleanup/functional
    verdicts and durable disposition when ``refuse_further_ordinary_ops`` is set.
    Ordinary exception text must remain a safe public category message.
    """

    def __init__(self, message: str, *, classification: Any) -> None:
        super().__init__(message)
        self.classification = classification
