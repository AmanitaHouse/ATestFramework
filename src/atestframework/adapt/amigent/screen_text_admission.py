"""Argument-gated admission for defaults-only ``amiga_screen_text``.

Exact-argument binding for the single-operation session contract. Filters,
region bounds, type substitutes and unexpected keys are refused before any
target transmission.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

ADMITTED_SCREEN_TEXT_TOOL = "amiga_screen_text"

# Canonical permitted arguments excluding the machine selector (bound separately).
# Matches candidate runtime defaults: find/window empty; hidden False; region zeros.
ADMITTED_SCREEN_TEXT_ARGUMENTS: dict[str, Any] = {
    "find": "",
    "window": "",
    "hidden": False,
    "x": 0,
    "y": 0,
    "width": 0,
    "height": 0,
}

_STRING_KEYS = frozenset({"find", "window"})
_INT_KEYS = frozenset({"x", "y", "width", "height"})
_BOOL_KEYS = frozenset({"hidden"})


@dataclass(frozen=True)
class ScreenTextAdmissionDecision:
    admitted: bool
    reason: str
    normalised_arguments: dict[str, Any] | None = None

    def to_dict(self) -> dict:
        return {
            "admitted": self.admitted,
            "reason": self.reason,
            "normalised_arguments": self.normalised_arguments,
        }


def _as_strict_bool(value: Any) -> bool | None:
    if type(value) is bool:  # noqa: E721
        return value
    return None


def _as_strict_int(value: Any) -> int | None:
    # Reject bool (subclass of int) and non-int numerics.
    if type(value) is int:  # noqa: E721
        return value
    return None


def _as_strict_str(value: Any) -> str | None:
    if type(value) is str:  # noqa: E721
        return value
    return None


def assess_amiga_screen_text_arguments(
    arguments: Mapping[str, Any] | None,
    *,
    require_machine: str | None = None,
) -> ScreenTextAdmissionDecision:
    """Admit only the frozen default filter set (or omitted keys → defaults).

    When ``require_machine`` is set, ``machine`` must match exactly.
    Extra keys are refused (no silent argument substitution).
    """
    args = dict(arguments or {})
    allowed_keys = set(ADMITTED_SCREEN_TEXT_ARGUMENTS) | {"machine"}
    extra = sorted(set(args) - allowed_keys)
    if extra:
        return ScreenTextAdmissionDecision(
            admitted=False,
            reason=f"amiga_screen_text refuses unexpected arguments: {extra}",
        )

    normalised: dict[str, Any] = dict(ADMITTED_SCREEN_TEXT_ARGUMENTS)

    for key in _STRING_KEYS:
        if key not in args:
            continue
        value = _as_strict_str(args.get(key))
        if value is None:
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason=f"amiga_screen_text {key} must be a string when supplied",
            )
        if value != "":
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason=(
                    f"amiga_screen_text admits only {key}='' (defaults-only); "
                    f"got {value!r}"
                ),
            )
        normalised[key] = ""

    for key in _BOOL_KEYS:
        if key not in args:
            continue
        value = _as_strict_bool(args.get(key))
        if value is None:
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason=(
                    f"amiga_screen_text {key} must be a Boolean when supplied "
                    "(strict; refuses 0/1 and strings)"
                ),
            )
        if value is not False:
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason="amiga_screen_text admits only hidden=False (refused before transmission)",
            )
        normalised[key] = False

    for key in _INT_KEYS:
        if key not in args:
            continue
        value = _as_strict_int(args.get(key))
        if value is None:
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason=(
                    f"amiga_screen_text {key} must be an integer when supplied "
                    "(strict; refuses bool/float/string)"
                ),
            )
        if value != 0:
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason=(
                    f"amiga_screen_text admits only {key}=0 (defaults-only region); "
                    f"got {value!r}"
                ),
            )
        normalised[key] = 0

    machine = args.get("machine")
    if require_machine is not None:
        if type(machine) is not str or not machine.strip():  # noqa: E721
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason="amiga_screen_text requires explicit non-empty machine selector",
            )
        if machine != require_machine:
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason=(
                    f"amiga_screen_text machine {machine!r} does not match bound "
                    f"selector {require_machine!r}"
                ),
            )
    elif "machine" in args:
        if type(machine) is not str or not machine.strip():  # noqa: E721
            return ScreenTextAdmissionDecision(
                admitted=False,
                reason=(
                    "amiga_screen_text machine must be a non-empty string when supplied"
                ),
            )

    if machine is not None:
        normalised["machine"] = machine

    return ScreenTextAdmissionDecision(
        admitted=True,
        reason="admitted defaults-only amiga_screen_text (front-screen TEXT capture)",
        normalised_arguments=normalised,
    )


def canonical_screen_text_contract_arguments() -> dict[str, Any]:
    """Exact contract arguments (without machine) for authorisation digests."""
    return dict(ADMITTED_SCREEN_TEXT_ARGUMENTS)


def assert_exact_screen_text_contract_arguments(
    arguments: Mapping[str, Any] | None,
    *,
    label: str = "amiga_screen_text contract",
) -> dict[str, Any]:
    """Strict exact defaults for authorisation and approval boundaries.

    Refuses omitted keys, extras, and non-strict type substitutes.
    """
    if not isinstance(arguments, Mapping):
        raise PermissionError(f"{label} arguments must be a mapping")
    expected = canonical_screen_text_contract_arguments()
    supplied = dict(arguments)
    if set(supplied) != set(expected):
        raise PermissionError(
            f"{label} requires exact argument keys {sorted(expected)}; "
            f"got {sorted(supplied)}"
        )
    for key in _STRING_KEYS:
        if type(supplied.get(key)) is not str or supplied.get(key) != "":  # noqa: E721
            raise PermissionError(
                f"{label} requires exact {key}='' (strict string); "
                f"got {supplied.get(key)!r}"
            )
    if type(supplied.get("hidden")) is not bool:  # noqa: E721
        raise PermissionError(
            f"{label} hidden must be Boolean False (strict); "
            f"got {supplied.get('hidden')!r}"
        )
    if supplied.get("hidden") is not False:
        raise PermissionError(f"{label} requires hidden=False (strict Boolean)")
    for key in _INT_KEYS:
        if type(supplied.get(key)) is not int:  # noqa: E721
            raise PermissionError(
                f"{label} {key} must be integer 0 (strict; refuses bool); "
                f"got {supplied.get(key)!r}"
            )
        if supplied.get(key) != 0:
            raise PermissionError(f"{label} requires {key}=0")
    if supplied != expected:
        raise PermissionError(
            f"{label} requires exact arguments {expected!r}; got {supplied!r}"
        )
    return dict(expected)
