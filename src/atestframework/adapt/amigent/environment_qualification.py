"""Execution environment qualification diagnostics (AmigaOS 3.1 disposable).

``qualify_execution_environment`` runs one pre-registered plan of sequences in
a single run on a registered disposable target:

- ``A``: open Workbench's Execute Command requester, then cancel it;
- ``B``: the requester running the admitted read-only command ``C:Avail >NIL:``;
- ``I:<shell>``: one separately recorded initialisation Shell cycle;
- ``C:<shell>:<n>``: ``n`` Shell cycles of the existing route (requester,
  admitted Shell-opening command, ``C:Avail``, ``EndShell``);
- ``R``: one Shell cycle running exactly ``C:Resident`` (no arguments).

Every command text is fixed here. Nothing else may be typed into the requester
or the Shell; ``EXEC`` is never used. Results are diagnostic only and never an
acceptance verdict, and stability never establishes legitimacy.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Mapping, Sequence

from atestframework.qualification_plans import (
    PLANS,
    REQUESTER_DIAGNOSTIC_COMMAND,
    RESIDENT_COMMAND,
    SHELL_OPEN_COMMANDS,
    SHELL_WORKLOAD_COMMAND,
    STABILITY_CYCLES,
    plan_commands,
)

QUALIFICATION_OP = "qualify_execution_environment"
QUALIFICATION_CAPABILITY = "diag.environment_qualification"
QUALIFICATION_SCHEMA = "atestframework.environment_qualification.v1"

REQUESTER_MENU_PATH = "Workbench/Execute command..."
STABILITY_TOLERANCE_BYTES = 64
# Halt further steps if free memory falls this far below the Stage 3 baseline.
MEMORY_SAFETY_MARGIN_BYTES = 1024 * 1024

REQUESTER_SETTLE_SECONDS = 0.8
REQUESTER_CLOSE_TIMEOUT = 5.0
OUTPUT_WINDOW_WAIT_SECONDS = 10.0


class QualificationHalt(Exception):
    def __init__(self, outcome: str, reason: str):
        super().__init__(reason)
        self.outcome = outcome
        self.reason = reason


@dataclass(frozen=True)
class PlanStep:
    kind: str  # "A", "B", "I", "C" or "R"
    shell: str = "newshell"
    cycles: int = 1

    @property
    def shell_open_command(self) -> str:
        return SHELL_OPEN_COMMANDS[self.shell]


def parse_plan(plan_id: str) -> tuple[PlanStep, ...]:
    if plan_id not in PLANS:
        raise ValueError(f"qualification plan {plan_id!r} is not pre-registered")
    steps: list[PlanStep] = []
    for token in PLANS[plan_id]:
        if token in {"A", "B", "R"}:
            steps.append(PlanStep(kind=token))
            continue
        parts = token.split(":")
        if (
            len(parts) == 2
            and parts[0] == "I"
            and parts[1] in SHELL_OPEN_COMMANDS
        ):
            steps.append(PlanStep(kind="I", shell=parts[1], cycles=1))
            continue
        if len(parts) != 3:
            raise ValueError(f"malformed plan step {token!r}")
        kind, shell, cycles = parts
        if (
            kind != "C"
            or shell not in SHELL_OPEN_COMMANDS
            or not cycles.isdigit()
            or int(cycles) != STABILITY_CYCLES
        ):
            raise ValueError(f"malformed plan step {token!r}")
        steps.append(PlanStep(kind="C", shell=shell, cycles=int(cycles)))
    return tuple(steps)


def require_admitted_plan(plan_id: Any, allowed_commands: Iterable[str]) -> tuple[PlanStep, ...]:
    if not isinstance(plan_id, str):
        raise ValueError("qualification plan must be a string")
    steps = parse_plan(plan_id)
    missing = sorted(set(plan_commands(plan_id)) - set(allowed_commands))
    if missing:
        raise ValueError(f"qualification plan {plan_id!r} needs ungranted commands {missing}")
    return steps


# ---------------------------------------------------------------------------
# Requester sequences
# ---------------------------------------------------------------------------


@dataclass
class RequesterUI:
    ui_tree: Callable[[], Any]
    menu_select: Callable[[str], Any]
    type_text: Callable[[str], Any]
    key: Callable[[str], Any]
    click: Callable[..., Any]
    screen_text: Callable[[], str]
    activate_workbench: Callable[[], Any] = lambda: None
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


REQUESTER_ADMITTED_KEYS = frozenset({"backspace", "return"})


def guarded_requester_ui(
    *,
    ui_tree: Callable[[], Any],
    menu_select: Callable[[str], Any],
    type_text: Callable[[str], Any],
    key: Callable[[str], Any],
    click: Callable[..., Any],
    screen_text: Callable[[], str],
    activate_workbench: Callable[[], Any] = lambda: None,
) -> RequesterUI:
    """A requester UI that refuses any menu, text, key or button outside A and B."""

    def admitted_menu(path: str) -> Any:
        if path != REQUESTER_MENU_PATH:
            raise QualificationHalt("ADMISSION_REFUSED", f"menu path {path!r} not admitted")
        return menu_select(path)

    def admitted_text(text: str) -> Any:
        if text != REQUESTER_DIAGNOSTIC_COMMAND:
            raise QualificationHalt("ADMISSION_REFUSED", f"requester text {text!r} not admitted")
        return type_text(text)

    def admitted_key(combo: str) -> Any:
        if combo not in REQUESTER_ADMITTED_KEYS:
            raise QualificationHalt("ADMISSION_REFUSED", f"key {combo!r} not admitted")
        return key(combo)

    def admitted_click(x: int, y: int, button: str = "left", double: bool = False) -> Any:
        if button != "left" or double:
            raise QualificationHalt("ADMISSION_REFUSED", "only single left clicks are admitted")
        return click(int(x), int(y), "left", False)

    return RequesterUI(
        ui_tree=ui_tree,
        menu_select=admitted_menu,
        type_text=admitted_text,
        key=admitted_key,
        click=admitted_click,
        screen_text=screen_text,
        activate_workbench=activate_workbench,
    )


@dataclass
class StepEvidence:
    step: str
    events: list[dict[str, Any]] = field(default_factory=list)
    outcome: str = "NOT_STARTED"
    reason: str = ""

    def note(self, event: str, **detail: Any) -> None:
        self.events.append({"event": event, **detail})


def _windows(tree: Any) -> list[dict[str, Any]]:
    return [w for w in tree or () if isinstance(w, dict) and w.get("kind") == "window"]


def _gadgets(tree: Any, window_id: Any) -> list[dict[str, Any]]:
    return [
        g
        for g in tree or ()
        if isinstance(g, dict) and g.get("kind") == "gadget" and g.get("window") == window_id
    ]


def _summary(window: Mapping[str, Any]) -> dict[str, Any]:
    return {k: window.get(k) for k in ("id", "title", "x", "y", "w", "h", "active")}


def _centre(entry: Mapping[str, Any]) -> tuple[int, int]:
    return (
        int(entry["x"]) + max(1, int(entry["w"]) // 2),
        int(entry["y"]) + max(1, int(entry["h"]) // 2),
    )


def _normalised_label(label: Any) -> str:
    return str(label or "").replace("_", "").strip().lower()


def _open_requester(ui: RequesterUI, ev: StepEvidence, mark: Callable[[str], None]) -> tuple[set, dict]:
    ui.activate_workbench()
    before = ui.ui_tree()
    before_ids = {w.get("id") for w in _windows(before)}
    ev.note("windows_before", windows=[_summary(w) for w in _windows(before)])
    ui.menu_select(REQUESTER_MENU_PATH)
    ev.note("menu_select", path=REQUESTER_MENU_PATH)
    ui.sleep(REQUESTER_SETTLE_SECONDS)
    after = ui.ui_tree()
    new = [w for w in _windows(after) if w.get("id") not in before_ids]
    ev.note(
        "requester_windows",
        new=[_summary(w) for w in new],
        gadgets=[
            {k: g.get(k) for k in ("id", "label", "type", "disabled", "x", "y", "w", "h")}
            for w in new
            for g in _gadgets(after, w.get("id"))
        ],
    )
    if len(new) != 1:
        raise QualificationHalt(
            "UNCERTAIN-HALT", f"requester window not uniquely identified ({len(new)} new windows)"
        )
    mark("requester_open")
    return before_ids, {"window": new[0], "tree": after}


def _wait_window_gone(ui: RequesterUI, window_id: Any, timeout: float) -> bool:
    deadline = ui.clock() + timeout
    while True:
        if window_id not in {w.get("id") for w in _windows(ui.ui_tree())}:
            return True
        if ui.clock() >= deadline:
            return False
        ui.sleep(0.25)


def run_requester_cancel(ui: RequesterUI, mark: Callable[[str], None]) -> StepEvidence:
    """Sequence A: open the requester and cancel it through its Cancel gadget."""
    ev = StepEvidence(step="A")
    try:
        _before_ids, opened = _open_requester(ui, ev, mark)
        window = opened["window"]
        cancels = [
            g
            for g in _gadgets(opened["tree"], window.get("id"))
            if _normalised_label(g.get("label")) == "cancel"
        ]
        if len(cancels) != 1:
            raise QualificationHalt(
                "UNCERTAIN-HALT",
                f"requester Cancel gadget not uniquely identified ({len(cancels)} found)",
            )
        x, y = _centre(cancels[0])
        ui.click(x, y, "left", False)
        ev.note("click_cancel", x=x, y=y, gadget=cancels[0].get("id"))
        if not _wait_window_gone(ui, window.get("id"), REQUESTER_CLOSE_TIMEOUT):
            raise QualificationHalt("UNCERTAIN-HALT", "requester still open after Cancel")
        ev.note("requester_closed")
        mark("after_cancel")
        ev.outcome = "PASS"
    except QualificationHalt as halt:
        ev.outcome, ev.reason = halt.outcome, halt.reason
    return ev


def run_requester_command(ui: RequesterUI, mark: Callable[[str], None]) -> StepEvidence:
    """Sequence B: the requester runs ``C:Avail >NIL:``; no interactive Shell."""
    ev = StepEvidence(step="B")
    try:
        before_ids, opened = _open_requester(ui, ev, mark)
        requester_id = opened["window"].get("id")
        for _ in range(24):
            ui.key("backspace")
        ui.type_text(REQUESTER_DIAGNOSTIC_COMMAND)
        ev.note("type", text=REQUESTER_DIAGNOSTIC_COMMAND)
        ui.sleep(0.3)
        shown = ui.screen_text()
        if REQUESTER_DIAGNOSTIC_COMMAND not in shown:
            raise QualificationHalt(
                "UNCERTAIN-HALT", "requester command not observed before Return"
            )
        mark("command_typed")
        ui.key("return")
        ev.note("key", combo="return")
        deadline = ui.clock() + OUTPUT_WINDOW_WAIT_SECONDS
        appeared: dict[Any, dict[str, Any]] = {}
        while True:
            ui.sleep(0.5)
            windows = _windows(ui.ui_tree())
            for w in windows:
                if w.get("id") not in before_ids and w.get("id") != requester_id:
                    appeared.setdefault(w.get("id"), _summary(w))
            current = {w.get("id") for w in windows}
            lingering = [i for i in current if i not in before_ids]
            if not lingering or ui.clock() >= deadline:
                break
        ev.note("windows_after_command", appeared=list(appeared.values()), lingering=lingering)
        mark("after_command")
        if requester_id in lingering:
            raise QualificationHalt("UNCERTAIN-HALT", "requester still open after Return")
        for wid in lingering:
            info = appeared.get(wid)
            if info is None:
                continue
            # Only a window that appeared during this step, through its close gadget.
            x, y = int(info["x"]) + 8, int(info["y"]) + 5
            ui.click(x, y, "left", False)
            ev.note("click_close_gadget", window=wid, x=x, y=y)
            if not _wait_window_gone(ui, wid, REQUESTER_CLOSE_TIMEOUT):
                raise QualificationHalt(
                    "UNCERTAIN-HALT", f"output window {wid!r} did not close"
                )
            ev.note("output_window_closed", window=wid)
        mark("after_close")
        ev.outcome = "PASS"
    except QualificationHalt as halt:
        ev.outcome, ev.reason = halt.outcome, halt.reason
    return ev


# ---------------------------------------------------------------------------
# Measurement helpers
# ---------------------------------------------------------------------------

MEMORY_FIELDS = ("total_free", "chip_free", "fast_free", "chip_largest", "fast_largest")


def memory_of(observation: Mapping[str, Any] | None) -> dict[str, int] | None:
    """Memory figures from a full observation's opening sysinfo."""
    if not observation:
        return None
    mem = (observation.get("memory_before") or {}).get("memory") or {}
    out = {k: mem.get(k) for k in MEMORY_FIELDS}
    if not all(isinstance(out[k], int) for k in ("total_free", "chip_free", "fast_free")):
        return None
    return out


