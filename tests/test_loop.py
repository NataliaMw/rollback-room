import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import qa
from specialists.architect import propose
from specialists.critic import harden
from tasks import GALLERY, REGISTRY, make_task

CART = os.path.join(ROOT, "shared", "examples", "cart_demo")


def test_every_gallery_task_gets_its_own_loop():
    fingerprints = {propose(task).fingerprint() for task in GALLERY}
    assert len(fingerprints) == len(GALLERY)


def test_a_bugfix_is_gated_by_a_repro_test():
    spec = propose(make_task("Fix a crash", kind="bugfix"))
    assert "repro-test" in [c.name for c in spec.required_checks()]


def test_a_high_stakes_task_gets_a_human_gate_and_a_security_critic():
    spec, _ = harden(propose(make_task("Add SSO", kind="feature", touches=["auth"])))
    assert spec.human_gate
    assert any("Security" in c.handle for c in spec.critics)


def test_a_low_stakes_task_has_no_human_gate():
    spec = propose(make_task("Dark mode toggle", kind="feature", touches=["ui"]))
    assert spec.human_gate is None


@pytest.mark.parametrize("key", ["a", "b"])
def test_the_buggy_revision_fails_and_the_fixed_one_passes(key):
    entry = REGISTRY[key]
    check = "repro-test" if entry["task"].kind == "bugfix" else "acceptance-test"
    assert not qa.evaluate(check, entry["buggy"], entry["tests"]).passed
    assert qa.evaluate(check, entry["fixed"], entry["tests"]).passed


def test_a_script_that_never_finishes_is_a_failed_check():
    result = qa.run_unit_tests("import time\ntime.sleep(60)", "def _run_tests():\n    pass")
    assert not result.passed


def test_the_bundled_example_really_has_a_bug(tmp_path):
    work = tmp_path / "cart_demo"
    shutil.copytree(CART, work)
    proc = subprocess.run([sys.executable, "tests/test_cart.py"], cwd=work, capture_output=True, text=True)
    assert proc.returncode != 0
    shutil.copy(work / ".fix" / "cart.py", work / "src" / "cart.py")
    proc = subprocess.run([sys.executable, "tests/test_cart.py"], cwd=work, capture_output=True, text=True)
    assert proc.returncode == 0


def test_try_closes_the_loop_end_to_end():
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "cli.py"), "try"], capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0
    assert "LOOP COMPLETE" in proc.stdout
