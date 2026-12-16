"""Shell-form host checks: quoted pytest text is data, real invocations are not.

The addopts strip is a safety contract (README, ADR 0013): a host pytest always
runs with -o addopts= so a pytest.ini --cov cannot kill a check. The same
contract must not reach into quoted text -- a check that echoes the word pytest,
or carries a Python snippet in -c "...", must come back byte-identical there.
"""

from __future__ import annotations

import shlex
import sys
from pathlib import Path

from nightshift.host import (
    _mask_shell_text,
    argv_for,
    needs_shell,
    rewrite_shell_command,
    run_check,
)
from nightshift.models import Upgrade

INTERP = shlex.quote(sys.executable)
FLAGS = "-o addopts= -rA"


def _quoted(cmd: str) -> str:
    """The command with every quoted string blanked: what is left is real tokens."""
    return " ".join(_mask_shell_text(cmd).split())


def _real_pytest(cmd: str) -> int:
    return _quoted(cmd).count(f"{INTERP} -m pytest {FLAGS}")


def _quoted_pytest(cmd: str) -> int:
    return _quoted(cmd).count("pytest")


# --- quoted text is left alone -------------------------------------------------------


def test_quoted_pytest_text_is_not_rewritten():
    cmd = "echo 'pytest tests/test_x.py -q' && pytest tests/test_x.py -q"
    out = rewrite_shell_command(cmd, None)
    assert out.startswith("echo 'pytest tests/test_x.py -q' && ")
    assert out.endswith(f"{INTERP} -m pytest {FLAGS} tests/test_x.py -q")
    assert _real_pytest(out) == 1
    assert _quoted_pytest(out) == 1  # the echo'd copy is masked; only the real call counts


def test_double_quoted_pytest_text_is_not_rewritten():
    cmd = 'echo "run pytest tests/test_x.py -q" ; pytest tests/test_x.py -q'
    out = rewrite_shell_command(cmd, None)
    assert out.startswith('echo "run pytest tests/test_x.py -q" ; ')
    assert _real_pytest(out) == 1
    assert _quoted_pytest(out) == 1


def test_pytest_inside_python_c_is_not_rewritten():
    cmd = 'python -c "import pytest; pytest.main([\'tests/test_x.py\'])" && pytest tests/test_x.py -q'
    out = rewrite_shell_command(cmd, None)
    assert 'python -c "import pytest; pytest.main([\'tests/test_x.py\'])"' in out
    assert "addopts=" not in out.split("&&")[0]
    assert _real_pytest(out) == 1


def test_quoted_pytest_word_alone_is_left_untouched():
    cmd = "echo 'pytest' && echo done"
    out = rewrite_shell_command(cmd, None)
    assert out == cmd
    assert "addopts=" not in out


def test_masking_blanks_quotes_and_keeps_offsets():
    cmd = "echo 'a pytest b' ; pytest x"
    masked = _mask_shell_text(cmd)
    assert len(masked) == len(cmd)
    assert masked[:4] == "echo"
    assert masked[5:17] == " " * 12  # the quoted string, quotes included, is blanked
    assert masked.endswith("; pytest x")  # the real token stays visible


# --- real invocations still get the strip --------------------------------------------


def test_bare_pytest_still_gets_addopts_strip():
    cmd = "pytest tests/test_x.py -q"
    out = rewrite_shell_command(cmd, None)
    assert out == f"{INTERP} -m pytest {FLAGS} tests/test_x.py -q"


def test_python_m_pytest_still_gets_addopts_strip():
    cmd = "python -m pytest tests/test_x.py -q && echo ok"
    out = rewrite_shell_command(cmd, None)
    assert out == f"{INTERP} -m pytest {FLAGS} tests/test_x.py -q && echo ok"


def test_every_real_invocation_in_a_compound_check_gets_the_strip():
    cmd = (
        "echo 'pytest a' && pytest tests/test_a.py -q ; "
        'python -m pytest tests/test_b.py -q || echo "pytest b"'
    )
    out = rewrite_shell_command(cmd, None)
    assert _real_pytest(out) == 2
    assert _quoted_pytest(out) == 2
    assert out.count("addopts=") == 2


def test_quoted_test_path_does_not_block_the_strip():
    cmd = 'pytest "tests/test_x.py::test_add" -q && echo ok'
    out = rewrite_shell_command(cmd, None)
    assert out == f'{INTERP} -m pytest {FLAGS} "tests/test_x.py::test_add" -q && echo ok'


def test_argv_form_is_unchanged_by_the_shell_hardening():
    parts = argv_for("pytest tests/test_x.py -q", None)
    assert parts[:3] == [sys.executable, "-m", "pytest"]
    assert "-o" in parts and "addopts=" in parts and "-rA" in parts


# --- end to end: the rewritten command really runs ------------------------------------


def test_run_check_strips_addopts_and_keeps_quoted_text(tmp_path: Path):
    (tmp_path / "pytest.ini").write_text("[pytest]\naddopts = --cov=nightshift\n", encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_x.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    cmd = "echo 'pytest tests/test_x.py -q' && pytest tests/test_x.py -q"
    assert needs_shell(cmd) is True
    result = run_check(tmp_path, Upgrade(1, "quoted pytest", cmd, ["test_x.py"]), timeout=120)
    assert result.ok is True, result.output
    assert "1 passed" in result.output
    assert "--cov" not in result.output
    assert "pytest tests/test_x.py -q" in result.output  # the echo'd copy, verbatim
