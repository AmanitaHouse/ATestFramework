"""Map ``amiga_screen_text`` bodies into a provider-independent capture summary.

Preserves the original text for local operational evidence. Public summaries
expose counts and classification only — never screen content.

Status recognition uses AmiGent ``screentext.render`` whole-response templates
only when the body has **no** window/row capture structure. Marker phrases that
appear inside ordinary displayed window text remain successful non-empty
captures.

Does **not** infer Workbench state, OS identity, volume layout, verified
operational baseline, or EXEC readiness from returned text.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from atestframework.capability.classification import CapabilityTier

CollectionKind = Literal[
    "successful_empty",
    "successful_non_empty",
    "unsupported_unavailable",
]

# Whole-response status templates from AmiGent screentext.render / server errors.
# Matched only when the body has no window/row capture structure.
_UNSUPPORTED_STATUS_PREFIXES = (
    "amigentd records no text on this Amiga",
    "reading the screen's text needs amigentd",
)

_EMPTY_STATUS_PREFIXES = (
    "no text recorded on the front screen:",
)

INTERPRETATION_LIMITS = (
    "hooked_front_screen_text_only",
    "no_workbench_state_inference",
    "no_os_identity_inference",
    "no_volume_or_t_assign_inference",
    "not_verified_operational_baseline",
    "not_exec_or_area_c_readiness",
    "custom_pixel_text_invisible",
    "pre_daemon_windows_may_omit_text",
    "behind_front_screens_unreadable",
    "status_templates_not_applied_inside_window_text",
)


class ScreenTextMappingError(ValueError):
    """Host-side screen-text mapping failure."""


@dataclass(frozen=True)
class ProviderIndependentScreenText:
    collection_kind: CollectionKind
    raw_text: str
    empty_text: bool
    window_header_count: int
    row_line_count: int
    note_line_count: int
    char_count: int
    provenance_tier: str
    provenance_source: str
    interpretation_limits: tuple[str, ...] = field(
        default_factory=lambda: INTERPRETATION_LIMITS
    )

    def to_dict(self) -> dict[str, Any]:
        """Full local operational payload including raw text."""
        return {
            "collection_kind": self.collection_kind,
            "raw_text": self.raw_text,
            "empty_text": self.empty_text,
            "window_header_count": self.window_header_count,
            "row_line_count": self.row_line_count,
            "char_count": self.char_count,
            "note_line_count": self.note_line_count,
            "provenance_tier": self.provenance_tier,
            "provenance_source": self.provenance_source,
            "interpretation_limits": list(self.interpretation_limits),
            "contents_sensitivity": "operational_local_screen_text",
        }

    def public_summary(self) -> dict[str, Any]:
        """Privacy-preserving summary — no screen content bodies."""
        return {
            "collection_kind": self.collection_kind,
            "empty_text": self.empty_text,
            "window_header_count": self.window_header_count,
            "row_line_count": self.row_line_count,
            "char_count": self.char_count,
            "note_line_count": self.note_line_count,
            "provenance_tier": self.provenance_tier,
            "provenance_source": self.provenance_source,
            "interpretation_limits": list(self.interpretation_limits),
            "contents_sensitivity": "operational_local_screen_text",
            "raw_text_redacted": True,
        }


def _count_structure(text: str) -> tuple[int, int, int]:
    """Heuristic structure counts from AmiGent render layout (not identity)."""
    windows = 0
    rows = 0
    notes = 0
    for line in text.splitlines():
        if line.startswith("window "):
            windows += 1
        elif line.startswith("  ") and not line.strip().startswith("..."):
            rows += 1
        elif line.startswith("note:"):
            notes += 1
    return windows, rows, notes


def _is_notes_only(text: str) -> bool:
    lines = [ln for ln in text.splitlines() if ln.strip() != ""]
    if not lines:
        return False
    return all(ln.startswith("note:") for ln in lines)


def _starts_with_any(text: str, prefixes: tuple[str, ...]) -> bool:
    lowered = text.lstrip()
    for prefix in prefixes:
        if lowered.startswith(prefix) or lowered.lower().startswith(prefix.lower()):
            return True
    return False


def _classify(text: str) -> CollectionKind:
    if text == "":
        return "successful_empty"

    windows, rows, _notes = _count_structure(text)
    # Capture structure present → content, never status-by-substring.
    if windows > 0 or rows > 0:
        return "successful_non_empty"

    # Structure-free whole-response status templates only.
    if _starts_with_any(text, _UNSUPPORTED_STATUS_PREFIXES):
        return "unsupported_unavailable"
    if _starts_with_any(text, _EMPTY_STATUS_PREFIXES):
        return "successful_empty"
    if _is_notes_only(text):
        # AmiGent may return only note: lines when windows exist but have no rows.
        return "successful_empty"

    # Unrecognised structure-free body: do not invent unsupported/empty status.
    return "successful_non_empty"


def map_amiga_screen_text(
    formatted_text: str,
    *,
    provenance_tier: CapabilityTier | str = CapabilityTier.SIMULATED_VERIFICATION,
    provenance_source: str = "simulated_verification",
) -> ProviderIndependentScreenText:
    if not isinstance(formatted_text, str):
        raise ScreenTextMappingError(
            f"formatted_text must be str, got {type(formatted_text).__name__}"
        )
    if formatted_text != "" and not formatted_text.strip():
        raise ScreenTextMappingError(
            "whitespace-only screen text is ambiguous; refuse mapping"
        )

    tier = (
        provenance_tier.value
        if isinstance(provenance_tier, CapabilityTier)
        else str(provenance_tier)
    )
    kind = _classify(formatted_text)
    windows, rows, notes = _count_structure(formatted_text)
    return ProviderIndependentScreenText(
        collection_kind=kind,
        raw_text=formatted_text,
        empty_text=kind == "successful_empty",
        window_header_count=windows,
        row_line_count=rows,
        char_count=len(formatted_text),
        note_line_count=notes,
        provenance_tier=tier,
        provenance_source=provenance_source,
    )