def memory_delta(before: Mapping[str, int] | None, after: Mapping[str, int] | None) -> dict[str, int] | None:
    if before is None or after is None:
        return None
    return {
        k: after[k] - before[k]
        for k in MEMORY_FIELDS
        if isinstance(before.get(k), int) and isinstance(after.get(k), int)
    }


def evaluate_stability(
    series_start: Mapping[str, int] | None,
    cycle_ends: Sequence[Mapping[str, int] | None],
    *,
    tolerance: int = STABILITY_TOLERANCE_BYTES,
    min_cycles: int | None = None,
) -> dict[str, Any]:
    """Diagnostic stability over consecutive cycle-end readings.

    Criteria (pre-registered): per-cycle |total|, |chip| and |fast| <= tolerance;
    cumulative variation from the series start within the same limits; no
    systematic downward drift (not every cycle may decrease total free memory).
    """
    result: dict[str, Any] = {
        "tolerance_bytes": tolerance,
        "cycles": [],
        "verdict": "INCOMPLETE",
        "statement": "Stability shows repeatability only; it does not show legitimacy.",
    }
    if min_cycles is not None:
        if not isinstance(min_cycles, int) or isinstance(min_cycles, bool) or min_cycles < 1:
            raise ValueError("min_cycles must be a positive int or None")
        result["minimum_cycles"] = min_cycles
        result["cycles_supplied"] = len(cycle_ends)
    if series_start is None or not cycle_ends or any(c is None for c in cycle_ends):
        result["reason"] = "missing readings"
        return result
    failures: list[str] = []
    previous = series_start
    decreases = 0
    for index, end in enumerate(cycle_ends, start=1):
        per = memory_delta(previous, end) or {}
        cumulative = memory_delta(series_start, end) or {}
        row = {"cycle": index, "per_cycle": per, "cumulative": cumulative}
        result["cycles"].append(row)
        for name in ("total_free", "chip_free", "fast_free"):
            if abs(per.get(name, 0)) > tolerance:
                failures.append(f"cycle {index} {name} {per.get(name)}")
            if abs(cumulative.get(name, 0)) > tolerance:
                failures.append(f"cycle {index} cumulative {name} {cumulative.get(name)}")
        if per.get("total_free", 0) < 0:
            decreases += 1
        previous = end
    if len(cycle_ends) > 1 and decreases == len(cycle_ends):
        failures.append("systematic downward drift: every cycle decreased total free memory")
    result["failures"] = failures
    if min_cycles is not None and len(cycle_ends) < min_cycles:
        result["reason"] = (
            f"fewer than {min_cycles} complete qualification cycles "
            f"({len(cycle_ends)} supplied)"
        )
        return result
    result["verdict"] = "UNSTABLE" if failures else "STABLE"
    return result


