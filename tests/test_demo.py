"""Smoke test of the end-to-end demo script (studies/demo_station.py)."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "studies" / "demo_station.py"


def _load_demo():
    spec = importlib.util.spec_from_file_location("demo_station", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_demo_good_part_passes_and_faulty_part_fails(tmp_path):
    good, bad = _load_demo().main(["--out", str(tmp_path)])
    assert good.verdict == "PASS", good.fail_cause
    assert good.label_path is not None and good.label_path.exists()
    assert bad.verdict == "FAIL"
    assert bad.fail_cause.startswith("DOWN pressed")
    assert bad.label_path is None
    assert (tmp_path / "eol_demo.sqlite").exists()
