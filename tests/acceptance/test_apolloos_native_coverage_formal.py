"""Host Simulated acceptance for ApolloOS native coverage formal definition."""

from pathlib import Path

from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_file
from atestframework.results import FunctionalVerdict


ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "examples/tests/apolloos_native_coverage.json"


def test_native_coverage_simulated_pass(tmp_path: Path) -> None:
    defn = load_test_file(SPEC)
    store = DispositionStore(tmp_path)
    result = LifecycleRunner(
        store, SimulatedAdapter(environment="workbench"), target_id="sim-target"
    ).run(defn)
    assert result.functional == FunctionalVerdict.PASS


def test_native_coverage_simulated_bad_rc_fail(tmp_path: Path) -> None:
    defn = load_test_file(SPEC)
    adapter = SimulatedAdapter(
        environment="workbench", faults=frozenset({SimulatedFault.ECHO_BAD_RC})
    )
    store = DispositionStore(tmp_path)
    result = LifecycleRunner(store, adapter, target_id="sim-target").run(defn)
    assert result.functional != FunctionalVerdict.PASS
