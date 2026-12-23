# ADR 0020: Anti-test-deletion guard, turn-budget job rotation, and structured turn tape

Status: Accepted, retrospective, inferred 2026-12-23
Date: 2026-12-23
Owners: Nicolas Cravino / sw30labs

## Context

In an autonomous host-check loop, three failure modes undermine overnight productivity and trust: (1) a writer can make a failing pytest check exit 0 by deleting, renaming, or skipping the failing test rather than fixing the underlying bug; (2) a stubborn job can consume all `max_turns` while easier upgrades in the frozen brief never get a turn; and (3) without a structured per-turn audit log, morning review cannot tell why a job stalled, what was reverted, or where wall-clock time went.

## Decision

Add three deterministic loop-integrity controls in `src/nightshift/graph.py`, `src/nightshift/runner.py`, and `src/nightshift/cli.py`:

- **Anti-test-deletion guard (`job_red_ids` / `required_ids`)**: When a job's pytest check fails with explicit node IDs (`file::test_name`), `critic_score` records those failing node IDs in `job_red_ids[upgrade_id]`. On subsequent turns, `apply_host_truth` refuses to mark that job `done` even if pytest exits 0 unless every recorded failing node ID appears in `PASSED` output (logging `green but tests vanished` in `refused`).
- **Turn-budget job rotation (`pick_job`)**: Instead of hammering `remaining[0]` until voided or `max_turns`, `pick_job` selects the open upgrade minimizing `(turns_on_job // job_turns, upgrade.id)` (default `NIGHTSHIFT_JOB_TURNS=4`), rotating stuck jobs behind untouched upgrades. LoopScope stall detection tracks a composite `_open_work` signal (`1000 * remaining + min(999, failed_tests)`) so reducing failing test count resets the stall counter even before a job finishes.
- **Structured turn tape (`.nightshift/turns.jsonl`)**: Persist one JSONL record at freeze (`turn: 0, kind: "freeze"`) and one per turn with timestamps, `upgrade_id`, written/refused/reverted paths, `compile_errors`, check exit code and failure fingerprint, `done_ids_after`, `void`, short commit SHA, and per-node elapsed seconds. Expose it via `nightshift turns [--branch ...] [--json]` with automated repeated-failure stall reporting.

## Consequences

### Positive
- Prevents reward hacking via test deletion or deselection on pytest-backed upgrades.
- Ensures one hard upgrade cannot starve the rest of the brief, while still giving each job a contiguous multi-turn budget to iterate with feedback.
- Gives the operator an auditable, branch-committed replay (`nightshift turns`) without scraping free-form logs.

### Negative
- If a legitimate fix intentionally renames or removes an obsolete failing pytest node ID, `job_red_ids` will block automatic `done` marking for that turn/job.
- Rotating away from a partially progressed job after `job_turns` leaves its partial commits on the branch while another job runs (though scoped to its `paths[]`).

## Alternatives considered

- **Strict FIFO execution of `remaining[0]` only**: Replaced in commit `f50ce9a4` because a single hard job could burn the entire night's turn budget before easier jobs were attempted.
- **Exit-code-only pytest verification**: Strengthened with `-rA` and `parse_pytest` node-ID tracking so deleted/skipped tests cannot produce a false green (inferred).
- **Human-only markdown summary without JSONL tape**: Rejected because structured per-turn telemetry is needed for stall diagnosis, `nightshift turns`, and live deck rendering.

## Evidence

- `src/nightshift/graph.py` — `pick_job`, `job_red_ids`, `apply_host_truth(..., required_ids=)`, `TURNS_REL`, `append_turn_row`, `load_turns`, `fail_fingerprint`, `bump_fail_streak`.
- `src/nightshift/host.py` — `_inject_pytest_flags` (inserting `-rA` alongside `-o addopts=`), `parse_pytest`.
- `src/nightshift/runner.py` — `_open_work`, freeze row in `persist_brief`.
- `src/nightshift/cli.py` — `cmd_turns` (stall summary and `git show <branch>:.nightshift/turns.jsonl`).
- `src/nightshift/config.py` — `job_turns` (`NIGHTSHIFT_JOB_TURNS`, default 4), `stall_after` (default 8).
- `tests/test_job_rotation.py`, `tests/test_job_done_streak.py`, `tests/test_host_check.py`, `tests/test_turns_tape.py`.
- Commit `83ddc01f` ("graph: current-job done only; three identical fails void"), commit `f50ce9a4` ("rotate stuck jobs ... turns").

## Rationale

- Stated: rotate stuck jobs, record structured turn tape for `nightshift turns`, and require previously failing pytest node IDs to pass rather than vanish.
- (inferred) Combining `-rA` node-ID verification with turn-budget rotation makes the host-truth contract resilient against both writer shortcuts and single-job starvation.
