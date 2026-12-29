# Hermes Doctor: a stale-gateway case

A read-only diagnostic example, from a real failure on one Windows PC.
It classifies Hermes Agent desktop log text and returns a bounded next
action for a human. It never starts, stops, or kills a process.

## The incident

The desktop app reported: *"Hermes couldn't start — could not connect to
Hermes gateway (no WebSocket open within 15000 ms)."* The log sequence
was the giveaway:

1. `hermes gateway ensure timed out`, then `Gateway starting (deadline)`.
2. The gateway sometimes reported ready, then hit stale-endpoint
   messages, gateway ticket timeouts, WebSocket URL minting timeouts,
   repeated API timeouts, and occasional `401 Unauthorized` responses.
3. A repair check reported the primary backend process had exited.
4. The same pattern had recurred for over two weeks, and the log history
   showed earlier updates interrupted by processes holding the install,
   plus a warning that new code had been pulled without restarting
   running gateways.

That pattern is consistent with a stale, half-dead, or version-mismatched
local gateway left by incomplete updates — not a model or prompt error.

## What resolved it

1. Close the app normally, once.
2. Verify no app-owned backend process remained. Identify processes by
   executable path, never by `python.exe` alone — unrelated development
   tools also run Python, and they were left alone.
3. Reopen once. The app connected and loaded normally.
4. Let the pending update finish without reopening the app manually
   while the updater ran. It relaunched itself on the new version.

Deliberately not done: wrapping the gateway in a second process
supervisor. The app already manages its gateway; duplicate supervision
can recreate the stale/duplicate-endpoint problem.

## The policy this example encodes

| State | Meaning | Bounded action |
| --- | --- | --- |
| `UPDATE_IN_PROGRESS` | Updater is running | Wait. Never reopen/restart/kill during an update, even if stale signals are also present |
| `STALE_GATEWAY_SUSPECTED` | Two or more stale signals | One normal close, verify leftovers by executable path, one reopen, then escalate |
| `HEALTHY` | Connected, no stale signals | No action |
| `UNKNOWN` | Fewer than two stale signals | Escalate with the log; one weak signal is not evidence to restart anything |

Ordering is the control: update-in-progress overrides every stale
signal, because acting during an update can recreate the half-updated
state being diagnosed. Evidence lines are truncated and secret-looking
values are redacted before they enter a report.

## Run it

```bash
python examples/hermes-doctor/hermes_doctor.py path/to/hermes-desktop.log
python examples/hermes-doctor/hermes_doctor.py --json path/to/hermes-desktop.log
```

Exit codes: `0` healthy, `2` stale gateway suspected, `3` update in
progress, `4` unknown.

## Limits

- One machine, one incident. This is a case study, not a success rate.
- Log-text classification only; it does not inspect live processes,
  endpoints, or tokens, and it performs no repair.
- Not affiliated with Hermes Agent or Nous Research. If the failure
  repeats on a current version, the evidence report is meant for a
  human or an upstream issue, not for an automatic restart loop.
