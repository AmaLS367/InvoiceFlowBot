from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

pytestmark = pytest.mark.regression
PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def cli_env(tmp_path):
    return {
        **os.environ,
        "BOT_TOKEN": "test-token",
        "INVOICE_DB_PATH": str(tmp_path / "cli.sqlite"),
        "INVOICEFLOW_USER_ID": "101",
    }


def test_cli_initializes_db_outside_checkout(tmp_path, cli_env) -> None:
    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "cli.py"), "show", "--json"],
        cwd=tmp_path,
        env=cli_env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)["code"] == "NO_DRAFT"


@pytest.mark.parametrize("args, exit_code", [(["--help"], 0), (["show", "--json"], 2)])
def test_cli_runs_without_telegram_token(tmp_path, cli_env, args, exit_code) -> None:
    cli_env.pop("BOT_TOKEN")
    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "cli.py"), *args],
        cwd=tmp_path,
        env=cli_env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == exit_code, result.stderr
    if args == ["--help"]:
        assert "InvoiceFlow CLI" in result.stdout
    else:
        assert json.loads(result.stdout)["code"] == "NO_DRAFT"


def test_telegram_entry_point_still_requires_token(tmp_path, cli_env) -> None:
    cli_env.pop("BOT_TOKEN")
    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "bot.py")],
        cwd=tmp_path,
        env=cli_env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 1
    assert "BOT_TOKEN is not set" in result.stderr
    assert not Path(cli_env["INVOICE_DB_PATH"]).exists()


def test_installed_cli_wheel_includes_working_migrations(tmp_path, cli_env) -> None:
    source = tmp_path / "source"
    source.mkdir()
    shutil.copytree(
        PROJECT_ROOT / "backend", source / "backend", ignore=shutil.ignore_patterns("__pycache__")
    )
    for name in ("pyproject.toml", "README.md", "LICENSE", "NOTICE", "bot.py", "cli.py"):
        shutil.copy2(PROJECT_ROOT / name, source / name)

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--no-build-isolation",
            "--wheel-dir",
            str(tmp_path),
            str(source),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr

    installed = tmp_path / "installed"
    with ZipFile(next(tmp_path.glob("invoiceflowbot-*.whl"))) as wheel:
        wheel.extractall(installed)
    cli_env["PYTHONPATH"] = str(installed)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from importlib.metadata import distribution; "
            "entry = distribution('invoiceflowbot').entry_points['invoiceflow']; entry.load()()",
            "show",
            "--json",
        ],
        cwd=tmp_path,
        env=cli_env,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 2, result.stderr
    assert json.loads(result.stdout)["code"] == "NO_DRAFT"
