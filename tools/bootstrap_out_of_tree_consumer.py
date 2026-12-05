#!/usr/bin/env python3
"""Create and exercise an out-of-tree consumer against an installed package.

Writes a sibling project (default: ../atest-consumer-demo), creates a venv,
installs ATestFramework from this repo path, and runs consumer workflows without
PYTHONPATH=src or source-tree imports.
"""
from __future__ import annotations

import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONSUMER = ROOT.parent / "atest-consumer-demo"


CONSUMER_EXTENSIONS = '''\
"""Consumer-owned extensions — registered via atest --extension."""
from __future__ import annotations

from atestframework.extensions import register_assertion, register_operation


def _validate_tag(op, field: str) -> None:
    tag = op.args.get("tag")
    if not isinstance(tag, str) or not tag.strip():
        raise ValueError(f"{field}: tag_echo requires non-empty tag")


def _simulate(adapter, op, *, phase, max_scratch_bytes, cleanup_mode, outputs):
    text = "TAG:" + str(op.args["tag"])
    adapter.last_output = text
    adapter.last_rc = 0
    outputs.append(text)


register_operation(
    "tag_echo",
    capability="consumer.tag_echo",
    mutating=False,
    write_scope="none",
    validate=_validate_tag,
    simulate=_simulate,
)


def _eval_startswith(spec, output, view, observation):
    prefix = str(spec.args.get("value", ""))
    if not output.startswith(prefix):
        return False, f"output_startswith: missing {prefix!r}"
    return True, "ok"


register_assertion("output_startswith", evaluate=_eval_startswith)
'''

ECHO_TEST = """{
  "id": "consumer.tag_echo",
  "description": "Out-of-tree custom op/assertion via registered extensions",
  "environment": "cli_without_workbench",
  "required_capabilities": ["consumer.tag_echo", "sim.baseline"],
  "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
  "safety": {"write_scope": "none"},
  "prepare": [],
  "execute": [{"op": "tag_echo", "tag": "OUT_OF_TREE"}],
  "assertions": [
    {"kind": "output_startswith", "value": "TAG:"},
    {"kind": "output_equals", "value": "TAG:OUT_OF_TREE"}
  ],
  "evidence": [{"kind": "stdout"}, {"kind": "baseline"}],
  "cleanup": [],
  "cleanup_verify": []
}
"""

OBSERVE_TEST = """{
  "id": "consumer.observe_ram",
  "description": "Portable RAM: observation (same definition, multiple adapters)",
  "environment": "cli_without_workbench",
  "required_capabilities": ["obs.directory_listing", "sim.baseline"],
  "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
  "safety": {"write_scope": "none"},
  "prepare": [],
  "execute": [
    {"op": "observe_directory_listing", "path": "RAM:", "recursive": false}
  ],
  "assertions": [
    {"kind": "observation_path_equals", "value": "RAM:"},
    {"kind": "observation_recursive_equals", "value": false},
    {"kind": "observation_empty_directory_equals", "value": false},
    {"kind": "observation_entry_count_equals", "value": 1}
  ],
  "evidence": [
    {"kind": "directory_listing_observation"},
    {"kind": "baseline"}
  ],
  "cleanup": [],
  "cleanup_verify": []
}
"""

MANIFEST = """{
  "id": "consumer.suite",
  "tests": ["tests/tag_echo.json", "tests/observe_ram.json"],
  "expected": {
    "consumer.tag_echo": {"functional": "PASS"},
    "consumer.observe_ram": {"functional": "PASS"}
  }
}
"""

TARGET_SIM = """{
  "adapter": "simulated",
  "target_id": "sim-consumer",
  "extensions": ["consumer_extensions"]
}
"""

TARGET_ISO = """{
  "adapter": "isolated_observation",
  "target_id": "iso-obs-target",
  "adapter_options": {
    "framework_target_id": "iso-obs-target",
    "machine_selector": "Box",
    "expected_roster_id": "id-box"
  }
}
"""

README = """# atest-consumer-demo (out-of-tree)

Independent suite author project. Uses an **installed** `atestframework` package.
No `PYTHONPATH` into the framework source tree.

See `docs/user/installation-and-suites.md` in the framework repository.
"""


