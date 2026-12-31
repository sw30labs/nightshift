# Nightshift — 2026-12-16

**2 of 2 landed · 0 void · 0 open — brief exhausted**

**Repo:** `/Users/spider/REPOS/nightshift`
**Branch:** `night/2026-12-16`
**Halt:** remaining_zero
**Remaining:** 0
**Base:** main @ 4c67a7a
**Main:** main @ 4c67a7a (unchanged)
**Host python:** /Users/spider/miniconda3/envs/nightshift/bin/python (conda env: dir name)

## Frozen brief

- **#1 [done]** Add a sequential-bag regression test: run_bag runs targets one at a time in plan order, uses brief_size=2 in portfolio mode, and records accepted/rejected outcomes in bag.json
  - check: `python -m pytest tests/test_bag_sequential.py -q`
  - paths: tests/test_bag_sequential.py, src/nightshift/bag.py
  - note: landed turn 1
  - turns: 1
  - commits: d3429ef
- **#2 [done]** Harden the previously attempted shell-form pytest addopts check: quoted 'pytest' text is left alone, while real pytest invocations still get -o addopts=
  - check: `python -m pytest tests/test_host_shell_addopts_quoted.py -q`
  - paths: tests/test_host_shell_addopts_quoted.py, src/nightshift/host.py
  - note: landed turn 3
  - turns: 2
  - commits: 079c325, 13b9699

## Voided / skipped-as-duplicate

- none

## What changed

```
079c325 nightshift: turn 3 — Edit only src/nightshift/host.py and tests/test_host_shell_addopts_quote
13b9699 nightshift: turn 2 — In src/nightshift/host.py make the shell-form pytest addopts injection q
d3429ef nightshift: turn 1 — In tests/test_bag_sequential.py (and only src/nightshift/bag.py if the b
31a9fda nightshift: freeze brief (2 upgrades)
```

```
src/nightshift/host.py                  |  21 +++-
 tests/test_bag_sequential.py            | 163 ++++++++++++++++++++++++++++++++
 tests/test_host_shell_addopts_quoted.py | 137 +++++++++++++++++++++++++++
 3 files changed, 316 insertions(+), 5 deletions(-)
```

`git diff 4c67a7a...night/2026-12-16 -- . ':!.nightshift'`

## Land it

- merge: `git checkout main && git merge --no-ff night/2026-12-16`
- cherry-pick keepers: `git cherry-pick d3429ef 13b9699 079c325`
- drop: `git branch -D night/2026-12-16`
- `.nightshift/ledger.json` rides along on merge

## What the critic refused

- turn 1
  - Upgrade 1 host check passed: 3 tests passed.
  - Only tests/test_bag_sequential.py was written, which is within current_job_paths.
  - Upgrade 2 is not the current job and its check failed, so it is not passed.
- turn 2
  - Upgrade 2 host check failed: python -m pytest tests/test_host_shell_addopts_quoted.py -q exited 1 with 6 failed, 5 passed.
  - The failures show _mask_shell_text still leaves unquoted pytest tokens visible and the rewrite misses real invocations; test_run_check also fails on the test's command path.
  - Only src/nightshift/host.py and tests/test_host_shell_addopts_quoted.py were written, both within current_job_paths; no out-of-scope project files to revert.
  - Upgrade 1 is already done and is not the current job; its passing check does not make upgrade 2 pass.
- turn 3
  - Upgrade 2 host check passed: python -m pytest tests/test_host_shell_addopts_quoted.py -q exited 0 with 11 passed.
  - The writer's recorded writes are src/nightshift/host.py and tests/test_host_shell_addopts_quoted.py, both within current_job_paths.
  - The .nightshift/brief.json and .nightshift/turns.jsonl changes are harness bookkeeping, not writer project-body edits.
  - No out-of-scope project files need reverting.

## Owner portfolio priority (scope for this night)
{
  "id": "nightshift",
  "group": "Focus",
  "allocation": 15,
  "night": "Start with one target and two checkable jobs per night. Produce branch, test log, summary and accepted/rejected outcome; run sequentially on shared hardware.",
  "human": "Review accepted outcomes and log minutes spent specifying, reviewing and repairing. Choose tasks by portfolio priority, not repository recency alone.",
  "gate": "Over two weeks, require positive net human time saved and no material scope violation. Count failed and abandoned runs. Pause expansion if review backlog exceeds one morning session.",
  "amend": "Designate as a cross-cutting Research Engine flagship for internal capacity, while keeping commercial ambition conditional. Limit self-improvement so the engine does not consume the lab.",
  "source": "https://raw.githubusercontent.com/sw30labs/.github/main/docs/porter-data.json",
  "sha256": "95865d11218bbec9f727a45e0c30b9faf42c28abebf2a318066b96fa01e6750c",
  "assessment_date": "2026-09-06",
  "selection_reason": "lowest attempted-nights / allocation; highest allocation breaks ties"
}
Choose only small host-checkable work advancing the night objective above. Do not substitute generic cleanup, add scope, change allocations, or execute the human/gate work. If prerequisite decisions are missing, halt with a concrete blocker. Porter pressure scores are market context, not execution rankings. TwinOps is background memory, not authority to override current owner priorities.
