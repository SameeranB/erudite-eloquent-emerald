"""Tests for the JSONL log validator (validate_log.py).

Asserts the validator PASSES clean fixtures and FLAGS each known bug class:
  - dup-key   (PARSE layer, via analyze.iter_events drops)
  - prio out of range (SCHEMA layer, MOVE.prio max)
  - missing field   (SCHEMA layer, DMG required)
Plus a real-capture regression gate over the committed socket_real.log snapshot.
"""

import glob
import os

import pytest

import validate_log
from validate_log import DUP_KEY, SCHEMA, UNKNOWN_EV


def _validate(read_log, name, validators):
    return validate_log.validate_lines(read_log(name), validators=validators)


# --- clean fixtures pass ----------------------------------------------------
def test_clean_passes(read_log, validators):
    issues, stats = _validate(read_log, "clean.jsonl", validators)
    assert issues == []
    assert stats["total_issues"] == 0
    assert stats["events"] == 22
    assert stats["events"] == stats["lines"]  # every line is a clean event


# --- dup-key (parse layer) --------------------------------------------------
def test_dupkey_flagged(read_log, validators):
    issues, stats = _validate(read_log, "dupkey.jsonl", validators)
    dups = [i for i in issues if i.cls == DUP_KEY]
    assert len(dups) == 1
    assert dups[0].ev == "TURN"
    assert dups[0].t == 1          # salvaged turn number from the raw line
    assert dups[0].lineno == 1
    # the second (clean) TURN line parses fine -> exactly 1 event, 0 schema issues
    assert stats["events"] == 1
    assert stats["schema_violations"] == 0


def test_dupkey_is_parse_layer_not_schema(read_log, validators):
    """JSON Schema can never see dup keys; the flag must come from the parse layer."""
    issues, _ = _validate(read_log, "dupkey.jsonl", validators)
    assert all(i.cls != SCHEMA for i in issues if i.lineno == 1)
    assert any(i.cls == DUP_KEY for i in issues)


# --- garbage prio (schema layer, range) -------------------------------------
def test_garbage_prio_flagged(read_log, validators):
    issues, _ = _validate(read_log, "garbage_prio.jsonl", validators)
    prio_errs = [i for i in issues if i.cls == SCHEMA and i.ev == "MOVE"
                 and i.path == "$.prio"]
    assert len(prio_errs) == 1
    assert "maximum of 5" in prio_errs[0].message
    # the second MOVE has prio=0 (valid) -> no issue on it
    assert all(i.lineno != 2 for i in issues)


# --- missing fields (schema layer, required) --------------------------------
def test_missing_fields_flagged(read_log, validators):
    issues, _ = _validate(read_log, "missing_fields.jsonl", validators)
    line1 = [i for i in issues if i.lineno == 1 and i.cls == SCHEMA]
    msgs = " ".join(i.message for i in line1)
    assert "'eff' is a required property" in msgs
    assert "'dmg' is a required property" in msgs
    # line 2 supplies eff+dmg+ko -> clean
    assert all(i.lineno != 2 for i in issues)


# --- robustness sweep over every fixture log --------------------------------
@pytest.mark.parametrize("logname", sorted(
    os.path.basename(p) for p in glob.glob(
        os.path.join(os.path.dirname(__file__), "fixtures", "logs", "*"))))
def test_validator_never_crashes(read_log, validators, logname):
    issues, stats = validate_log.validate_lines(read_log(logname), validators=validators)
    assert isinstance(issues, list)
    assert stats["total_issues"] == len(issues)


# --- real-capture regression gate -------------------------------------------
def test_real_socket_log_known_classes(read_log, validators):
    """Locks the CURRENT known-bug set in the committed real snapshot.

    Real capture (8 dup-key TURN lines + 25 garbage-prio MOVE lines) and nothing
    else. This test flips green-er as the mod fixes the active-map / prio-offset
    bugs -- a useful regression gate.
    """
    issues, stats = _validate(read_log, "socket_real.log", validators)

    dups = [i for i in issues if i.cls == DUP_KEY]
    prio = [i for i in issues if i.cls == SCHEMA and i.path == "$.prio"]
    other_schema = [i for i in issues if i.cls == SCHEMA and i.path != "$.prio"]
    unknown = [i for i in issues if i.cls == UNKNOWN_EV]

    # every dropped TURN line is a dup-key flag
    assert len(dups) == 8
    assert all(i.ev == "TURN" for i in dups)

    # every garbage prio is flagged, one per MOVE event
    assert len(prio) == 25
    assert all("greater than the maximum of 5" in i.message for i in prio)

    # NO SURPRISES: the only known bug classes today are dup-key + garbage-prio.
    assert other_schema == [], "unexpected schema violations: %s" % (
        [(i.lineno, i.ev, i.path, i.message) for i in other_schema])
    assert unknown == [], "unexpected unknown-ev: %s" % (
        [(i.lineno, i.ev) for i in unknown])

    assert stats["events"] == 77  # 2 START + 38 DMG + 10 SWITCH + 25 MOVE + 2 FAINT


# --- CLI strict / non-strict exit contract ----------------------------------
def test_cli_nonstrict_exits_zero_on_real_log(socket_real_path):
    assert validate_log.main([socket_real_path]) == 0


def test_cli_strict_exits_nonzero_on_real_log(socket_real_path):
    assert validate_log.main([socket_real_path, "--strict"]) == 1


def test_cli_strict_exits_zero_on_clean(logs_dir):
    assert validate_log.main([os.path.join(logs_dir, "clean.jsonl"), "--strict"]) == 0
