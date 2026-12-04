"""Argument-gated admission for non-recursive ``amiga_list`` on ``RAM:``.

Exact-argument binding for the single-operation session contract. Alternative
paths, recursive listing and argument substitution are refused before any
target transmission.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

ADMITTED_LIST_TOOL = "amiga_list"
ADMITTED_LIST_PATH = "RAM:"
ADMITTED_LIST_RECURSIVE = False

# Canonical permitted arguments excluding the machine selector (bound separately).
ADMITTED_LIST_PATH_ARGUMENTS: dict[str, Any] = {
    "path": ADMITTED_LIST_PATH,
    "recursive": ADMITTED_LIST_RECURSIVE,
}


@dataclass(frozen=True)
class ListAdmissionDecision:
    admitted: bool
    reason: str
    normalised_arguments: dict[str, Any] | None = None

    def to_dict(self) -> dict:
        return {
            "admitted": self.admitted,
            "reason": self.reason,
            "normalised_arguments": self.normalised_arguments,
        }


def _as_bool(value: Any) -> bool | None:
    if type(value) is bool:  # noqa: E721
        return value
    return None


def assess_amiga_list_arguments(
    arguments: Mapping[str, Any] | None,
    *,
    require_machine: str | None = None,
) -> ListAdmissionDecision:
    """Admit only ``path='RAM:'`` and ``recursive=False`` (or omitted → False).

    When ``require_machine`` is set, ``machine`` must match exactly.
    Extra keys are refused (no silent argument substitution).
    """
    args = dict(arguments or {})
    allowed_keys = {"path", "recursive", "machine"}
    extra = sorted(set(args) - allowed_keys)
    if extra:
        return ListAdmissionDecision(
            admitted=False,
            reason=f"amiga_list refuses unexpected arguments: {extra}",
        )

    path = args.get("path")
    if path != ADMITTED_LIST_PATH:
        return ListAdmissionDecision(
            admitted=False,
            reason=(
                f"amiga_list admits only path={ADMITTED_LIST_PATH!r}; "
                f"got {path!r}"
            ),
        )

    if "recursive" in args:
        recursive = _as_bool(args.get("recursive"))
        if recursive is None:
            return ListAdmissionDecision(
                admitted=False,
                reason="amiga_list recursive must be a Boolean when supplied",
            )
        if recursive is not False:
            return ListAdmissionDecision(
                admitted=False,
                reason="amiga_list admits only recursive=False (refused before transmission)",
            )
    else:
        recursive = False

    machine = args.get("machine")
    if require_machine is not None:
        if type(machine) is not str or not machine.strip():  # noqa: E721
            return ListAdmissionDecision(
                admitted=False,
                reason="amiga_list requires explicit non-empty machine selector",
            )
        if machine != require_machine:
            return ListAdmissionDecision(
                admitted=False,
                reason=(
                    f"amiga_list machine {machine!r} does not match bound "
                    f"selector {require_machine!r}"
                ),
            )
    elif "machine" in args:
        if type(machine) is not str or not machine.strip():  # noqa: E721
            return ListAdmissionDecision(
                admitted=False,
                reason="amiga_list machine must be a non-empty string when supplied",
            )

    normalised: dict[str, Any] = {
        "path": ADMITTED_LIST_PATH,
        "recursive": False,
    }
    if machine is not None:
        normalised["machine"] = machine

    return ListAdmissionDecision(
        admitted=True,
        reason="admitted non-recursive amiga_list on RAM:",
        normalised_arguments=normalised,
    )


def canonical_list_contract_arguments() -> dict[str, Any]:
    """Exact contract arguments (without machine) for authorisation digests."""
    return dict(ADMITTED_LIST_PATH_ARGUMENTS)


def assert_list_contract_arguments(arguments: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate contract-bound path/recursive (machine optional here)."""
    decision = assess_amiga_list_arguments(arguments, require_machine=None)
    if not decision.admitted or decision.normalised_arguments is None:
        raise PermissionError(decision.reason)
    # Contract stores path/recursive only; strip machine if present.
    return {
        "path": decision.normalised_arguments["path"],
        "recursive": decision.normalised_arguments["recursive"],
    }


def assert_exact_list_contract_arguments(
    arguments: Mapping[str, Any] | None,
    *,
    label: str = "amiga_list contract",
) -> dict[str, Any]:
    """Strict exact ``path``/``recursive`` for authorisation and approval boundaries.

    Refuses omitted keys, extras, and non-Boolean substitutes for ``False``
    (including ``0``, ``0.0``, ``None`` and strings).
    """
    if not isinstance(arguments, Mapping):
        raise PermissionError(f"{label} arguments must be a mapping")
    expected = canonical_list_contract_arguments()
    supplied = dict(arguments)
    if set(supplied) != set(expected):
        raise PermissionError(
            f"{label} requires exact argument keys {sorted(expected)}; "
            f"got {sorted(supplied)}"
        )
    if type(supplied.get("path")) is not str or supplied.get("path") != expected["path"]:  # noqa: E721
        raise PermissionError(
            f"{label} requires exact path={expected['path']!r}; "
            f"got {supplied.get('path')!r}"
        )
    if type(supplied.get("recursive")) is not bool:  # noqa: E721
        raise PermissionError(
            f"{label} recursive must be Boolean False (strict); "
            f"got {supplied.get('recursive')!r}"
        )
    if supplied.get("recursive") is not False:
        raise PermissionError(
            f"{label} requires recursive=False (strict Boolean)"
        )
    if supplied != expected:
        raise PermissionError(
            f"{label} requires exact arguments {expected!r}; got {supplied!r}"
        )
    return dict(expected)
