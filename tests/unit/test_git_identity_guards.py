"""Negative-path tests for tools/check-git-identity.sh (fail-closed identity guards)."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK = REPO_ROOT / "tools" / "check-git-identity.sh"

CANON_NAME = "AmanitaHouse"
CANON_EMAIL = "226066545+AmanitaHouse@users.noreply.github.com"
BAD_NAME = "deryk"
BAD_EMAIL = "deryk@acstech.com.au"
ZERO = "0" * 40


def _bash_available() -> bool:
    try:
        subprocess.run(["bash", "-c", "exit 0"], capture_output=True, check=True)
        return True
    except (FileNotFoundError, subprocess.CalledProcessError, OSError):
        return False


BASH = _bash_available()
requires_bash = pytest.mark.skipif(not BASH, reason="bash required for check-git-identity.sh")


def _git(
    cwd: Path,
    *args: str,
    env: dict[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    for key in (
        "GIT_AUTHOR_NAME",
        "GIT_AUTHOR_EMAIL",
        "GIT_COMMITTER_NAME",
        "GIT_COMMITTER_EMAIL",
    ):
        merged.pop(key, None)
    if env:
        merged.update(env)
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=merged,
        text=True,
        capture_output=True,
        check=check,
    )


def _canon_env(**extra: str) -> dict[str, str]:
    base = {
        "GIT_AUTHOR_NAME": CANON_NAME,
        "GIT_AUTHOR_EMAIL": CANON_EMAIL,
        "GIT_COMMITTER_NAME": CANON_NAME,
        "GIT_COMMITTER_EMAIL": CANON_EMAIL,
    }
    base.update(extra)
    return base


def _bad_env(**extra: str) -> dict[str, str]:
    base = {
        "GIT_AUTHOR_NAME": BAD_NAME,
        "GIT_AUTHOR_EMAIL": BAD_EMAIL,
        "GIT_COMMITTER_NAME": BAD_NAME,
        "GIT_COMMITTER_EMAIL": BAD_EMAIL,
    }
    base.update(extra)
    return base


def _init_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init")
    _git(path, "config", "user.name", CANON_NAME)
    _git(path, "config", "user.email", CANON_EMAIL)
    return path


def _commit(cwd: Path, message: str, env: dict[str, str]) -> str:
    (cwd / "f.txt").write_text(message + "\n", encoding="utf-8")
    _git(cwd, "add", "f.txt")
    _git(cwd, "commit", "-m", message, env=env)
    return _git(cwd, "rev-parse", "HEAD").stdout.strip()


def _run_check(
    cwd: Path,
    *args: str,
    env: dict[str, str] | None = None,
    stdin: str = "",
) -> subprocess.CompletedProcess[str]:
    assert CHECK.is_file(), f"missing {CHECK}"
    mode = CHECK.stat().st_mode
    if not (mode & stat.S_IXUSR):
        CHECK.chmod(mode | stat.S_IXUSR)
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        ["bash", str(CHECK), *args],
        cwd=cwd,
        env=merged,
        input=stdin,
        text=True,
        capture_output=True,
        check=False,
    )


def test_check_script_documents_fail_closed_enumeration():
    text = CHECK.read_text(encoding="utf-8")
    assert "failed to enumerate ancestry" in text
    assert "verify_tag_introduced_ancestry" in text
    assert "list_commits" in text
    # Must not skip ancestry via potentially stale remote-tracking refs.
    assert "--not --remotes" not in text
    assert "rev-list" in text
    fn = text.split("verify_tag_introduced_ancestry()", 1)[-1].split("\ncase ", 1)[0]
    assert "verify_range" in fn
    assert "ZERO_SHA" in fn or '"$ZERO_SHA"' in fn or "$ZERO_SHA" in fn


@requires_bash
def test_commit_mode_refuses_bad_resolved_author(tmp_path: Path):
    repo = _init_repo(tmp_path / "r")
    proc = _run_check(repo, "commit", env=_bad_env())
    assert proc.returncode != 0
    assert "refused resolved author" in proc.stderr
    assert BAD_NAME in proc.stderr


@requires_bash
def test_verify_range_fails_closed_on_git_rev_list_error(tmp_path: Path):
    repo = _init_repo(tmp_path / "r")
    _commit(repo, "ok", _canon_env())
    proc = _run_check(repo, "verify-range", "not-a-real-sha", "also-not-real")
    assert proc.returncode != 0
    assert "failed to enumerate ancestry" in proc.stderr


@requires_bash
def test_verify_range_refuses_bad_ancestry_commit(tmp_path: Path):
    repo = _init_repo(tmp_path / "r")
    good = _commit(repo, "good", _canon_env())
    bad = _commit(repo, "bad", _bad_env())
    proc = _run_check(repo, "verify-range", good, bad)
    assert proc.returncode != 0
    assert "author not canonical" in proc.stderr
    assert BAD_EMAIL in proc.stderr


@requires_bash
def test_pre_push_tag_verifies_complete_ancestry(tmp_path: Path):
    """Annotated tag whose tip is canonical but ancestry is not must be refused."""
    repo = _init_repo(tmp_path / "r")
    bad_root = _commit(repo, "bad-root", _bad_env())
    tip = _commit(repo, "good-tip", _canon_env())
    # Stale remote-tracking ref that would hide the bad ancestor if --not --remotes
    # were used: point a fake origin/main at tip while the bad root remains in history.
    _git(repo, "update-ref", "refs/remotes/origin/main", tip)
    assert _git(repo, "rev-parse", "refs/remotes/origin/main").stdout.strip() == tip
    assert bad_root != tip
    _git(repo, "tag", "-a", "v-bad-ancestry", "-m", "tag", tip, env=_canon_env())
    tag_sha = _git(repo, "rev-parse", "refs/tags/v-bad-ancestry").stdout.strip()
    stdin = f"refs/tags/v-bad-ancestry {tag_sha} refs/tags/v-bad-ancestry {ZERO}\n"
    proc = _run_check(repo, "pre-push", stdin=stdin, env=_canon_env())
    assert proc.returncode != 0
    assert "author not canonical" in proc.stderr


@requires_bash
def test_pre_push_tag_fails_closed_when_object_unreadable(tmp_path: Path):
    repo = _init_repo(tmp_path / "r")
    _commit(repo, "ok", _canon_env())
    fake = "1" * 40
    stdin = f"refs/tags/v-missing {fake} refs/tags/v-missing {ZERO}\n"
    proc = _run_check(repo, "pre-push", stdin=stdin, env=_canon_env())
    assert proc.returncode != 0
    combined = (proc.stderr + proc.stdout).lower()
    assert "cannot determine type" in combined or "failed" in combined


@requires_bash
def test_pre_push_branch_range_accepts_canonical_only(tmp_path: Path):
    repo = _init_repo(tmp_path / "r")
    base = _commit(repo, "base", _canon_env())
    tip = _commit(repo, "tip", _canon_env())
    stdin = f"refs/heads/main {tip} refs/heads/main {base}\n"
    proc = _run_check(repo, "pre-push", stdin=stdin, env=_canon_env())
    assert proc.returncode == 0, proc.stderr
