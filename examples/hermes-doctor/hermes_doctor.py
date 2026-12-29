"""Read-only diagnosis for a stale local agent gateway.

This example classifies Hermes Agent desktop log text. It never starts,
stops, or kills a process: it returns a bounded next action for a human.
The safety rule that matters most is ordering -- an update in progress
overrides every stale-gateway signal, because reopening or restarting
during an update can recreate the half-updated state being diagnosed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

SIGNALS: dict[str, re.Pattern[str]] = {
    "update_in_progress": re.compile(
        r"updating hermes|please don'?t reopen|desktop-update-handoff|"
        r"downloading updates|updating dependencies|building the (?:apps|tui|web ui|desktop app)",
        re.IGNORECASE,
    ),
    "gateway_ensure_timeout": re.compile(r"gateway ensure timed out", re.IGNORECASE),
    "gateway_deadline": re.compile(r"gateway starting \(deadline\)", re.IGNORECASE),
    "stale_endpoint": re.compile(r"stale (?:canonical )?endpoint", re.IGNORECASE),
    "ticket_timeout": re.compile(r"(?:gateway )?ticket.*timed out|timed out.*ticket", re.IGNORECASE),
    "websocket_timeout": re.compile(
        r"timed out minting the gateway websocket url|no websocket open within \d+ ms",
        re.IGNORECASE,
    ),
    "api_timeout": re.compile(r"api.*timed out|timed out.*api", re.IGNORECASE),
    "unauthorized": re.compile(r"\b401\b.*unauthorized|unauthorized.*\b401\b", re.IGNORECASE),
    "backend_exited": re.compile(r"(?:primary )?backend process (?:had )?exited", re.IGNORECASE),
    "connected": re.compile(r"\bconnected\b", re.IGNORECASE),
}

STALE_SIGNALS = {
    "gateway_ensure_timeout",
    "gateway_deadline",
    "stale_endpoint",
    "ticket_timeout",
    "websocket_timeout",
    "api_timeout",
    "unauthorized",
    "backend_exited",
}

_SECRET = re.compile(
    r"(?i)\b(bearer|token|api[_-]?key|password|secret)\b(\s*[:=]\s*|\s+)\S+"
)


@dataclass(frozen=True)
class Diagnosis:
    """A bounded, evidence-backed next action. Never an executed repair."""

    state: str
    action: str
    signals: tuple[str, ...]
    evidence: tuple[str, ...]
    exit_code: int


def _redact(line: str) -> str:
    return _SECRET.sub(r"\1\2[redacted]", line.strip())[:240]


def diagnose(log_text: str) -> Diagnosis:
    """Classify log text; update-in-progress always wins over stale signals."""
    found: list[str] = []
    evidence: list[str] = []
    for name, pattern in SIGNALS.items():
        match = pattern.search(log_text)
        if match:
            found.append(name)
            line = next(
                (ln for ln in log_text.splitlines() if pattern.search(ln)),
                match.group(0),
            )
            evidence.append(f"{name}: {_redact(line)}")

    stale = [name for name in found if name in STALE_SIGNALS]

    if "update_in_progress" in found:
        return Diagnosis(
            state="UPDATE_IN_PROGRESS",
            action=(
                "Wait for the updater to finish and relaunch the app itself. "
                "Do not reopen, restart, or kill gateway processes during the update."
            ),
            signals=tuple(found),
            evidence=tuple(evidence),
            exit_code=3,
        )
    if len(stale) >= 2:
        return Diagnosis(
            state="STALE_GATEWAY_SUSPECTED",
            action=(
                "Close the app normally once, verify no app-owned backend process "
                "remains (identify it by executable path, never by python.exe alone), "
                "then reopen once. Escalate with this report if it repeats; do not "
                "add a second process supervisor around the gateway."
            ),
            signals=tuple(found),
            evidence=tuple(evidence),
            exit_code=2,
        )
    if "connected" in found and not stale:
        return Diagnosis(
            state="HEALTHY",
            action="No action. The gateway connected and no stale signals are present.",
            signals=tuple(found),
            evidence=tuple(evidence),
            exit_code=0,
        )
    return Diagnosis(
        state="UNKNOWN",
        action=(
            "Escalate to a human with the full log. One weak signal is not enough "
            "evidence to restart anything."
        ),
        signals=tuple(found),
        evidence=tuple(evidence),
        exit_code=4,
    )


def main(argv: list[str] | None = None) -> int:
    """CLI: read a log file (or stdin with '-') and print the diagnosis."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", help="Path to a Hermes desktop log, or '-' for stdin")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    args = parser.parse_args(argv)

    text = sys.stdin.read() if args.log == "-" else Path(args.log).read_text(
        encoding="utf-8", errors="replace"
    )
    result = diagnose(text)
    if args.json:
        print(json.dumps(asdict(result), indent=2))
    else:
        print(f"state: {result.state}")
        print(f"action: {result.action}")
        for line in result.evidence:
            print(f"evidence: {line}")
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
