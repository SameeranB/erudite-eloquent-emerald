#!/usr/bin/env python3
"""Offline analyzer for battle telemetry JSONL: COVERAGE + POSITIONING + ENVIRONMENT.

HOST-SIDE tool. Runs on the Mac against captured logs (e.g. socket.log).
NOT part of the C++ mod. Stdlib only.

Consumes the telemetry event log schema (docs/codebase_docs/telemetry-event-log.md):
  START   - full both-team snapshot (types carried + move typings = "answers available")
  DMG     - per-target damage calc result (effectiveness, damage, attacker/defender side)
  HPSET   - absolute HP set (KO confirmation) -- schema-only today, handled defensively
  TURN    - per-turn weather/terrain + active pos->slot map + hp (positioning/environment)
  SWITCH  - mon in + cause (switch count/timing, lead identification)
  MOVE    - user/move/targets/spread (counted; `prio` is garbage and ignored)
  FAINT   - mon + cause + by (KO sequence + attribution)
  WEATHER / TERRAIN - to/src/via/left (environment set-events + presence)

Other events (LEAD/END/HAZARD/SCREEN/STAT/STATUS/ABILITY/ITEM) are not emitted yet.

This tool COMPUTES aggregates only (coverage + positioning + environment). It does NOT
author verdict / feedback text (display is deferred by project decision).

Known capture bug handled here: the TURN `active` map includes benched mons at pos=5,
producing DUPLICATE JSON keys (invalid line). Those lines are dropped with a warning
(see iter_events); matchup-over-time / field-time degrade gracefully when that happens.

Usage:
    python3 analyze.py [logfile]      # default: build/Luminescent_ExLaunch/socket.log
    cat socket.log | python3 analyze.py -
    python3 analyze.py logfile --json # dump aggregates as JSON instead of tables
"""

import sys
import os
import re
import json
import argparse
from collections import defaultdict, OrderedDict


class DuplicateKeyError(ValueError):
    """Raised by the JSON parser when an object has duplicate keys.

    The TURN event's `active` map is documented to include benched mons with
    pos=NULL(=5), producing duplicate JSON keys like {"5":2,"5":3,"5":4}. That
    makes the line technically invalid JSON (the spec says keys SHOULD be unique;
    Python's default decoder silently keeps the LAST value, losing the others).
    We surface it explicitly so such lines can be dropped with a warning instead
    of being silently mis-parsed.
    """


