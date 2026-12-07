"""Current-run live baseline provenance (qualification objective §3)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from atestframework.adapt import live_baseline as lb
from atestframework.adapt.live_baseline import (
    LIVE_BASELINE_DOMAIN,
    LiveBaselineAdmission,
    LiveBaselineError,
    build_live_baseline_artefact,
    is_genuine_live_admission,
    verify_live_baseline,
)
from atestframework.adapt.observation import (
    ObservationError,
    build_observation_retrieved_evidence,
    build_public_baseline_payload,
)
from atestframework.admit import registered_binding as rb
from atestframework.admit.registered_binding import (
    RegisteredLoopbackBinding,
    attach_binding_to_run,
    revoke_binding,
)
from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore

RUN = "run-live-1"
SYSINFO = {"chip_free": "1000000", "fast_free": "8556400", "total_free": "9556400"}
FREE = 9_556_400


def _binding(tmp_path: Path, *, attach: bool = True) -> RegisteredLoopbackBinding:
    binding = RegisteredLoopbackBinding(
        machine_id="amigaos31-a4000-indep-test",
        adapter_name="disposable_lifecycle",
        objective_id="AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION",
        registry_root=str(tmp_path / "registry"),
        authoritative_disposition_dir=str(tmp_path / "disposition"),
        endpoint_host="127.0.0.1",
        endpoint_port=16810,
        session_id="session-abc",
        session_pid=4242,
        session_creation_token="token-xyz",
    )
    rb._GENUINE_BINDINGS.add(binding)
    if attach:
        attach_binding_to_run(binding, RUN)
    return binding


def _receipt(binding: RegisteredLoopbackBinding, **over):
    values = {
        "session_id": binding.session_id,
        "session_pid": binding.session_pid,
        "session_creation_token": binding.session_creation_token,
    }
    values.update(over)
    return SimpleNamespace(**values)


def _retain(binding, *, free=FREE, sysinfo=SYSINFO, observed_at=None, run_id=RUN, **binding_over):
    root = Path(binding.authoritative_disposition_dir) / "artefacts" / run_id
    store = DurableRetainedArtefactStore(root=root)
    observed_at = observed_at or lb.utc_timestamp()
    payload = build_live_baseline_artefact(
        run_id=binding_over.get("run_id", run_id),
        session_id=binding_over.get("session_id", binding.session_id),
        target_id=binding_over.get("target_id", binding.machine_id),
        objective_id=binding.objective_id,
        observer="sysinfo.total_free",
        observed_at=observed_at,
        free_bytes=free,
        sysinfo=sysinfo,
    )
    record = store.retain(domain=LIVE_BASELINE_DOMAIN, payload=payload)
    markers = {
        "live_current_run_observation": True,
        "live_baseline_provenance_tier": lb.LIVE_PROVENANCE_TIER,
        "live_baseline_provenance_source": lb.LIVE_PROVENANCE_SOURCE,
        "live_baseline_run_id": run_id,
        "live_baseline_session_id": binding.session_id,
        "live_baseline_target_id": binding.machine_id,
        "live_baseline_observer": "sysinfo.total_free",
        "live_baseline_observed_at_utc": observed_at,
        "live_baseline_artefact_id": record.artefact_id,
        "live_baseline_content_digest": record.content_digest,
    }
    return root, markers, record


def _verify(binding, markers, root, *, free=FREE, run_id=RUN, receipt=None, started_at=None):
    return verify_live_baseline(
        markers,
        run_id=run_id,
        free_bytes=free,
        binding=binding,
        artefact_root=root,
        verify_session=lambda b: receipt if receipt is not None else _receipt(b),
        started_at=started_at,
    )


def _payload(markers, admission, *, fictional=False, free=FREE):
    return build_public_baseline_payload(
        free_bytes=free,
        paths=[],
        owned_paths=[],
        environment="workbench",
        fictional=fictional,
        live=markers,
        live_admission=admission,
    )


# ---- simulated and unlabelled baselines are unchanged ----


def test_simulated_baseline_remains_fictional():
    payload = build_public_baseline_payload(
        free_bytes=1, paths=[], owned_paths=[], environment="workbench"
    )
    assert payload["fictional"] is True
    with pytest.raises(ObservationError, match="must be true for simulated"):
        build_public_baseline_payload(
            free_bytes=1, paths=[], owned_paths=[], environment="workbench", fictional=False
        )


# ---- admitted current-run live provenance ----


def test_verified_live_baseline_is_published_non_fictional(tmp_path):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding)
    admission = _verify(binding, markers, root)
    assert is_genuine_live_admission(admission)
    payload = _payload(markers, admission)
    assert payload["fictional"] is False
    assert payload["live_baseline_session_id"] == "session-abc"
    assert payload["live_baseline_run_id"] == RUN
    # Stage 7 re-publication keeps the same admission requirement.
    retrieved = build_observation_retrieved_evidence(
        observation={},
        baseline=payload,
        include_observation=False,
        include_baseline=True,
        live_admission=admission,
    )
    assert retrieved["baseline"]["fictional"] is False
    with pytest.raises(ObservationError, match="verified live admission"):
        build_observation_retrieved_evidence(
            observation={},
            baseline=payload,
            include_observation=False,
            include_baseline=True,
        )


# ---- fabricated or unbound provenance is refused ----


def test_live_markers_without_admission_refused(tmp_path):
    binding = _binding(tmp_path)
    _root, markers, _ = _retain(binding)
    with pytest.raises(ObservationError, match="verified live admission"):
        _payload(markers, None)


def test_fabricated_admission_object_refused(tmp_path):
    binding = _binding(tmp_path)
    _root, markers, _ = _retain(binding)
    forged = LiveBaselineAdmission(markers=dict(markers), free_bytes=FREE)
    assert not is_genuine_live_admission(forged)
    with pytest.raises(ObservationError, match="verified live admission"):
        _payload(markers, forged)


def test_markers_or_reading_differing_from_admission_refused(tmp_path):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding)
    admission = _verify(binding, markers, root)
    altered = dict(markers, live_baseline_observed_at_utc="2026-01-01T00:00:00Z")
    with pytest.raises(ObservationError, match="does not match its admission"):
        _payload(altered, admission)
    with pytest.raises(ObservationError, match="does not match its admission"):
        _payload(markers, admission, free=FREE + 64)


def test_live_requires_fictional_false_and_excludes_retained(tmp_path):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding)
    admission = _verify(binding, markers, root)
    with pytest.raises(ObservationError, match="fictional=false"):
        _payload(markers, admission, fictional=True)
    with pytest.raises(ObservationError, match="exclusive"):
        build_public_baseline_payload(
            free_bytes=FREE,
            paths=[],
            owned_paths=[],
            environment="workbench",
            fictional=False,
            retained={},
            live=markers,
            live_admission=admission,
        )


@pytest.mark.parametrize(
    "change, match",
    [
        ({"live_baseline_provenance_source": "restricted_physical_observation"}, "pair not admitted"),
        ({"live_baseline_provenance_tier": "simulated"}, "pair not admitted"),
        ({"live_current_run_observation": False}, "live_current_run_observation=true"),
        ({"live_baseline_observer": "guess"}, "observer"),
        ({"live_baseline_observed_at_utc": "yesterday"}, "not UTC ISO-8601"),
        ({"live_baseline_session_id": ""}, "non-empty"),
        ({"extra": 1}, "exactly"),
    ],
)
def test_malformed_markers_refused(tmp_path, change, match):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding)
    with pytest.raises(LiveBaselineError, match=match):
        _verify(binding, {**markers, **change}, root)


def test_unregistered_or_revoked_binding_refused(tmp_path):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding)
    forged = replace(binding)
    with pytest.raises(LiveBaselineError, match="no genuine registered target binding"):
        _verify(forged, markers, root)
    revoke_binding(binding)
    with pytest.raises(LiveBaselineError, match="no genuine registered target binding"):
        _verify(binding, markers, root)


def test_binding_not_attached_to_this_run_refused(tmp_path):
    binding = _binding(tmp_path, attach=False)
    root, markers, _ = _retain(binding)
    with pytest.raises(LiveBaselineError, match="not attached to this run"):
        _verify(binding, markers, root)
    attach_binding_to_run(binding, "another-run")
    with pytest.raises(LiveBaselineError, match="not attached to this run"):
        _verify(binding, markers, root)


@pytest.mark.parametrize(
    "marker, value, match",
    [
        ("live_baseline_run_id", "other-run", "run_id does not match"),
        ("live_baseline_session_id", "session-other", "session_id does not match"),
        ("live_baseline_target_id", "amigaos31-a4000-indep-other", "target_id does not match"),
    ],
)
def test_markers_unbound_from_run_session_or_target_refused(tmp_path, marker, value, match):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding)
    with pytest.raises(LiveBaselineError, match=match):
        _verify(binding, {**markers, marker: value}, root)


def test_refused_outside_a_verified_managed_session(tmp_path):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding)

    def outside(_b):
        raise RuntimeError("no active ManagedSession record")

    with pytest.raises(LiveBaselineError, match="managed session not verified"):
        verify_live_baseline(
            markers,
            run_id=RUN,
            free_bytes=FREE,
            binding=binding,
            artefact_root=root,
            verify_session=outside,
        )
    for over in ({"session_pid": 1}, {"session_creation_token": "other"}, {"session_id": "x"}):
        with pytest.raises(LiveBaselineError, match="receipt does not match"):
            _verify(binding, markers, root, receipt=_receipt(binding, **over))


def test_artefact_outside_the_runs_authoritative_directory_refused(tmp_path):
    binding = _binding(tmp_path)
    _root, markers, _ = _retain(binding)
    elsewhere = tmp_path / "elsewhere" / RUN
    store = DurableRetainedArtefactStore(root=elsewhere)
    store.retain(domain=LIVE_BASELINE_DOMAIN, payload={"raw": {}})
    with pytest.raises(LiveBaselineError, match="not the run's authoritative artefact directory"):
        _verify(binding, markers, elsewhere)
    with pytest.raises(LiveBaselineError, match="no durable artefact directory"):
        _verify(binding, markers, None)


def test_tampered_or_missing_artefact_refused(tmp_path):
    binding = _binding(tmp_path)
    root, markers, record = _retain(binding)
    with pytest.raises(LiveBaselineError, match="digest mismatch|refused"):
        _verify(binding, {**markers, "live_baseline_content_digest": "0" * 64}, root)
    with pytest.raises(LiveBaselineError, match="nonexistent"):
        _verify(binding, {**markers, "live_baseline_artefact_id": "art-missing"}, root)
    body = root / f"{record.artefact_id}.bin"
    data = json.loads(body.read_bytes())
    data["raw"]["free_bytes"] = FREE + 1
    body.write_bytes(json.dumps(data).encode("utf-8"))
    with pytest.raises(LiveBaselineError, match="unreadable"):
        _verify(binding, markers, root)


def test_artefact_reading_must_entail_the_baseline(tmp_path):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding, free=FREE + 8)
    with pytest.raises(LiveBaselineError, match="reading does not match"):
        _verify(binding, markers, root)


def test_raw_sysinfo_must_entail_the_reading(tmp_path):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding, sysinfo={**SYSINFO, "total_free": "9000000"})
    with pytest.raises(LiveBaselineError, match="does not entail"):
        _verify(binding, markers, root)


def test_artefact_bound_to_another_session_refused(tmp_path):
    binding = _binding(tmp_path)
    root, markers, _ = _retain(binding, session_id="session-other")
    with pytest.raises(LiveBaselineError, match="binding session_id does not match"):
        _verify(binding, markers, root)


def test_observation_time_bounds(tmp_path):
    binding = _binding(tmp_path)
    future = lb.utc_timestamp(datetime.now(timezone.utc) + timedelta(hours=1))
    root, markers, _ = _retain(binding, observed_at=future)
    with pytest.raises(LiveBaselineError, match="in the future"):
        _verify(binding, markers, root)
    root2, markers2, _ = _retain(binding, observed_at="2026-01-01T00:00:00Z")
    with pytest.raises(LiveBaselineError, match="predates the current run"):
        _verify(
            binding,
            markers2,
            root2,
            started_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        )


# ---- adapter retention ----


def _adapter(tmp_path, binding):
    from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
        DisposableLifecycleAdapter,
    )

    a = DisposableLifecycleAdapter.__new__(DisposableLifecycleAdapter)
    a.durable_artefact_root = Path(binding.authoritative_disposition_dir) / "artefacts"
    a.artefact_store = DurableRetainedArtefactStore()
    a.live_baseline_markers = None
    a._last_sysinfo = None
    a.registered_loopback_binding = binding
    return a


def test_adapter_retains_reading_and_describes_it_as_live(tmp_path):
    binding = _binding(tmp_path)
    a = _adapter(tmp_path, binding)
    a._observe_sysinfo(dict(SYSINFO))
    a._retain_live_baseline(a._last_sysinfo, FREE)
    meta = a.public_baseline_metadata()
    assert meta is not None and meta["fictional"] is False
    root = Path(binding.authoritative_disposition_dir) / "artefacts" / RUN
    admission = _verify(binding, meta["live"], root)
    assert _payload(meta["live"], admission)["fictional"] is False


def test_adapter_without_run_binding_publishes_no_live_claim(tmp_path):
    binding = _binding(tmp_path, attach=False)
    a = _adapter(tmp_path, binding)
    a._observe_sysinfo(dict(SYSINFO))
    a._retain_live_baseline(a._last_sysinfo, FREE)
    assert a.public_baseline_metadata() is None


def test_adapter_run_store_keeps_earlier_artefacts(tmp_path):
    binding = _binding(tmp_path)
    a = _adapter(tmp_path, binding)
    a._observe_sysinfo(dict(SYSINFO))
    a._retain_live_baseline(a._last_sysinfo, FREE)
    first = a.live_baseline_markers["live_baseline_artefact_id"]
    a.artefact_store = DurableRetainedArtefactStore()
    a._use_run_artefact_store(RUN)
    a.artefact_store.retain(domain="filesystem", payload={"semantic": {}})
    reloaded = DurableRetainedArtefactStore.load(
        Path(binding.authoritative_disposition_dir) / "artefacts" / RUN
    )
    assert reloaded.get(first) is not None


# ---- runner Stage 3 ----


class _MetaAdapter:
    def __init__(self, meta):
        self._meta = meta
        self.registered_loopback_binding = None

    def public_baseline_metadata(self):
        return self._meta


def _runner(tmp_path, adapter):
    from atestframework.disposition.store import DispositionStore
    from atestframework.lifecycle.runner import LifecycleRunner

    runner = LifecycleRunner(DispositionStore(tmp_path / "disp"), adapter, target_id="t1")
    runner._live_run_id = RUN
    runner._live_run_started_at = None
    runner._live_admission = None
    return runner


def test_runner_refuses_unverifiable_live_claim_as_baseline_failure(tmp_path):
    from atestframework.adapt.errors import BaselineError
    from atestframework.adapt.protocol import BaselineSnapshot

    binding = _binding(tmp_path)
    _root, markers, _ = _retain(binding)
    runner = _runner(tmp_path, _MetaAdapter({"fictional": False, "live": markers}))
    snap = BaselineSnapshot(free_bytes=FREE, paths=(), owned_paths=(), environment="workbench")
    with pytest.raises(BaselineError, match="genuine registered target binding"):
        runner._public_baseline_payload(snap)


def test_runner_without_metadata_keeps_fictional_label(tmp_path):
    from atestframework.adapt.protocol import BaselineSnapshot

    runner = _runner(tmp_path, _MetaAdapter(None))
    snap = BaselineSnapshot(free_bytes=FREE, paths=(), owned_paths=(), environment="workbench")
    assert runner._public_baseline_payload(snap)["fictional"] is True