def summarise_qualification(
    units: Sequence[Mapping[str, Any]],
    observations: Mapping[str, Mapping[str, Any]],
    *,
    tolerance: int = STABILITY_TOLERANCE_BYTES,
) -> dict[str, Any]:
    """Per-unit deltas, first-loss localisation and per-route stability.

    Each unit names the full observation taken before and after it. A loss is
    any of total, chip or fast free memory falling by more than ``tolerance``.
    Stability is evaluated over all cycles of a Shell step.  If the plan has an
    explicit I step, every C cycle is measured relative to the after-I reading.
    Historical plans without I retain the retrospective cycle-1 split.
    """
    rows: list[dict[str, Any]] = []
    first_loss: dict[str, Any] | None = None
    for unit in units:
        before = memory_of(observations.get(str(unit.get("before"))))
        after = memory_of(observations.get(str(unit.get("after"))))
        delta = memory_delta(before, after)
        loss = bool(delta) and any(
            delta.get(k, 0) < -tolerance for k in ("total_free", "chip_free", "fast_free")
        )
        row = {
            "label": unit.get("label"),
            "step": unit.get("step"),
            "outcome": unit.get("outcome"),
            "before": unit.get("before"),
            "after": unit.get("after"),
            "delta": delta,
            "loss_beyond_tolerance": loss,
        }
        rows.append(row)
        if loss and first_loss is None:
            first_loss = {"label": row["label"], "step": row["step"], "delta": delta}
    stability: dict[str, Any] = {}
    initialisation_units = [
        unit for unit in units if str(unit.get("step", "")).startswith("I:")
    ]
    by_step: dict[str, list[Mapping[str, Any]]] = {}
    for unit in units:
        if str(unit.get("step", "")).startswith("C:"):
            by_step.setdefault(str(unit.get("step_index")), []).append(unit)
    for step_index, cycles in by_step.items():
        start = memory_of(observations.get(str(cycles[0].get("before"))))
        ends = [memory_of(observations.get(str(c.get("after")))) for c in cycles]
        entry = {
            "step": cycles[0].get("step"),
            "cycles_completed": sum(1 for c in cycles if c.get("outcome") == "PASS"),
            "all_cycles": evaluate_stability(start, ends, tolerance=tolerance),
        }
        preceding_initialisation = [
            unit
            for unit in initialisation_units
            if int(unit.get("step_index", 0)) < int(cycles[0].get("step_index", 0))
        ]
        if preceding_initialisation:
            init_unit = preceding_initialisation[-1]
            after_init = memory_of(observations.get(str(init_unit.get("after"))))
            post_init = evaluate_stability(after_init, ends, tolerance=tolerance)
            entry["initialisation_unit"] = init_unit.get("label")
            entry["post_initialisation"] = post_init
            # Preserve the established summary key while correcting its meaning
            # for explicit-I plans: all C cycles are post-initialisation.
            entry["after_initialisation_cycle"] = post_init
        elif len(ends) > 1:
            entry["after_initialisation_cycle"] = evaluate_stability(
                ends[0], ends[1:], tolerance=tolerance
            )
        stability[step_index] = entry
    return {
        "tolerance_bytes": tolerance,
        "units": rows,
        "first_loss": first_loss,
        "stability": stability,
        "statement": "Diagnostic only. Stability shows repeatability, not legitimacy.",
    }
