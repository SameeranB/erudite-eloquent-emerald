"""Tests for analyze.py over fixtures.

  - golden compare: analyzer --json over clean.jsonl == committed golden
  - structural/count assertions over the real socket_real.log snapshot
  - targeted unit tests for the pure helpers (classify_eff, dedupe_types,
    _eff_multiplier / _super_effective_attacker_types, iter_events dup-key drop,
    segment_battles)
"""

import io
import os
import json
import contextlib

import pytest

import analyze

HERE = os.path.dirname(os.path.abspath(__file__))
EXPECTED = os.path.join(HERE, "fixtures", "expected")


# --- golden compare on the clean synthetic battle ---------------------------
def test_clean_aggregates_match_golden(run_analyzer, logs_dir):
    rc, _out, parsed = run_analyzer(
        [os.path.join(logs_dir, "clean.jsonl"), "--json"])
    assert rc == 0
    with open(os.path.join(EXPECTED, "clean.aggregates.json"), "r", encoding="utf-8") as f:
        golden = json.load(f)
    # `source` is a path that differs by CWD; compare everything else.
    parsed.pop("source", None)
    golden.pop("source", None)
    assert parsed == golden


def test_clean_unblocks_positioning_and_environment(run_analyzer, logs_dir):
    """The clean fixture (no dup-key TURNs) exercises the metrics the real log can't."""
    _rc, _out, parsed = run_analyzer(
        [os.path.join(logs_dir, "clean.jsonl"), "--json"])
    b = parsed["battles"][0]
    assert parsed["dropped_dupkey_lines"] == 0
    pos = b["positioning"]
    # matchup-over-time + field-time are populated (BLOCKED on real capture)
    assert [r["t"] for r in pos["matchup_over_time"]] == [1, 2, 3]
    assert pos["switch_count"] == 4
    assert len(pos["leads"]) == 4
    assert any(m["on_field_turn_count"] > 0 for m in pos["field_time_per_mon"])
    # WEATHER set-event captured (Rain Dance) -> environment presence
    env = b["environment"]
    assert len(env["weather_set_events"]) == 1
    assert env["weather_set_events"][0]["to"] == "RAIN"
    assert "RAIN" in env["weather_active_turns"]
    # coverage signal the clean data proves out
    off = b["offensive"]
    assert "Flying" in off["carried_but_not_used"]
    assert set(off["atk_types_landed_super"]) == {"Fire", "Grass"}


# --- structural / count assertions over the REAL snapshot -------------------
def test_real_log_structural(run_analyzer, socket_real_path):
    _rc, _out, parsed = run_analyzer([socket_real_path, "--json"])
    # leading partial battle (#0) + 2 START-framed battles
    assert parsed["battle_count"] == 3
    assert parsed["event_count"] == 77
    assert parsed["dropped_dupkey_lines"] == 8  # all 8 TURN lines dropped

    # DMG census across battles matches the grep census (38 total)
    total_dmg = sum(b["dmg_event_count"] for b in parsed["battles"])
    assert total_dmg == 38

    # event-count census (sum across battles)
    def _sum(key):
        return sum(b["event_counts"][key] for b in parsed["battles"])
    assert _sum("move") == 25
    assert _sum("switch") == 10
    assert _sum("faint") == 2
    assert _sum("turn") == 0                 # all real TURNs dropped (dup-key)
    assert _sum("dropped_dupkey_turns") == 8

    # exactly the two START-framed battles carry a team snapshot
    assert [b["has_start"] for b in parsed["battles"]] == [False, True, True]


def test_real_log_text_mode_runs(run_analyzer, socket_real_path):
    rc, out, _ = run_analyzer([socket_real_path])
    assert rc == 0
    assert "BATTLE #0" in out
    assert "dropped" in out.lower()


# --- targeted unit tests for pure helpers -----------------------------------
@pytest.mark.parametrize("eff,expected", [
    (0, analyze.EFF_IMMUNE),
    (0.0, analyze.EFF_IMMUNE),
    (0.5, analyze.EFF_RESISTED),
    (1, analyze.EFF_NEUTRAL),
    (1.0, analyze.EFF_NEUTRAL),
    (2, analyze.EFF_SUPER),
    (4, analyze.EFF_SUPER),
    (None, None),
    ("garbage", None),
])
def test_classify_eff(eff, expected):
    assert analyze.classify_eff(eff) == expected


def test_dedupe_types():
    assert analyze.dedupe_types(["Fire", "Fire"]) == ["Fire"]
    assert analyze.dedupe_types(["Grass", "Poison"]) == ["Grass", "Poison"]
    assert analyze.dedupe_types(["Fire", "", None, "Fire"]) == ["Fire"]
    assert analyze.dedupe_types([]) == []


def test_eff_multiplier_chart():
    # Grass vs Steel/Ground: SE on Ground (2x), NVE on Steel (0.5x) -> 1.0
    assert analyze._eff_multiplier("Grass", ["Steel", "Ground"]) == 1.0
    # Ground vs Flying: immune
    assert analyze._eff_multiplier("Ground", ["Flying"]) == 0.0
    # Fire vs Grass: 2x
    assert analyze._eff_multiplier("Fire", ["Grass"]) == 2.0


def test_super_effective_attacker_types():
    se = analyze._super_effective_attacker_types(["Water", "Water"], analyze._TYPE_CHART)
    assert {"Electric", "Grass"} <= se
    assert "Fire" not in se


def test_iter_events_drops_dupkey():
    lines = [
        '{"ev":"TURN","seq":1,"t":1,"active":{"P":{"5":2,"5":3}}}',  # dup key -> drop
        '{"ev":"DMG","seq":2,"t":1,"atk":{"side":"P","slot":0},"def":{"side":"O","slot":0},"move":{},"eff":1,"dmg":5,"ko":false}',
    ]
    drops = []
    events = list(analyze.iter_events(lines, drops=drops))
    assert len(events) == 1
    assert events[0][1]["ev"] == "DMG"
    assert len(drops) == 1
    assert drops[0]["ev"] == "TURN"
    assert drops[0]["t"] == 1


def test_segment_battles_start_resets():
    lines = [
        '{"ev":"DMG","seq":0,"t":null,"atk":{"side":"P","slot":0},"def":{"side":"O","slot":0},"move":{},"eff":1,"dmg":1,"ko":false}',
        '{"ev":"START","seq":0,"t":null,"rule":"DOUBLE","weather":"NONE","terrain":"NONE","teams":{"P":[],"O":[]}}',
        '{"ev":"DMG","seq":1,"t":null,"atk":{"side":"P","slot":0},"def":{"side":"O","slot":0},"move":{},"eff":1,"dmg":1,"ko":false}',
    ]
    events = list(analyze.iter_events(lines))
    battles, warnings = analyze.segment_battles(events)
    # leading DMG -> implicit partial battle #0; START opens battle #1
    assert len(battles) == 2
    assert battles[0].has_start is False
    assert battles[1].has_start is True
    assert any("Leading events before any START" in w for w in warnings)
