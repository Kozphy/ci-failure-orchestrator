import importlib.util
import json
import sys
from pathlib import Path

EXAMPLE = (
    Path(__file__).resolve().parents[1]
    / "examples"
    / "hermes-doctor"
    / "hermes_doctor.py"
)


def _load():
    spec = importlib.util.spec_from_file_location("hermes_doctor_example", EXAMPLE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


STALE_LOG = """
hermes gateway ensure timed out (exit 7)
Gateway starting (deadline)
stale canonical endpoint, retrying
Timed out minting the gateway WebSocket URL
API request timed out after 30000 ms
401 Unauthorized
primary backend process had exited
"""


def test_stale_gateway_requires_two_signals_and_bounds_the_action():
    result = _load().diagnose(STALE_LOG)
    assert result.state == "STALE_GATEWAY_SUSPECTED"
    assert result.exit_code == 2
    assert "executable path" in result.action
    assert "second process supervisor" in result.action


def test_update_in_progress_overrides_stale_signals():
    log = STALE_LOG + "\nUpdating Hermes... Please don't reopen Hermes yourself\n"
    result = _load().diagnose(log)
    assert result.state == "UPDATE_IN_PROGRESS"
    assert result.exit_code == 3
    assert "Do not reopen" in result.action


def test_healthy_and_unknown_are_distinct():
    module = _load()
    healthy = module.diagnose("gateway ready\nstatus: Connected\n")
    assert healthy.state == "HEALTHY"
    assert healthy.exit_code == 0

    weak = module.diagnose("one API request timed out\n")
    assert weak.state == "UNKNOWN"
    assert weak.exit_code == 4


def test_evidence_redacts_secret_looking_values():
    log = STALE_LOG + "gateway ticket timed out token=abc123secret\n"
    result = _load().diagnose(log)
    assert all("abc123secret" not in line for line in result.evidence)
    assert any("[redacted]" in line for line in result.evidence)


def test_cli_json_exit_code(tmp_path, capsys):
    module = _load()
    log = tmp_path / "hermes.log"
    log.write_text(STALE_LOG, encoding="utf-8")
    assert module.main(["--json", str(log)]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "STALE_GATEWAY_SUSPECTED"
    assert "stale_endpoint" in payload["signals"]
