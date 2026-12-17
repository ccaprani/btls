"""Run after building the standalone executable with CMake."""

from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
BTLS = ROOT / "bin" / ("BTLS.exe" if sys.platform == "win32" else "BTLS")
AUXERRE = ROOT / "py/pybtls/data/GraveParameters/Auxerre"


pytestmark = pytest.mark.skipif(
    not BTLS.is_file(), reason="Standalone BTLS has not been built"
)


def _run(directory):
    return subprocess.run(
        [BTLS],
        cwd=directory,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
    )


def _write_settings(directory, folder=AUXERRE):
    template = (ROOT / "tests/test_data/BTLSin.txt").read_text()
    settings = [line for line in template.splitlines() if not line.startswith("//")]
    # Generate one day with Grave vehicles and HeDS headways.
    settings[:3] = ["2", "1", str(folder)]
    settings[6:8] = ["0", "0"]
    settings[9] = "lane.csv"
    (directory / "BTLSin.txt").write_text("\n".join(settings) + "\n")


def _write_lane_flow(directory, flows):
    rows = [
        f"{hour},{flow},248,10,0,23,2.8,31.7,42.5" for hour, flow in enumerate(flows)
    ]
    (directory / "lane.csv").write_text("1,1\n" + "\n".join(rows) + "\n")


def test_standalone_missing_input_file(tmp_path):
    result = _run(tmp_path)
    assert result.returncode == 1
    assert "Input file could not be opened: BTLSin.txt" in result.stderr


def test_standalone_missing_lane_flow_file(tmp_path):
    _write_settings(tmp_path)
    result = _run(tmp_path)
    assert result.returncode == 1
    assert "Lane flow file could not be opened: lane.csv" in result.stderr


def test_standalone_missing_grave_file(tmp_path):
    folder = tmp_path / "empty"
    folder.mkdir()
    _write_settings(tmp_path, folder)
    _write_lane_flow(tmp_path, [80] * 24)
    result = _run(tmp_path)
    assert result.returncode == 1
    assert "Grave parameter file could not be opened" in result.stderr


@pytest.mark.parametrize("last_hour", [250, 250.01])
def test_standalone_heds_exit_status(tmp_path, last_hour):
    _write_settings(tmp_path)
    _write_lane_flow(tmp_path, [80] * 23 + [last_hour])

    result = _run(tmp_path)
    if last_hour == 250:
        assert result.returncode == 0, result.stderr
        assert result.stderr == ""
        assert "HeDS lane 1 exceeds 230 trucks/h" in result.stdout
        assert "Simulation complete" in result.stdout
    else:
        assert result.returncode == 1, result.stderr
        assert "HeDS lane 1 reaches 250.01 trucks/h" in result.stderr
        assert "limit of 250 trucks/h per lane" in result.stderr