def _no_dup_pairs_hook(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise DuplicateKeyError("duplicate key %r" % k)
        seen[k] = v
    return seen

# --- effectiveness thresholds (eff field) -----------------------------------
# eff is a float multiplier: >1 super-effective, ==1 neutral, <1 (and >0) resisted, ==0 immune.
EFF_SUPER = "super"
EFF_NEUTRAL = "neutral"
EFF_RESISTED = "resisted"
EFF_IMMUNE = "immune"


def classify_eff(eff):
    """Bucket an eff multiplier. Tolerant of None / odd values."""
    if eff is None:
        return None
    try:
        e = float(eff)
    except (TypeError, ValueError):
        return None
    if e == 0:
        return EFF_IMMUNE
    if e > 1.0:
        return EFF_SUPER
    if e < 1.0:
        return EFF_RESISTED
    return EFF_NEUTRAL


def dedupe_types(types):
    """START / DMG emit single-type mons as duplicate pairs e.g. ["Fire","Fire"].
    Dedupe while preserving order; drop falsy / placeholder entries."""
    if not types:
        return []
    out = []
    for t in types:
        if not t:
            continue
        if t not in out:
            out.append(t)
    return out


# --- line ingestion ----------------------------------------------------------
def strip_prefix(line):
    """Strip the logger's '[<ip>] ' prefix if present. Returns the remainder.

    The logger prepends '[192.168.1.5] ' to every line. A telemetry JSON object
    always starts with '{', so we find the first '{' after an optional '[...] '
    prefix and return from there. Lines without a '{' are returned stripped.
    """
    s = line.rstrip("\r\n")
    # Fast path: strip a leading "[...] " prefix.
    if s.startswith("["):
        close = s.find("] ")
        if close != -1:
            s = s[close + 2:]
    return s


# try_parse status codes
_PARSE_OK = "ok"          # parsed cleanly -> event dict
_PARSE_FAIL = "fail"      # did not parse (maybe a fragment -> buffer & retry)
_PARSE_DUP = "dup"        # complete JSON but has duplicate keys -> DROP, do not buffer


def _looks_like_turn(text):
    """Cheap check: does this raw text look like a (possibly dup-key) TURN line?"""
    return '"ev":"TURN"' in text or '"ev": "TURN"' in text


def _turn_from_text(text):
    """Best-effort extract the turn number `t` from a raw (unparseable) TURN line."""
    m = re.search(r'"t"\s*:\s*(\d+)', text)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    return None


def iter_events(lines, drops=None):
    """Yield parsed JSON event dicts (those with an 'ev' field) from raw log lines.

    Robust to:
      - the '[ip] ' logger prefix
      - interleaved non-telemetry lines (banners, 'RomBase Loaded!', hook-install msgs)
      - garbage / partial lines that don't parse as JSON
      - a START object that may be fragmented across reads: we attempt a best-effort
        reassembly by buffering a line that begins like JSON but fails to parse, and
        re-trying once the next prefixed line is appended.
      - DUPLICATE-KEY lines (the documented TURN `active`-map bug, e.g.
        {"5":2,"5":3,"5":4}). Python's default decoder would silently keep only the
        last value; we instead DROP the line and record it in `drops` so the caller
        can warn. Such a line is NOT buffered for reassembly (it is complete, just
        invalid). When it is a TURN line we still salvage its turn number `t` so the
        turn timeline / coverage-loss accounting stays accurate.

    Emits (line_no, event_dict). If `drops` (a list) is provided, appends
    {"lineno", "ev", "t", "reason"} for every dropped duplicate-key line.
    """
    buf = None  # pending partial JSON text awaiting continuation
    buf_start_lineno = None

    def try_parse(text):
        """Return (status, obj). obj is the event dict only when status == _PARSE_OK."""
        text = text.strip()
        if not text or text[0] != "{":
            return (_PARSE_FAIL, None)
        try:
            obj = json.loads(text, object_pairs_hook=_no_dup_pairs_hook)
        except DuplicateKeyError:
            return (_PARSE_DUP, None)
        except (ValueError, json.JSONDecodeError):
            return (_PARSE_FAIL, None)
        if isinstance(obj, dict) and "ev" in obj:
            return (_PARSE_OK, obj)
        return (_PARSE_FAIL, None)

    def record_drop(lineno, text):
        if drops is None:
            return
        ev = "TURN" if _looks_like_turn(text) else "?"
        drops.append({
            "lineno": lineno,
            "ev": ev,
            "t": _turn_from_text(text) if ev == "TURN" else None,
            "reason": "duplicate JSON keys (invalid line)",
        })

    for lineno, raw in enumerate(lines, start=1):
        payload = strip_prefix(raw)

        if buf is not None:
            # We are mid-reassembly. The continuation may itself carry a prefix
            # (logger prefixes every physical line). Append and retry.
            candidate = buf + payload
            status, obj = try_parse(candidate)
            if status == _PARSE_OK:
                yield (buf_start_lineno, obj)
                buf = None
                buf_start_lineno = None
                continue
            if status == _PARSE_DUP:
                # The reassembled object is a complete-but-invalid (dup-key) line.
                record_drop(buf_start_lineno, candidate)
                buf = None
                buf_start_lineno = None
                continue
            # If the continuation is clearly a fresh JSON object, abandon the
            # stale buffer (it was unrecoverable garbage) and process this line.
            if payload.lstrip().startswith("{"):
                buf = None
                buf_start_lineno = None
                # fall through to normal handling of `payload`
            else:
                # keep accumulating
                buf = candidate
                continue

        if not payload or payload[0] != "{":
            continue

        status, obj = try_parse(payload)
        if status == _PARSE_OK:
            yield (lineno, obj)
        elif status == _PARSE_DUP:
            # Complete JSON but duplicate keys (the TURN active-map bug). DROP it.
            record_drop(lineno, payload)
        else:
            # Looks like JSON (starts with '{') but didn't parse -> possibly a
            # fragmented line. Buffer it and try to complete on the next line.
            buf = payload
            buf_start_lineno = lineno

    # Drop any unrecoverable trailing buffer silently (warned by caller via counts).


# --- battle model ------------------------------------------------------------
class Battle(object):
    def __init__(self, index, has_start):
        self.index = index
        self.has_start = has_start
        self.rule = None
        self.weather = None
        self.terrain = None
        # teams[side] = list of mon dicts {slot,name,types(deduped),moves:[{name,type,cat}]}
        self.teams = {"P": [], "O": []}
        self.dmg_events = []     # raw DMG dicts
        self.hpset_events = []   # raw HPSET dicts (schema-only today)
        self.turns_seen = set()  # non-null t values, if any ever appear
        # --- POSITIONING / ENVIRONMENT event buffers ---
        self.turn_events = []    # raw TURN dicts (parseable ones only)
        self.switch_events = []  # raw SWITCH dicts
        self.move_events = []    # raw MOVE dicts
        self.faint_events = []   # raw FAINT dicts
        self.weather_events = []  # raw WEATHER dicts (set-events)
        self.terrain_events = []  # raw TERRAIN dicts (set-events)
        # dup-key TURN lines dropped during parsing that belong to this battle.
        # Each: {"lineno","t","reason"}. Populated by segment_battles via drop
        # attribution (turns whose snapshot we lost -> matchup-over-time coverage loss).
        self.dropped_turns = []

    # ---- ingestion ----
    def add_start(self, ev):
        self.rule = ev.get("rule")
        self.weather = ev.get("weather")
        self.terrain = ev.get("terrain")
        teams = ev.get("teams") or {}
        for side in ("P", "O"):
            roster = teams.get(side) or []
            cleaned = []
            for mon in roster:
                if not isinstance(mon, dict):
                    continue
                moves = []
                for mv in (mon.get("moves") or []):
                    if not isinstance(mv, dict):
                        continue
                    moves.append({
                        "name": mv.get("name"),
                        "type": mv.get("type"),
                        "cat": mv.get("cat"),
                    })
                cleaned.append({
                    "slot": mon.get("slot"),
                    "name": mon.get("name"),
                    "types": dedupe_types(mon.get("types")),
                    "moves": moves,
                })
            self.teams[side] = cleaned

    def add_dmg(self, ev):
        self.dmg_events.append(ev)
        t = ev.get("t")
        if t is not None:
            self.turns_seen.add(t)

    def add_hpset(self, ev):
        self.hpset_events.append(ev)
        t = ev.get("t")
        if t is not None:
            self.turns_seen.add(t)

    def _note_turn(self, ev):
        t = ev.get("t")
        if t is not None:
            self.turns_seen.add(t)

    def add_turn(self, ev):
        self.turn_events.append(ev)
        self._note_turn(ev)

    def add_switch(self, ev):
        self.switch_events.append(ev)
        self._note_turn(ev)

    def add_move(self, ev):
        self.move_events.append(ev)
        self._note_turn(ev)

    def add_faint(self, ev):
        self.faint_events.append(ev)
        self._note_turn(ev)

    def add_weather(self, ev):
        self.weather_events.append(ev)
        self._note_turn(ev)

    def add_terrain(self, ev):
        self.terrain_events.append(ev)
        self._note_turn(ev)


# --- segmentation ------------------------------------------------------------
def segment_battles(events, drops=None):
    """Split the event stream into battles. A START begins a new battle.

    Returns (battles, warnings).
    Tolerates a leading partial battle (events before any START): we open an
    implicit battle for it and warn.

    `drops` (optional) is the list of dropped dup-key lines produced by
    iter_events. Each is attributed to whichever battle was open at its line
    number, so per-battle matchup-over-time can report the snapshots it lost.
    """
    battles = []
    warnings = []
    current = None

    # Interleave dropped (dup-key) TURN lines with the parsed events by line
    # number so each drop lands in the battle that was open when it occurred.
    merged = [(ln, ("ev", ev)) for (ln, ev) in events]
    if drops:
        merged += [(d["lineno"], ("drop", d)) for d in drops]
    merged.sort(key=lambda x: x[0])

    def ensure_battle():
        nonlocal current
        if current is None:
            current = Battle(len(battles), has_start=False)
            battles.append(current)
        return current

    for lineno, (tag, payload) in merged:
        if tag == "drop":
            # A dup-key line we dropped during parsing. Attach to the open battle
            # (or an implicit one) so coverage-loss accounting is per-battle.
            b = ensure_battle()
            b.dropped_turns.append({
                "lineno": payload.get("lineno"),
                "t": payload.get("t"),
                "reason": payload.get("reason"),
            })
            continue

        ev = payload
        kind = ev.get("ev")
        if kind == "START":
            current = Battle(len(battles), has_start=True)
            battles.append(current)
            current.add_start(ev)
        elif kind == "DMG":
            b = ensure_battle()
            if not b.has_start and b.index == 0 and not _leading_warned(warnings):
                warnings.append(
                    "Leading events before any START (line %d): analyzing as an "
                    "implicit partial battle (#0) with no team snapshot." % lineno
                )
            b.add_dmg(ev)
        elif kind == "HPSET":
            b = ensure_battle()
            b.add_hpset(ev)
        elif kind == "TURN":
            ensure_battle().add_turn(ev)
        elif kind == "SWITCH":
            ensure_battle().add_switch(ev)
        elif kind == "MOVE":
            ensure_battle().add_move(ev)
        elif kind == "FAINT":
            ensure_battle().add_faint(ev)
        elif kind == "WEATHER":
            ensure_battle().add_weather(ev)
        elif kind == "TERRAIN":
            ensure_battle().add_terrain(ev)
        else:
            # LEAD/END/etc. not consumed yet; keep battle context open. (No-op.)
            pass

    # Surface dup-key drops as a top-level warning too.
    total_dropped = sum(len(b.dropped_turns) for b in battles)
    if total_dropped:
        warnings.append(
            "Dropped %d invalid TURN line(s) with duplicate JSON keys "
            "(the documented active-map benched-mon bug); their turn snapshots "
            "are excluded from matchup-over-time. See per-battle environment notes."
            % total_dropped
        )

    return battles, warnings


_LEADING_TOKEN = "Leading events before any START"


def _leading_warned(warnings):
    return any(w.startswith(_LEADING_TOKEN) for w in warnings)


# --- coverage aggregation ----------------------------------------------------
def compute_coverage(battle):
    """Compute coverage aggregates for one battle. Returns a plain dict (JSON-able)."""
    P, O = "P", "O"

    # ---- OFFENSIVE: player attacking (atk.side == "P") ----
    off_dmg_by_type = defaultdict(int)         # move type -> total dmg dealt
    off_eff_by_type = defaultdict(lambda: defaultdict(int))  # type -> {super,resisted,immune,neutral}
    used_atk_types = set()                     # attacking move-types player ACTUALLY used
    landed_super_types = set()                 # types that landed super-effective

    # ---- DEFENSIVE: player defending (def.side == "P") ----
    def_dmg_taken_by_type = defaultdict(int)   # incoming move type -> total dmg taken
    def_super_hits = []                        # list of {type, dmg, def_mon} where eff super on player

    kos_dealt = 0
    kos_taken = 0

    for ev in battle.dmg_events:
        atk = ev.get("atk") or {}
        dfn = ev.get("def") or {}
        move = ev.get("move") or {}
        mtype = move.get("type")
        eff_bucket = classify_eff(ev.get("eff"))
        dmg = ev.get("dmg")
        try:
            dmg = int(dmg)
        except (TypeError, ValueError):
            dmg = 0
        ko = bool(ev.get("ko"))

        atk_side = atk.get("side")
        def_side = dfn.get("side")

        if atk_side == P:
            if mtype:
                off_dmg_by_type[mtype] += dmg
                used_atk_types.add(mtype)
                if eff_bucket:
                    off_eff_by_type[mtype][eff_bucket] += 1
                if eff_bucket == EFF_SUPER:
                    landed_super_types.add(mtype)
            if ko:
                kos_dealt += 1
        if def_side == P:
            if mtype:
                def_dmg_taken_by_type[mtype] += dmg
                if eff_bucket == EFF_SUPER:
                    def_super_hits.append({
                        "incoming_type": mtype,
                        "dmg": dmg,
                        "player_mon": dfn.get("slot"),
                        "player_types": dedupe_types(dfn.get("types")),
                    })
            if ko:
                kos_taken += 1

    # ---- HPSET-confirmed KOs (schema-only today; defensive read) ----
    hpset_kos_dealt = 0
    hpset_kos_taken = 0
    for ev in battle.hpset_events:
        if not bool(ev.get("ko")):
            continue
        # HPSET identifies the mon whose HP was set; ko=true => that mon fainted.
        ref = ev.get("mon") or ev.get("ref") or ev.get("def") or {}
        side = ref.get("side") if isinstance(ref, dict) else None
        if side == O:
            hpset_kos_dealt += 1
        elif side == P:
            hpset_kos_taken += 1

    # ---- CARRIED attacking types from START movesets (player team) ----
    carried_atk_types = set()
    player_move_types_detail = []  # for reference
    for mon in battle.teams.get(P, []):
        for mv in mon.get("moves", []):
            # Only damaging categories contribute to offensive type coverage.
            if mv.get("cat") in ("PHYS", "SPEC") and mv.get("type"):
                carried_atk_types.add(mv["type"])
        player_move_types_detail.append({
            "slot": mon.get("slot"),
            "name": mon.get("name"),
            "atk_move_types": sorted({
                mv["type"] for mv in mon.get("moves", [])
                if mv.get("cat") in ("PHYS", "SPEC") and mv.get("type")
            }),
        })

    # Compare case-insensitively (START in the doc example is UPPER, DMG is Title).
    def _norm(s):
        return {t.title() for t in s}
    carried_n, used_n = _norm(carried_atk_types), _norm(used_atk_types)
    carried_not_used = sorted(carried_n - used_n)
    used_not_carried = sorted(used_n - carried_n)  # e.g. partial battle w/o START

    # ---- PER-OPPONENT "answer" check ----
    # For each opponent mon's defensive typing, did the player CARRY any damaging
    # move whose type lands super-effective into that typing? We can answer this
    # robustly only for type combos we actually observed an eff result for; but to
    # be self-contained we approximate using a built-in type chart (Gen 6+).
    answer_check = []
    if battle.teams.get(O):
        chart = _TYPE_CHART
        for mon in battle.teams.get(O, []):
            def_types = mon.get("types", [])
            se_types = _super_effective_attacker_types(def_types, chart)
            answering = sorted(t for t in carried_atk_types if t.title() in se_types)
            # also note which of those were actually used / landed SE this battle
            answering_used = sorted(t for t in answering if t in used_atk_types)
            answer_check.append({
                "opponent_mon": mon.get("name"),
                "opponent_slot": mon.get("slot"),
                "opponent_types": def_types,
                "se_attacker_types": sorted(se_types),
                "player_carries_answer": len(answering) > 0,
                "answering_types_carried": answering,
                "answering_types_used": answering_used,
            })

    return OrderedDict([
        ("battle_index", battle.index),
        ("has_start", battle.has_start),
        ("rule", battle.rule),
        ("weather", battle.weather),
        ("terrain", battle.terrain),
        ("turns", _turns_summary(battle)),
        ("dmg_event_count", len(battle.dmg_events)),
        ("hpset_event_count", len(battle.hpset_events)),
        ("offensive", OrderedDict([
            ("dmg_dealt_by_type", _sorted_int_dict(off_dmg_by_type)),
            ("eff_counts_by_type", _eff_counts(off_eff_by_type)),
            ("atk_types_carried", sorted(carried_atk_types)),
            ("atk_types_used", sorted(used_atk_types)),
            ("atk_types_landed_super", sorted(landed_super_types)),
            ("carried_but_not_used", carried_not_used),
            ("used_but_not_carried", used_not_carried),
            ("player_move_types_per_mon", player_move_types_detail),
        ])),
        ("defensive", OrderedDict([
            ("dmg_taken_by_type", _sorted_int_dict(def_dmg_taken_by_type)),
            ("super_effective_hits_on_player", def_super_hits),
        ])),
        ("answer_check_per_opponent", answer_check),
        ("kos", OrderedDict([
            ("dealt_from_dmg", kos_dealt),
            ("taken_from_dmg", kos_taken),
            ("dealt_from_hpset", hpset_kos_dealt),
            ("taken_from_hpset", hpset_kos_taken),
        ])),
        ("event_counts", OrderedDict([
            ("turn", len(battle.turn_events)),
            ("switch", len(battle.switch_events)),
            ("move", len(battle.move_events)),
            ("faint", len(battle.faint_events)),
            ("weather", len(battle.weather_events)),
            ("terrain", len(battle.terrain_events)),
            ("dropped_dupkey_turns", len(battle.dropped_turns)),
        ])),
        ("positioning", compute_positioning(battle)),
        ("environment", compute_environment(battle)),
    ])


def _turns_summary(battle):
    if battle.turns_seen:
        return {"observed": sorted(battle.turns_seen), "count": len(battle.turns_seen)}
    return {"observed": [], "count": 0, "note": "t is null in current schema (no TURN hook yet)"}


# --- positioning / environment helpers --------------------------------------
def _name_lookup(battle):
    """Map (side, slot) -> mon name from the START rosters (best-effort)."""
    lut = {}
    for side in ("P", "O"):
        for mon in battle.teams.get(side, []):
            slot = mon.get("slot")
            if slot is not None:
                lut[(side, slot)] = mon.get("name")
    return lut


def _types_lookup(battle):
    """Map (side, slot) -> deduped types list from the START rosters."""
    lut = {}
    for side in ("P", "O"):
        for mon in battle.teams.get(side, []):
            slot = mon.get("slot")
            if slot is not None:
                lut[(side, slot)] = mon.get("types", [])
    return lut


def _resolve_name(lut, side, slot):
    if side is None or slot is None:
        return None
    return lut.get((side, slot))


# --- POSITIONING aggregation -------------------------------------------------
def compute_positioning(battle):
    """Compute positioning aggregates for one battle. JSON-able dict.

    Consumes SWITCH (count/timing/lead/cause), FAINT (KO sequence + attribution),
    and TURN snapshots (per-mon field-time / bench utilization, matchup-over-time).
    Degrades gracefully when TURN lines were dropped (dup-key bug).
    """
    names = _name_lookup(battle)
    types = _types_lookup(battle)

    # ---- SWITCH count + timing + leads + cause breakdown ----
    switches = []
    cause_counts = defaultdict(int)
    leads = []
    switches_by_side = defaultdict(int)
    for ev in battle.switch_events:
        mon = ev.get("in") or {}
        side = mon.get("side")
        slot = mon.get("slot")
        cause = ev.get("cause") or "UNK"
        rec = {
            "t": ev.get("t"),
            "seq": ev.get("seq"),
            "side": side,
            "slot": slot,
            "name": _resolve_name(names, side, slot),
            "cause": cause,
        }
        switches.append(rec)
        cause_counts[cause] += 1
        if side is not None:
            switches_by_side[side] += 1
        if cause == "LEAD":
            leads.append({"side": side, "slot": slot,
                          "name": _resolve_name(names, side, slot), "t": ev.get("t")})

    # ---- KO sequence + attribution (FAINT) ----
    ko_sequence = []
    for ev in battle.faint_events:
        mon = ev.get("mon") or {}
        by = ev.get("by") or {}
        mside, mslot = mon.get("side"), mon.get("slot")
        bside, bslot = by.get("side"), by.get("slot")
        ko_sequence.append({
            "t": ev.get("t"),
            "seq": ev.get("seq"),
            "fainted_side": mside,
            "fainted_slot": mslot,
            "fainted_name": _resolve_name(names, mside, mslot),
            "cause": ev.get("cause"),
            "cause_id": ev.get("causeId"),
            "by_side": bside,
            "by_slot": bslot,
            "by_name": _resolve_name(names, bside, bslot),
        })
    kos_by_side = defaultdict(int)  # side that LOST the mon (was KO'd)
    for k in ko_sequence:
        if k["fainted_side"] is not None:
            kos_by_side[k["fainted_side"]] += 1

    # ---- per-mon field-time / bench utilization (from TURN active maps) ----
    # active map: {"P":{pos:slot,...},"O":{...}}. pos==5 means benched (junk pos),
    # but the *slot value* still tells us which mon was referenced that turn. The
    # dup-key bug means some on-field slots may be lost; we count what survives and
    # flag the coverage gap. We consider a (side,slot) "on-field" for a turn if it
    # appears in that turn's active map under a real on-field position (pos != 5).
    on_field_turns = defaultdict(set)   # (side,slot) -> set of turns seen on-field
    referenced_turns = defaultdict(set)  # (side,slot) -> set of turns referenced at all
    turn_snapshots_used = 0
    for ev in battle.turn_events:
        t = ev.get("t")
        active = ev.get("active") or {}
        turn_snapshots_used += 1
        for side in ("P", "O"):
            posmap = active.get(side) or {}
            if not isinstance(posmap, dict):
                continue
            for pos, slot in posmap.items():
                key = (side, slot)
                referenced_turns[key].add(t)
                # pos "5" (string or int) = benched/junk; treat others as on-field.
                try:
                    pos_i = int(pos)
                except (TypeError, ValueError):
                    pos_i = None
                if pos_i is not None and pos_i != 5:
                    on_field_turns[key].add(t)

    field_time = []
    rostered = set()
    for side in ("P", "O"):
        for mon in battle.teams.get(side, []):
            rostered.add((side, mon.get("slot")))
    # include any slot we saw referenced but not in roster (partial battle)
    all_keys = set(rostered) | set(referenced_turns.keys())
    for (side, slot) in sorted(all_keys, key=lambda k: (k[0], (k[1] if k[1] is not None else 99))):
        onf = sorted(on_field_turns.get((side, slot), set()))
        ref = sorted(referenced_turns.get((side, slot), set()))
        field_time.append({
            "side": side,
            "slot": slot,
            "name": _resolve_name(names, side, slot),
            "on_field_turns": onf,
            "on_field_turn_count": len(onf),
            "referenced_turns": ref,
            "ever_on_field": len(onf) > 0,
        })

    # ---- matchup-over-time: active typings per turn (TURN + START) ----
    matchup_over_time = []
    for ev in battle.turn_events:
        t = ev.get("t")
        active = ev.get("active") or {}
        row = {"t": t, "P": [], "O": []}
        for side in ("P", "O"):
            posmap = active.get(side) or {}
            if not isinstance(posmap, dict):
                continue
            for pos, slot in sorted(posmap.items(), key=lambda kv: str(kv[0])):
                try:
                    pos_i = int(pos)
                except (TypeError, ValueError):
                    pos_i = None
                if pos_i is not None and pos_i != 5:
                    row[side].append({
                        "pos": pos_i,
                        "slot": slot,
                        "name": _resolve_name(names, side, slot),
                        "types": types.get((side, slot), []),
                    })
        matchup_over_time.append(row)

    dropped = battle.dropped_turns
    dropped_turn_nums = sorted({d.get("t") for d in dropped if d.get("t") is not None})
    coverage_note = None
    if dropped:
        coverage_note = (
            "%d TURN snapshot(s) dropped (duplicate-key active map); matchup-over-time "
            "and field-time for those turns are INCOMPLETE. Dropped turns: %s. "
            "Even the parseable TURN lines lose on-field slots to the same dup-key bug "
            "(benched mons share pos=5), so on-field membership is best-effort until "
            "the mod filters the active map to real positions."
            % (len(dropped), dropped_turn_nums or "unknown")
        )

    return OrderedDict([
        ("switch_count", len(switches)),
        ("switches_by_side", OrderedDict(sorted(switches_by_side.items()))),
        ("switch_cause_counts", OrderedDict(sorted(cause_counts.items()))),
        ("switches", switches),
        ("leads", leads),
        ("ko_sequence", ko_sequence),
        ("kos_by_side_fainted", OrderedDict(sorted(kos_by_side.items()))),
        ("turn_snapshots_used", turn_snapshots_used),
        ("turn_snapshots_dropped", len(dropped)),
        ("field_time_per_mon", field_time),
        ("matchup_over_time", matchup_over_time),
        ("coverage_note", coverage_note),
    ])


# --- ENVIRONMENT aggregation -------------------------------------------------
def _env_id(node):
    """Pull an id from a TURN weather/terrain node ({"id":..,"left":..}) or scalar."""
    if isinstance(node, dict):
        return node.get("id")
    return node


def _env_left(node):
    if isinstance(node, dict):
        return node.get("left")
    return None


def compute_environment(battle):
    """Compute environment aggregates for one battle. JSON-able dict.

    Consumes WEATHER/TERRAIN set-events (what/who/when/via) and derives turns each
    weather/terrain was active from TURN snapshots' weather/terrain id (+ left).
    """
    names = _name_lookup(battle)

    def _set_events(raw_events):
        out = []
        for ev in raw_events:
            src = ev.get("src") or {}
            sside, sslot = (src.get("side"), src.get("slot")) if isinstance(src, dict) else (None, None)
            out.append({
                "t": ev.get("t"),
                "seq": ev.get("seq"),
                "to": ev.get("to") or ev.get("id"),
                "via": ev.get("via"),
                "left": ev.get("left"),
                "src_side": sside,
                "src_slot": sslot,
                "src_name": _resolve_name(names, sside, sslot),
            })
        return out

    weather_sets = _set_events(battle.weather_events)
    terrain_sets = _set_events(battle.terrain_events)

    # ---- turns each weather / terrain id was active (from TURN snapshots) ----
    weather_turns = defaultdict(list)
    terrain_turns = defaultdict(list)
    weather_left_seen = defaultdict(set)
    terrain_left_seen = defaultdict(set)
    for ev in battle.turn_events:
        t = ev.get("t")
        wid = _env_id(ev.get("weather"))
        tid = _env_id(ev.get("terrain"))
        if wid is not None:
            weather_turns[wid].append(t)
            wl = _env_left(ev.get("weather"))
            if wl is not None:
                weather_left_seen[wid].add(wl)
        if tid is not None:
            terrain_turns[tid].append(t)
            tl = _env_left(ev.get("terrain"))
            if tl is not None:
                terrain_left_seen[tid].add(tl)

    def _active_summary(turns_map, left_map):
        out = OrderedDict()
        for env_id in sorted(turns_map):
            turns = sorted(t for t in turns_map[env_id] if t is not None)
            out[env_id] = OrderedDict([
                ("turns_active", turns),
                ("turn_count", len(turns)),
                ("left_values_seen", sorted(left_map.get(env_id, set()))),
            ])
        return out

    weather_active = _active_summary(weather_turns, weather_left_seen)
    terrain_active = _active_summary(terrain_turns, terrain_left_seen)

    # ---- environment-presence summary per side (who set what) ----
    presence = {"P": [], "O": []}
    for kind, sets in (("weather", weather_sets), ("terrain", terrain_sets)):
        for s in sets:
            side = s.get("src_side")
            if side in presence:
                presence[side].append({
                    "kind": kind, "to": s["to"], "via": s["via"],
                    "src_name": s["src_name"], "t": s["t"],
                })

    # ---- thin-data notes ----
    notes = []
    if battle.dropped_turns and not battle.turn_events:
        notes.append(
            "All %d TURN snapshot(s) for this battle were dropped (dup-key active-map "
            "bug), so weather/terrain active-turn derivation is BLOCKED — the "
            "weather/terrain ids live on the same invalid lines. Unblocks once the mod "
            "filters the active map to on-field positions." % len(battle.dropped_turns))
    if not battle.weather_events and not battle.terrain_events:
        notes.append(
            "No WEATHER/TERRAIN set-events captured (the test party ran no "
            "weather/terrain move; hooks are unverified per the schema doc). "
            "Active-environment turns below are derived from TURN snapshots only.")
    nonzero_left = any(l for vals in list(terrain_left_seen.values()) for l in vals)
    if terrain_active and not nonzero_left:
        notes.append(
            "TERRAIN `left`=0 in all snapshots (known thin field); terrain duration "
            "cannot be derived from `left` yet.")
    only_none = (set(weather_active) <= {"NONE"} and set(terrain_active) <= {"NONE"})
    if only_none and (weather_active or terrain_active):
        notes.append(
            "All observed weather/terrain ids are NONE in this capture — no active "
            "environment to attribute.")

    return OrderedDict([
        ("start_weather", battle.weather),
        ("start_terrain", battle.terrain),
        ("weather_set_events", weather_sets),
        ("terrain_set_events", terrain_sets),
        ("weather_active_turns", weather_active),
        ("terrain_active_turns", terrain_active),
        ("presence_by_side", presence),
        ("notes", notes),
    ])


def _sorted_int_dict(d):
    return OrderedDict(sorted(d.items(), key=lambda kv: (-kv[1], kv[0])))


def _eff_counts(off_eff_by_type):
    out = OrderedDict()
    for t in sorted(off_eff_by_type):
        buckets = off_eff_by_type[t]
        out[t] = OrderedDict([
            ("super", buckets.get(EFF_SUPER, 0)),
            ("neutral", buckets.get(EFF_NEUTRAL, 0)),
            ("resisted", buckets.get(EFF_RESISTED, 0)),
            ("immune", buckets.get(EFF_IMMUNE, 0)),
        ])
    return out


# --- minimal Gen 6+ type chart (attacker -> {defending types it is SE against}) ---
# Used only for the START-based "answer" check. Keys/values Title-cased.
_TYPE_CHART = {
    # attacker: {defenders it hits for 2x}
    "Normal":   set(),
    "Fire":     {"Grass", "Ice", "Bug", "Steel"},
    "Water":    {"Fire", "Ground", "Rock"},
    "Electric": {"Water", "Flying"},
    "Grass":    {"Water", "Ground", "Rock"},
    "Ice":      {"Grass", "Ground", "Flying", "Dragon"},
    "Fighting": {"Normal", "Ice", "Rock", "Dark", "Steel"},
    "Poison":   {"Grass", "Fairy"},
    "Ground":   {"Fire", "Electric", "Poison", "Rock", "Steel"},
    "Flying":   {"Grass", "Fighting", "Bug"},
    "Psychic":  {"Fighting", "Poison"},
    "Bug":      {"Grass", "Psychic", "Dark"},
    "Rock":     {"Fire", "Ice", "Flying", "Bug"},
    "Ghost":    {"Psychic", "Ghost"},
    "Dragon":   {"Dragon"},
    "Dark":     {"Psychic", "Ghost"},
    "Steel":    {"Ice", "Rock", "Fairy"},
    "Fairy":    {"Fighting", "Dragon", "Dark"},
}
# Resistances/immunities for combining dual types (attacker -> defenders it is 0.5x or 0x).
_TYPE_NOT_VERY = {
    "Normal":   {"Rock", "Steel"},
    "Fire":     {"Fire", "Water", "Rock", "Dragon"},
    "Water":    {"Water", "Grass", "Dragon"},
    "Electric": {"Electric", "Grass", "Dragon"},
    "Grass":    {"Fire", "Grass", "Poison", "Flying", "Bug", "Dragon", "Steel"},
    "Ice":      {"Fire", "Water", "Ice", "Steel"},
    "Fighting": {"Poison", "Flying", "Psychic", "Bug", "Fairy"},
    "Poison":   {"Poison", "Ground", "Rock", "Ghost"},
    "Ground":   {"Grass", "Bug"},
    "Flying":   {"Electric", "Rock", "Steel"},
    "Psychic":  {"Psychic", "Steel"},
    "Bug":      {"Fire", "Fighting", "Poison", "Flying", "Ghost", "Steel", "Fairy"},
    "Rock":     {"Fighting", "Ground", "Steel"},
    "Ghost":    {"Dark"},
    "Dragon":   {"Steel"},
    "Dark":     {"Fighting", "Dark", "Fairy"},
    "Steel":    {"Fire", "Water", "Electric", "Steel"},
    "Fairy":    {"Fire", "Poison", "Steel"},
}
_TYPE_IMMUNE = {
    "Normal":   {"Ghost"},
    "Electric": {"Ground"},
    "Fighting": {"Ghost"},
    "Poison":   {"Steel"},
    "Ground":   {"Flying"},
    "Psychic":  {"Dark"},
    "Ghost":    {"Normal"},
    "Dragon":   {"Fairy"},
}


def _eff_multiplier(attacker, defending_types):
    """Compute the type multiplier of an attacking type vs a (deduped) defending typing."""
    mult = 1.0
    se = _TYPE_CHART.get(attacker, set())
    nve = _TYPE_NOT_VERY.get(attacker, set())
    imm = _TYPE_IMMUNE.get(attacker, set())
    for d in defending_types:
        d = d.title()
        if d in imm:
            return 0.0
        if d in se:
            mult *= 2.0
        elif d in nve:
            mult *= 0.5
    return mult


def _super_effective_attacker_types(defending_types, chart):
    """Return the set of attacking types (Title-cased) that are SE (>1x) vs this typing."""
    dts = dedupe_types(defending_types)
    out = set()
    for atk in chart:
        if _eff_multiplier(atk, dts) > 1.0:
            out.add(atk)
    return out


# --- text rendering ----------------------------------------------------------
def render_battle(cov):
    L = []
    title = "BATTLE #%d" % cov["battle_index"]
    if not cov["has_start"]:
        title += "  (PARTIAL — no START team snapshot)"
    L.append("=" * 72)
    L.append(title)
    L.append("=" * 72)
    L.append("rule=%s  weather=%s  terrain=%s  DMG=%d  HPSET=%d"
             % (cov["rule"], cov["weather"], cov["terrain"],
                cov["dmg_event_count"], cov["hpset_event_count"]))
    tn = cov["turns"]
    if tn["count"]:
        L.append("turns observed: %s" % tn["observed"])
    else:
        L.append("turns: %s" % tn.get("note", "none"))

    # KOs
    k = cov["kos"]
    L.append("KOs  dealt=%d  taken=%d   (HPSET-confirmed dealt=%d taken=%d)"
             % (k["dealt_from_dmg"], k["taken_from_dmg"],
                k["dealt_from_hpset"], k["taken_from_hpset"]))

    # OFFENSIVE
    off = cov["offensive"]
    L.append("")
    L.append("-- OFFENSIVE (player attacking) " + "-" * 40)
    if off["dmg_dealt_by_type"]:
        L.append("  damage dealt by move-type / eff hits (super/neu/res/imm):")
        eff = off["eff_counts_by_type"]
        for t, dmg in off["dmg_dealt_by_type"].items():
            e = eff.get(t, {})
            L.append("    %-9s %6d dmg   SE=%d  N=%d  R=%d  I=%d"
                     % (t, dmg, e.get("super", 0), e.get("neutral", 0),
                        e.get("resisted", 0), e.get("immune", 0)))
    else:
        L.append("  (no player-attacker DMG events)")
    L.append("  atk-types carried (START):   %s" % (off["atk_types_carried"] or "n/a (no START)"))
    L.append("  atk-types actually used:     %s" % (off["atk_types_used"] or "[]"))
    L.append("  atk-types landed super-eff:  %s" % (off["atk_types_landed_super"] or "[]"))
    if off["carried_but_not_used"]:
        L.append("  carried but NOT used:        %s" % off["carried_but_not_used"])
    if off["used_but_not_carried"]:
        L.append("  used but NOT in START team:  %s  (expected for partial battle)"
                 % off["used_but_not_carried"])

    # DEFENSIVE
    d = cov["defensive"]
    L.append("")
    L.append("-- DEFENSIVE (player defending) " + "-" * 40)
    if d["dmg_taken_by_type"]:
        L.append("  damage taken by incoming move-type:")
        for t, dmg in d["dmg_taken_by_type"].items():
            L.append("    %-9s %6d dmg" % (t, dmg))
    else:
        L.append("  (no player-defender DMG events)")
    if d["super_effective_hits_on_player"]:
        L.append("  super-effective hits on player mons (defensive gaps):")
        for h in d["super_effective_hits_on_player"]:
            L.append("    %-9s -> P slot %s %s : %d dmg"
                     % (h["incoming_type"], h["player_mon"],
                        h["player_types"], h["dmg"]))
    else:
        L.append("  no super-effective hits taken")

    # ANSWER CHECK
    ac = cov["answer_check_per_opponent"]
    L.append("")
    L.append("-- PER-OPPONENT ANSWER CHECK (from START teams) " + "-" * 24)
    if ac:
        for o in ac:
            mark = "YES" if o["player_carries_answer"] else "NO "
            L.append("  [%s] %-10s %-20s  carries SE answer? %s"
                     % (mark, o["opponent_mon"], str(o["opponent_types"]),
                        "yes: %s" % o["answering_types_carried"]
                        if o["player_carries_answer"] else "NO ANSWER"))
    else:
        L.append("  (no opponent team / no START — cannot compute)")

    # event counts for the new dimensions
    ec = cov.get("event_counts") or {}
    L.append("")
    L.append("events: TURN=%d SWITCH=%d MOVE=%d FAINT=%d WEATHER=%d TERRAIN=%d "
             "(dropped dup-key TURN=%d)"
             % (ec.get("turn", 0), ec.get("switch", 0), ec.get("move", 0),
                ec.get("faint", 0), ec.get("weather", 0), ec.get("terrain", 0),
                ec.get("dropped_dupkey_turns", 0)))

    _render_positioning(L, cov.get("positioning") or {})
    _render_environment(L, cov.get("environment") or {})

    L.append("")
    return "\n".join(L)


def _render_positioning(L, pos):
    L.append("")
    L.append("-- POSITIONING " + "-" * 57)
    if not pos:
        L.append("  (no positioning data)")
        return
    L.append("  switches: %d total  by-side=%s  causes=%s"
             % (pos.get("switch_count", 0),
                dict(pos.get("switches_by_side") or {}),
                dict(pos.get("switch_cause_counts") or {})))
    leads = pos.get("leads") or []
    if leads:
        L.append("  leads (cause=LEAD):")
        for ld in leads:
            L.append("    %s slot %s %s  (t=%s)"
                     % (ld.get("side"), ld.get("slot"), ld.get("name"), ld.get("t")))
    else:
        L.append("  leads: none flagged cause=LEAD")

    sw = pos.get("switches") or []
    if sw:
        L.append("  switch timeline (t / side slot name / cause):")
        for s in sw:
            L.append("    t=%-3s %s%-2s %-12s %s"
                     % (s.get("t"), s.get("side"), s.get("slot"),
                        s.get("name"), s.get("cause")))

    kos = pos.get("ko_sequence") or []
    if kos:
        L.append("  KO sequence (t / fainted / by / cause):")
        for k in kos:
            L.append("    t=%-3s %s slot %s %-12s  <- by %s slot %s %s (%s)"
                     % (k.get("t"), k.get("fainted_side"), k.get("fainted_slot"),
                        k.get("fainted_name"), k.get("by_side"), k.get("by_slot"),
                        k.get("by_name"), k.get("cause")))
        L.append("  KOs by side (mons lost): %s"
                 % dict(pos.get("kos_by_side_fainted") or {}))
    else:
        L.append("  KO sequence: none captured")

    ft = pos.get("field_time_per_mon") or []
    if ft:
        L.append("  field-time / bench utilization (from %d TURN snapshot(s), %d dropped):"
                 % (pos.get("turn_snapshots_used", 0), pos.get("turn_snapshots_dropped", 0)))
        for m in ft:
            tag = "on-field" if m.get("ever_on_field") else "BENCH/never-on-field"
            L.append("    %s slot %-2s %-12s  on-field turns=%s  [%s]"
                     % (m.get("side"), m.get("slot"), m.get("name"),
                        m.get("on_field_turn_count", 0), tag))
    mot = pos.get("matchup_over_time") or []
    if mot:
        L.append("  matchup-over-time (active typings per turn):")
        for row in mot:
            def _fmt(side):
                return ", ".join(
                    "%s%s" % (e.get("name"), e.get("types") or [])
                    for e in row.get(side) or []) or "(none parsed)"
            L.append("    t=%-3s P:[%s]  vs  O:[%s]"
                     % (row.get("t"), _fmt("P"), _fmt("O")))
    note = pos.get("coverage_note")
    if note:
        L.append("  [coverage] %s" % note)


def _render_environment(L, env):
    L.append("")
    L.append("-- ENVIRONMENT " + "-" * 57)
    if not env:
        L.append("  (no environment data)")
        return
    L.append("  START weather=%s  terrain=%s"
             % (env.get("start_weather"), env.get("start_terrain")))

    for label, key in (("weather", "weather_set_events"), ("terrain", "terrain_set_events")):
        sets = env.get(key) or []
        if sets:
            L.append("  %s set-events (t / to / via / by):" % label)
            for s in sets:
                L.append("    t=%-3s to=%s via=%s left=%s  by=%s (%s slot %s)"
                         % (s.get("t"), s.get("to"), s.get("via"), s.get("left"),
                            s.get("src_name"), s.get("src_side"), s.get("src_slot")))
        else:
            L.append("  %s set-events: none" % label)

    for label, key in (("weather", "weather_active_turns"), ("terrain", "terrain_active_turns")):
        act = env.get(key) or {}
        if act:
            L.append("  %s active turns (from TURN snapshots):" % label)
            for env_id, info in act.items():
                L.append("    id=%-6s turns=%d %s  left_seen=%s"
                         % (env_id, info.get("turn_count", 0),
                            info.get("turns_active"), info.get("left_values_seen")))
        else:
            L.append("  %s active turns: none derivable" % label)

    pres = env.get("presence_by_side") or {}
    any_pres = any(pres.get(s) for s in ("P", "O"))
    if any_pres:
        L.append("  environment-presence by side (who set what):")
        for side in ("P", "O"):
            for p in pres.get(side) or []:
                L.append("    %s: %s -> %s (via %s, by %s, t=%s)"
                         % (side, p.get("kind"), p.get("to"), p.get("via"),
                            p.get("src_name"), p.get("t")))
    else:
        L.append("  environment-presence: no side set any weather/terrain")
    for n in env.get("notes") or []:
        L.append("  [note] %s" % n)


# --- main --------------------------------------------------------------------
BUILTIN_SAMPLE = [
    # doc example lines (mini), so the tool runs even if the log is empty/sparse.
    '{"ev":"START","seq":0,"t":null,"rule":"DOUBLE","weather":"NONE","terrain":"NONE","teams":{"P":[{"slot":0,"dex":3,"name":"Venusaur","types":["GRASS","POISON"],"abil":"Chlorophyll","item":"LifeOrb","lv":50,"stats":{"hp":172,"atk":120,"def":121,"spa":150,"spd":140,"spe":130},"moves":[{"id":34,"name":"SludgeBomb","type":"POISON","cat":"SPEC"},{"id":75,"name":"RazorLeaf","type":"GRASS","cat":"PHYS"}]}],"O":[{"slot":0,"dex":208,"name":"Steelix","types":["STEEL","GROUND"],"abil":"Sturdy","item":"None","lv":50,"stats":{"hp":160,"atk":85,"def":200,"spa":55,"spd":65,"spe":30},"moves":[{"id":89,"name":"Earthquake","type":"GROUND","cat":"PHYS"}]}]}}',
    '{"ev":"DMG","seq":1,"t":null,"atk":{"side":"P","pos":0,"slot":0,"types":["Grass","Poison"]},"def":{"side":"O","pos":0,"slot":0,"types":["Steel","Ground"]},"move":{"id":75,"name":"RazorLeaf","type":"Grass","cat":"PHYS"},"eff":2.0,"dmg":90,"crit":false,"spreadHit":false,"hp":{"before":160,"after":70,"max":160},"ko":false}',
    '{"ev":"DMG","seq":2,"t":null,"atk":{"side":"O","pos":0,"slot":0,"types":["Steel","Ground"]},"def":{"side":"P","pos":0,"slot":0,"types":["Grass","Poison"]},"move":{"id":89,"name":"Earthquake","type":"Ground","cat":"PHYS"},"eff":1.0,"dmg":60,"crit":false,"spreadHit":false,"hp":{"before":172,"after":112,"max":172},"ko":false}',
]


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Offline COVERAGE analyzer for battle telemetry JSONL (host-side).")
    parser.add_argument("logfile", nargs="?",
                        default="build/Luminescent_ExLaunch/socket.log",
                        help="log file path, or '-' for stdin "
                             "(default: build/Luminescent_ExLaunch/socket.log)")
    parser.add_argument("--json", action="store_true",
                        help="dump aggregates as JSON instead of text tables")
    parser.add_argument("--sample", action="store_true",
                        help="ignore logfile and run the built-in sample")
    args = parser.parse_args(argv)

    warnings = []

    if args.sample:
        lines = BUILTIN_SAMPLE
    elif args.logfile == "-":
        lines = sys.stdin.read().splitlines()
    else:
        if not os.path.exists(args.logfile):
            warnings.append("log file not found: %s — running built-in sample instead."
                            % args.logfile)
            lines = BUILTIN_SAMPLE
        else:
            with open(args.logfile, "r", encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()

    drops = []
    events = list(iter_events(lines, drops=drops))
    if not events:
        warnings.append("no telemetry events parsed from input — running built-in sample.")
        drops = []
        events = list(iter_events(BUILTIN_SAMPLE, drops=drops))

    battles, seg_warnings = segment_battles(events, drops=drops)
    warnings.extend(seg_warnings)

    coverages = [compute_coverage(b) for b in battles]

    if args.json:
        out = OrderedDict([
            ("source", args.logfile if not args.sample else "<built-in sample>"),
            ("warnings", warnings),
            ("battle_count", len(battles)),
            ("event_count", len(events)),
            ("dropped_dupkey_lines", len(drops)),
            ("battles", coverages),
        ])
        print(json.dumps(out, indent=2))
        return 0

    print("Telemetry COVERAGE + POSITIONING + ENVIRONMENT analyzer")
    print("source: %s" % (args.logfile if not args.sample else "<built-in sample>"))
    print("parsed %d telemetry events into %d battle(s); dropped %d dup-key line(s)"
          % (len(events), len(battles), len(drops)))
    for w in warnings:
        print("  [warn] %s" % w)
    print("")
    for cov in coverages:
        print(render_battle(cov))
    return 0


if __name__ == "__main__":
    sys.exit(main())


# =============================================================================
# STATUS / TODO (NOW: COVERAGE + POSITIONING + ENVIRONMENT all computed)
#
# BLOCKED on mod-side fixes (analyzer logic verified against synthetic clean data):
#   TURN active-map dup-key bug -> every TURN line in current captures is dropped,
#       so matchup-over-time + per-mon field-time compute to empty (with a coverage
#       note). Unblocks when the mod filters `active` to on-field positions (pos!=5).
#   WEATHER/TERRAIN set-events -> none captured yet (no weather/terrain move in the
#       test party; hooks unverified). Active-environment turns also can't be derived
#       from the current log because they ride on the same dropped TURN lines.
#   TERRAIN `left`=0 -> terrain duration not derivable from `left` (always 0).
#   MOVE `prio`     -> garbage offset in the mod; ignored (MOVE counted only).
#
# NOT YET EMITTED (future unlocks):
#   END     -> result + survivors + authoritative turn count -> outcome correlation.
#   HPSET   -> real absolute-HP events (dormant hook) -> confirmed (non-projected) KOs
#              and accurate remaining-HP for chip/threat analysis.
# =============================================================================
