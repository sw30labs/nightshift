"""Sequential-bag regression: run_bag walks a frozen plan one target at a time.

Covers the three contracts the bag depends on and nothing else:
  * targets run sequentially, in plan order, with exactly one "running" row;
  * portfolio mode (a plan carrying priorities) hands every night brief_size=2;
  * bag.json keeps each target's accepted/rejected outcome, which is what
    bag_exit_code reads.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from nightshift.bag import BagPlan, BagTarget, bag_exit_code, load_bag, run_bag
from nightshift.config import Settings
from nightshift.demo import seed_widget
from nightshift.runner import NightReport


def _settings(ns_home: Path, roots: list[Path]) -> Settings:
    return Settings(
        mock=True,
        observe=False,
        home=ns_home,
        roots=list(roots),
        max_turns=4,
        stall_after=4,
        check_timeout=30,
        push=False,
        halt_at="06:00",
        now_fn=lambda: datetime(2026, 9, 4, 2, 0),
    )


def _plan(repos: list[Path], *, priorities: dict | None = None) -> BagPlan:
    """A frozen plan built by hand: run_bag must not reorder it."""
    return BagPlan(
        bag_id="b-20260904-sequential",
        targets=[
            BagTarget(
                path=repo,
                name=repo.name,
                repo_id=repo.name,
                role="portfolio",
                cmm_level=0,
                last_commit_unix=0,
            )
            for repo in repos
        ],
        skipped=[],
        size=len(repos),
        skip_meta=True,
        meta_last=False,
        priorities=priorities or {},
    )


def _report(repo: Path, *, remaining_count: int) -> NightReport:
    accepted = remaining_count == 0
    return NightReport(
        repo=repo,
        branch=f"night/2026-09-04-{repo.name}",
        main_ref="main",
        main_sha="abc1234",
        remaining_count=remaining_count,
        halt_reason="remaining_zero" if accepted else "max_turns",
        main_untouched=True,
    )


def test_run_bag_runs_targets_one_at_a_time_in_plan_order(tmp_path, ns_home, monkeypatch):
    repos = [seed_widget(tmp_path / name) for name in ("alpha", "beta", "gamma")]
    settings = _settings(ns_home, [tmp_path])
    plan = _plan(repos)
    order: list[str] = []
    states: list[list[str]] = []
    indexes: list[int] = []

    def fake_run(repo, night_settings, *, explicit=True, allow_self_bag=False):
        order.append(Path(repo).name)
        assert allow_self_bag is True
        assert night_settings.bag_id == plan.bag_id
        bag = load_bag(ns_home)
        states.append([row["state"] for row in bag["targets"]])
        indexes.append(bag["current_index"])
        return _report(Path(repo), remaining_count=0)

    monkeypatch.setattr("nightshift.runner.run_night", fake_run)
    result = run_bag(plan, settings)

    assert order == [target.name for target in plan.targets] == ["alpha", "beta", "gamma"]
    # exactly one target is ever "running", and every earlier one is already done
    assert states == [
        ["running", "queued", "queued"],
        ["done", "running", "queued"],
        ["done", "done", "running"],
    ]
    assert indexes == [0, 1, 2]
    assert result["state"] == "done"
    assert [row["state"] for row in result["targets"]] == ["done"] * 3
    assert bag_exit_code(result) == 0


def test_portfolio_mode_passes_brief_size_two_to_every_night(tmp_path, ns_home, monkeypatch):
    repos = [seed_widget(tmp_path / name) for name in ("alpha", "beta")]
    settings = _settings(ns_home, [tmp_path])
    settings.brief_size = 5  # the override under test has to be observable
    plan = _plan(
        repos,
        priorities={
            "source": "porter",
            "page": "portfolio-2026-09",
            "sha256": "0" * 64,
            "fetched_at": "2026-09-04T01:00:00+00:00",
        },
    )
    monkeypatch.setattr("nightshift.priorities.policy", lambda home: {"paused": False})
    monkeypatch.setattr("nightshift.priorities.record_attempt", lambda *a, **k: None)
    monkeypatch.setattr("nightshift.priorities.morning", lambda home: "# Morning Prayers\n")
    seen: list[int] = []

    def fake_run(repo, night_settings, *, explicit=True, allow_self_bag=False):
        seen.append(night_settings.brief_size)
        return _report(Path(repo), remaining_count=0)

    monkeypatch.setattr("nightshift.runner.run_night", fake_run)
    result = run_bag(plan, settings)

    assert seen == [2, 2]
    assert result["state"] == "done"
    assert (ns_home / "morning-prayers.md").read_text(encoding="utf-8") == "# Morning Prayers\n"


def test_bag_json_records_each_targets_accepted_or_rejected_outcome(tmp_path, ns_home, monkeypatch):
    repos = [seed_widget(tmp_path / name) for name in ("alpha", "beta", "gamma")]
    settings = _settings(ns_home, [tmp_path])
    plan = _plan(repos)
    remaining = {"alpha": 0, "beta": 2, "gamma": 0}

    def fake_run(repo, night_settings, *, explicit=True, allow_self_bag=False):
        return _report(Path(repo), remaining_count=remaining[Path(repo).name])

    monkeypatch.setattr("nightshift.runner.run_night", fake_run)
    result = run_bag(plan, settings)

    bag = load_bag(ns_home)
    assert [row["name"] for row in bag["targets"]] == ["alpha", "beta", "gamma"]
    assert [row["state"] for row in bag["targets"]] == ["done", "done", "done"]
    assert [row["remaining_count"] for row in bag["targets"]] == [0, 2, 0]
    assert [row["halt_reason"] for row in bag["targets"]] == [
        "remaining_zero",
        "max_turns",
        "remaining_zero",
    ]
    assert [row["branch"] for row in bag["targets"]] == [
        "night/2026-09-04-alpha",
        "night/2026-09-04-beta",
        "night/2026-09-04-gamma",
    ]
    # accepted (remaining 0) vs rejected (remaining > 0) is exactly what the exit code reads
    assert result["targets"] == bag["targets"]
    assert bag_exit_code(result) == 2
