import shutil
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "run_all.sh"


def test_run_all_refuses_to_start_over_a_finished_measurement(tmp_path):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "results").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    (tmp_path / "results" / "env.md").write_text("# Environment\n")
    # No az on this path: the script has to stop before it touches Azure.
    result = subprocess.run(
        ["bash", "scripts/run_all.sh"],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "finished measurement" in result.stderr


def test_run_all_asks_for_the_subscription_before_it_touches_anything(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    result = subprocess.run(
        ["bash", "scripts/run_all.sh"],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "set SUBSCRIPTION" in result.stderr
    assert not (tmp_path / "results").exists()
