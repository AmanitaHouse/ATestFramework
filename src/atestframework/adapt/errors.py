"""Adapter-independent failure classifications for the lifecycle engine."""

from __future__ import annotations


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
