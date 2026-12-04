#!/usr/bin/env python3
"""Host-only AmiGent TLS assessment for Physical Stage 2 preparation.

Uses fictional host names and temporary directories only. Does not contact a
physical Amiga, does not read production TLS pins, and does not enable
physical admission.

Records what can be verified with existing AmiGent TLS helpers and FakeAmiga
plaintext behaviour, and explicitly records the authenticated-TLS simulation gap.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any


def _result(name: str, ok: bool, detail: str, *, gap: bool = False) -> dict[str, Any]:
    return {"case": name, "ok": ok, "detail": detail, "gap": gap}


def assess(amigent_src: Path | None = None) -> dict[str, Any]:
    if amigent_src is not None:
        sys.path.insert(0, str(amigent_src / "src"))

    from amigent import safety, tls
    from amigent.amigactl import AmigaCtl

    cases: list[dict[str, Any]] = []
    fictional = "stage2-fictional-host"

    with tempfile.TemporaryDirectory(prefix="atest-stage2-tls-") as tmp:
        folder = Path(tmp)
        # Point AmiGent config at the ephemeral folder.
        os.environ["XDG_CONFIG_HOME"] = str(folder)
        # Ensure paths.FOLDER resolves under our temp tree where possible.
        try:
            import amigent.paths as paths

            paths.FOLDER = folder / "amigent"
            paths.FOLDER.mkdir(parents=True, exist_ok=True)
        except Exception as e:  # noqa: BLE001
            cases.append(_result("config_folder", False, f"cannot isolate config: {e}"))
            return _summary(cases)

        # Case: REQUIRE_TLS without pin.
        os.environ["AMIGENT_REQUIRE_TLS"] = "1"
        os.environ.pop("AMIGENT_TLS", None)
        why = tls.required_failure(fictional)
        low = (why or "").lower()
        cases.append(
            _result(
                "require_tls_missing_pin",
                bool(why) and ("pinned" in low or "certificate" in low or "pin" in low),
                why or "expected required_failure text",
            )
        )

        # Case: REQUIRE_TLS + TLS=off.
        os.environ["AMIGENT_TLS"] = "off"
        why_off = tls.required_failure(fictional)
        cases.append(
            _result(
                "require_tls_with_tls_off",
                "TLS=off" in (why_off or "") or "off" in (why_off or "").lower(),
                why_off or "expected REQUIRED_OFF_TEXT",
            )
        )
        os.environ.pop("AMIGENT_TLS", None)

        # Case: amigactld refused under REQUIRE_TLS (checked at connect()).
        refused = False
        detail = ""
        try:
            ctl = AmigaCtl("127.0.0.1", 9)
            ctl.connect()
            detail = "connect unexpectedly succeeded"
            ctl.close()
        except Exception as e:  # noqa: BLE001
            refused = "REQUIRE_TLS" in str(e) or "plain" in str(e).lower()
            detail = str(e)
        cases.append(
            _result(
                "amigactl_refused_under_require_tls",
                refused,
                detail or "AmigaCtl.connect did not raise",
            )
        )

        # Case: safety.require_tls reflects env.
        cases.append(
            _result(
                "safety_require_tls_true",
                bool(safety.require_tls()),
                f"require_tls()={safety.require_tls()!r}",
            )
        )

        # Authenticated TLS to simulated amigentd: gap (FakeAmiga is plaintext).
        cases.append(
            _result(
                "authenticated_tls_simulated_amigentd",
                False,
                (
                    "FakeAmiga speaks plain AMGT only; no in-tree TLS FakeAmiga. "
                    "Authenticated handshake against a local simulated daemon is "
                    "not verified here. Physical daemon TLS remains unknown."
                ),
                gap=True,
            )
        )

    return _summary(cases)


def _summary(cases: list[dict[str, Any]]) -> dict[str, Any]:
    actionable = [c for c in cases if not c.get("gap")]
    return {
        "physical_contact": False,
        "production_secrets_used": False,
        "cases": cases,
        "actionable_ok": all(c["ok"] for c in actionable),
        "gaps": [c for c in cases if c.get("gap")],
        "note": (
            "Host-side REQUIRE_TLS refusals are not physical daemon TLS "
            "compatibility. Pin mismatch / handshake success against amigentd "
            "require facilities beyond FakeAmiga or authorised physical observation."
        ),
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--amigent-src",
        type=Path,
        default=None,
        help="Optional AmiGent source root (…/src parent) for the candidate pin",
    )
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    report = assess(args.amigent_src)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.get("actionable_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
