"""Shared pytest fixtures for the telemetry analyzer/validator suite.

Puts the analyzer's directory (the parent of tests/) on sys.path so the suite
imports `analyze` and `validate_log` whether run from tools/telemetry_analyzer/
or the repo root (matches the `python -m pytest` invocation that adds CWD).
"""

import io
import os
import sys
import json
import contextlib

import pytest

TOOL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TOOL_DIR not in sys.path:
    sys.path.insert(0, TOOL_DIR)

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
LOGS_DIR = os.path.join(FIXTURES, "logs")
EXPECTED_DIR = os.path.join(FIXTURES, "expected")


@pytest.fixture(scope="session")
def logs_dir():
    return LOGS_DIR


@pytest.fixture(scope="session")
def expected_dir():
    return EXPECTED_DIR


@pytest.fixture(scope="session")
def socket_real_path():
    return os.path.join(LOGS_DIR, "socket_real.log")


@pytest.fixture
def read_log():
    """Return a function: name -> list[str] lines from fixtures/logs/<name>."""
    def _read(name):
        with open(os.path.join(LOGS_DIR, name), "r", encoding="utf-8") as f:
            return f.read().splitlines()
    return _read


@pytest.fixture(scope="session")
def validators():
    """Built-once jsonschema validators (one Draft202012Validator per event)."""
    import validate_log
    return validate_log._load_validators()


@pytest.fixture
def run_analyzer():
    """Invoke analyze.main(argv) capturing stdout; with --json, parse and return it."""
    import analyze

    def _run(argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = analyze.main(argv)
        out = buf.getvalue()
        parsed = json.loads(out) if "--json" in argv else None
        return rc, out, parsed
    return _run
