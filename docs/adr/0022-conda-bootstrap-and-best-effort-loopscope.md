# ADR 0022: Conda-based local runtime bootstrap and best-effort LoopScope observability

Status: Accepted, retrospective, inferred 2026-12-23
Date: 2026-12-23
Owners: Nicolas Cravino / sw30labs

## Context

Nightshift runs locally on the operator's Mac alongside other SW30 Labs projects that standardize on Conda environments, and streams live Ralph-loop telemetry to LoopScope on `127.0.0.1:7788`. However, LoopScope is an optional external package installed from GitHub, port `:7788` may already be busy, and sequential bags run multiple nights back-to-back in one process. Installing or binding observability must never block tests, offline demo mode, or overnight execution.

## Decision

Standardize local bootstrap on Conda and make LoopScope observability best-effort with a stdlib fallback and single-port bag ownership:

- **Conda bootstrap (`setup_and_run.sh`)**: Create or reuse a named Conda environment (`NIGHTSHIFT_CONDA_ENV`, default `nightshift`, Python 3.11) via `conda create` + `conda run` instead of `python -m venv`. Manage stale `nightshift serve` processes by matching `pgrep` results filtered to `python*` / `conda` executables only, refusing to kill unrelated port holders.
- **Best-effort LoopScope install and fallback (`src/nightshift/observe.py`)**: `setup_and_run.sh` installs `git+https://github.com/sw30labs/loopscope.git` as best-effort (warning and continuing on network failure). At runtime, `observe.py` imports `loopscope` optionally and falls back to `FallbackRalphLoop` + a stdlib HTTP/JSONL server (`FALLBACK_HTML`) writing events to JSONL. If `:7788` is busy, `observe.start` survives without crashing the night.
- **Single-port ownership across sequential bags**: `run_bag` (`src/nightshift/bag.py`) starts `:7788` once with `~/.nightshift/bag-events.jsonl`, sets `observe=False` on inner `run_night` calls so inner nights publish to the same bus instead of stealing the port, and calls `stop_active()` in `finally` so subsequent runs can rebind cleanly.

## Consequences

### Positive
- Matches the house Conda convention across SW30 Labs repos on the operator's Mac.
- Offline machines, CI/pytest runs, and busy-port environments still execute full nights and produce replayable JSONL event logs.
- A sequential bag presents one unified LoopScope dashboard instead of port conflicts between night 1 and night 2.

### Negative
- `setup_and_run.sh` requires Conda to be installed (`conda` on PATH or in standard Miniconda/Miniforge/Anaconda locations) and does not provide a `venv` fallback.
- When LoopScope is unavailable, the fallback HTML view is a minimal raw-JSON event viewer rather than the full LoopScope UI.

## Alternatives considered

- **Python `venv` in `setup_and_run.sh`**: Replaced in commit `105f43b6` to match the house Conda convention across sibling repos.
- **Make `loopscope` a required `pyproject.toml` dependency**: Rejected so offline installs, tests, and bare Python environments work with only `langgraph` as a runtime dependency.
- **Restart LoopScope per inner night in a bag**: Rejected in commits `c8780bf7` and `7964653d` so the outer bag owns one continuous LoopScope constellation on `:7788`.

## Evidence

- `setup_and_run.sh` — `find_conda`, `conda_env_exists`, `deck_pids`, `stop_stale_decks`, `assert_port_ours_or_free`, best-effort `loopscope` pip install.
- `pyproject.toml` — minimal runtime dependency list (`langgraph>=0.2` only; `loopscope` omitted).
- `src/nightshift/observe.py` — `_try_loopscope`, `FallbackRalphLoop`, `FALLBACK_HTML`, `start`, `stop_active`.
- `src/nightshift/bag.py` — outer `observe_start` on `bag-events.jsonl`, inner `observe=False`, `finally: stop_active()`.
- `tests/test_observe_bind.py`, `tests/test_setup_help.py`, `tests/test_bag_run.py`.
- Commit `105f43b6` ("setup_and_run.sh: bootstrap a conda env, not venv"), commit `c8780bf7` ("Observe stop_active plus a fresh EventBus so night 2 gets :7788"), commit `7964653d` ("bag: outer Ralph select -> night -> forum on one LoopScope"), commit `8c1c19d4`.

## Rationale

- Stated: house convention is Conda; LoopScope is best-effort and degrades to JSONL; outer bag owns `:7788` so inner nights do not steal the port.
- (inferred) Filtering `deck_pids` by executable name (`python*`/`conda`) prevents `setup_and_run.sh stop` from accidentally killing editors or shells whose command line mentions the script.