def write_consumer(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "tests").mkdir(exist_ok=True)
    (dest / "targets").mkdir(exist_ok=True)
    (dest / "consumer_extensions.py").write_text(CONSUMER_EXTENSIONS, encoding="utf-8")
    (dest / "tests" / "tag_echo.json").write_text(ECHO_TEST, encoding="utf-8")
    (dest / "tests" / "observe_ram.json").write_text(OBSERVE_TEST, encoding="utf-8")
    (dest / "suite.manifest.json").write_text(MANIFEST, encoding="utf-8")
    (dest / "targets" / "simulated.json").write_text(TARGET_SIM, encoding="utf-8")
    (dest / "targets" / "isolated_observation.json").write_text(
        TARGET_ISO, encoding="utf-8"
    )
    (dest / "README.md").write_text(README, encoding="utf-8")
    (dest / "pyproject.toml").write_text(
        "[project]\n"
        'name = "atest-consumer-demo"\n'
        'version = "0.0.1"\n'
        'requires-python = ">=3.11"\n'
        "dependencies = []\n",
        encoding="utf-8",
    )


def run(cmd: list[str], *, cwd: Path, env: dict[str, str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=str(cwd), env=env)


def main() -> int:
    dest = Path(os.environ.get("ATEST_CONSUMER_DIR", str(DEFAULT_CONSUMER)))
    if dest.resolve() == ROOT.resolve() or ROOT in dest.resolve().parents:
        # Allow sibling only by default; refuse writing inside the framework tree.
        if dest.resolve() == ROOT.resolve():
            raise SystemExit("refusing to write consumer inside framework repo")
    write_consumer(dest)
    venv_dir = dest / ".venv"
    if not venv_dir.exists():
        venv.create(venv_dir, with_pip=True)
    if sys.platform == "win32":
        py = venv_dir / "Scripts" / "python.exe"
        atest = venv_dir / "Scripts" / "atest.exe"
    else:
        py = venv_dir / "bin" / "python"
        atest = venv_dir / "bin" / "atest"
    env = os.environ.copy()
    # Critical: do not inherit a source-tree PYTHONPATH.
    env.pop("PYTHONPATH", None)
    uri = ROOT.resolve().as_uri()
    run(
        [str(py), "-m", "pip", "install", "-U", "pip"],
        cwd=dest,
        env=env,
    )
    run(
        [str(py), "-m", "pip", "install", f"atestframework @ {uri}"],
        cwd=dest,
        env=env,
    )
    # Prove import path is the venv site-packages, not the repo src/.
    run(
        [
            str(py),
            "-c",
            "import atestframework, pathlib; "
            "p=pathlib.Path(atestframework.__file__).resolve(); "
            f"print('installed_from', p); "
            f"assert '{ROOT.as_posix()}/src' not in p.as_posix()",
        ],
        cwd=dest,
        env=env,
    )
    run([str(atest), "list-adapters"], cwd=dest, env=env)
    run(
        [
            str(atest),
            "suite",
            "suite.manifest.json",
            "--target-config",
            "targets/simulated.json",
        ],
        cwd=dest,
        env=env,
    )
    # Portable observation against isolated FakeAmiga-style adapter.
    run(
        [
            str(atest),
            "run",
            "tests/observe_ram.json",
            "--target-config",
            "targets/isolated_observation.json",
        ],
        cwd=dest,
        env=env,
    )
    # Same observe definition against disposable AmigaOS-shaped observation adapter.
    disposable_cfg = dest / "targets" / "disposable_amigaos_observation.json"
    disposable_cfg.write_text(
        '{\n  "adapter": "disposable_amigaos_observation",\n'
        '  "target_id": "disposable-amigaos-obs"\n}\n',
        encoding="utf-8",
    )
    # Prefer path/recursion-only portable observe when present in the installed tree.
    portable = ROOT / "examples" / "tests" / "portable_observe_ram.json"
    observe_path = "tests/observe_ram.json"
    if portable.is_file():
        # Copy portable def into consumer tree so assertions stay path/recursion-only.
        (dest / "tests" / "portable_observe_ram.json").write_text(
            portable.read_text(encoding="utf-8"), encoding="utf-8"
        )
        observe_path = "tests/portable_observe_ram.json"
    run(
        [
            str(atest),
            "run",
            observe_path,
            "--target-config",
            "targets/disposable_amigaos_observation.json",
            "--state-dir",
            str(dest / ".atestframework" / "host-state" / "disposable-obs"),
        ],
        cwd=dest,
        env=env,
    )
    print("OUT_OF_TREE_CONSUMER_PASS", flush=True)
    print(f"consumer_dir={dest}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
