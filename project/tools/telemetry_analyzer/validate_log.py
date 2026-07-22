#!/usr/bin/env python3
"""Telemetry JSONL log validator (HOST-SIDE, CLI + importable).

Confirms every telemetry line is a well-formed event of its type and flags the
known mod-side bug classes plus generic schema violations. Two layers, because
plain JSON Schema CANNOT see duplicate object keys:

  Layer A -- PARSE layer (reuses analyze.iter_events):
      `analyze.py` ships a strict parser (`_no_dup_pairs_hook` + `DuplicateKeyError`)
      surfaced via `iter_events(lines, drops=...)`. Each dup-key line lands in
      `drops` -- the documented TURN `active`-map benched-mon bug. JSON Schema
      can never catch this (the parser collapses dup keys, last-wins), so it is a
      PARSE-layer check, reported as class DUP_KEY.

  Layer B -- SCHEMA layer (jsonschema Draft202012Validator):
      Each parsed event dict is routed by its `ev` field to schemas/<ev>.json and
      validated, collecting ALL violations per line via `iter_errors`. Catches
      required/type/enum/range -- e.g. MOVE.prio out of -7..5 (garbage-prio class),
      DMG.eff not in {0,0.25,0.5,1,2,4}, DMG missing eff/dmg (missing-fields class).
      Reported as class SCHEMA. An event whose `ev` has no schema -> UNKNOWN_EV.

Default = report-only, exit 0 (tolerant, like the analyzer; today's real captures
legitimately contain the known bugs). `--strict` = nonzero exit if ANY issue.

Usage:
    python3 validate_log.py [logfile]              # default: build/Luminescent_ExLaunch/socket.log
    python3 validate_log.py path/to/log --strict   # exit 1 if ANY issue
    cat socket.log | python3 validate_log.py -
    python3 validate_log.py log --json             # machine-readable report
"""

import sys
import os
import json
import argparse
from collections import OrderedDict, Counter

# Reuse the analyzer's PROVEN strict parser. Do NOT re-implement parsing.
import analyze

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_DIR = os.path.join(HERE, "schemas")

# ev -> schema filename. Only these get schema-validated; any other parsed `ev`
# is reported as UNKNOWN_EV (no contract yet).
EVENT_SCHEMAS = OrderedDict([
    ("START", "start.json"),
    ("DMG", "dmg.json"),
    ("HPSET", "hpset.json"),
    ("TURN", "turn.json"),
    ("SWITCH", "switch.json"),
    ("MOVE", "move.json"),
    ("FAINT", "faint.json"),
    ("WEATHER", "weather.json"),
    ("TERRAIN", "terrain.json"),
])

# Issue classes
DUP_KEY = "DUP_KEY"
SCHEMA = "SCHEMA"
UNKNOWN_EV = "UNKNOWN_EV"

_JSONSCHEMA_HELP = (
    "validate_log.py requires the 'jsonschema' package for schema validation.\n"
    "Install it (dev-only; analyze.py itself stays stdlib-only):\n"
    "    pip install jsonschema>=4.25\n"
    "or, with the test extras:\n"
    "    pip install -e 'tools/telemetry_analyzer[dev]'"
)


def _load_validators():
    """Build {ev: Draft202012Validator} with cross-file $ref resolution.

    Schemas $ref the shared _envelope.json by relative id; we register every
    schema file (keyed by its $id, e.g. "telemetry/move.json") plus a bare-name
    alias ("_envelope.json", "move.json", ...) into a `referencing` registry so
    the relative `$ref: "_envelope.json"` resolves. Imports jsonschema lazily so
    the CLI degrades with a clear message on a bare interpreter.
    """
    try:
        from jsonschema import Draft202012Validator
        from referencing import Registry, Resource
        from referencing.jsonschema import DRAFT202012
    except ImportError as exc:  # pragma: no cover - exercised manually
        raise SystemExit("%s\n(import error: %s)" % (_JSONSCHEMA_HELP, exc))

    # Load every schema file once.
    docs = {}  # filename -> parsed schema dict
    for fname in os.listdir(SCHEMA_DIR):
        if not fname.endswith(".json"):
            continue
        with open(os.path.join(SCHEMA_DIR, fname), "r", encoding="utf-8") as f:
            docs[fname] = json.load(f)

    # Register each schema under BOTH its $id and its bare filename so relative
    # refs ("_envelope.json", "_envelope.json#/$defs/slot") resolve regardless
    # of the referrer's base URI.
    resources = []
    for fname, schema in docs.items():
        resource = Resource.from_contents(schema, default_specification=DRAFT202012)
        resources.append((fname, resource))
        sid = schema.get("$id")
        if sid and sid != fname:
            resources.append((sid, resource))
    registry = Registry().with_resources(resources)

    validators = OrderedDict()
    for ev, fname in EVENT_SCHEMAS.items():
        validators[ev] = Draft202012Validator(docs[fname], registry=registry)
    return validators


class Issue(object):
    """One validation issue. cls in {DUP_KEY, SCHEMA, UNKNOWN_EV}."""

    __slots__ = ("lineno", "ev", "cls", "path", "message", "t")

    def __init__(self, lineno, ev, cls, message, path=None, t=None):
        self.lineno = lineno
        self.ev = ev
        self.cls = cls
        self.message = message
        self.path = path
        self.t = t

    def as_dict(self):
        return OrderedDict([
            ("lineno", self.lineno),
            ("ev", self.ev),
            ("class", self.cls),
            ("path", self.path),
            ("t", self.t),
            ("message", self.message),
        ])

    def render(self):
        loc = "line=%-4s ev=%-8s" % (self.lineno, self.ev)
        if self.cls == DUP_KEY:
            tnote = " t=%s" % self.t if self.t is not None else ""
            return "%s %-10s%s  %s" % (loc, self.cls, tnote, self.message)
        where = (" %s" % self.path) if self.path else ""
        return "%s %-10s%s  %s" % (loc, self.cls, where, self.message)


def validate_lines(lines, validators=None):
    """Validate an iterable of raw log lines. Returns (issues, stats).

    issues: list[Issue]. stats: OrderedDict of counts (lines, events, per-class).
    Layer A (dup-key) reuses analyze.iter_events' `drops`; Layer B schema-validates
    every parsed event, collecting all errors per line.
    """
    if validators is None:
        validators = _load_validators()

    lines = list(lines)
    drops = []
    events = list(analyze.iter_events(lines, drops=drops))

    issues = []

    # --- Layer A: PARSE-layer dup-key flags (JSON Schema cannot see these) ---
    for d in drops:
        issues.append(Issue(
            lineno=d.get("lineno"),
            ev=d.get("ev") or "?",
            cls=DUP_KEY,
            t=d.get("t"),
            message="duplicate JSON keys (invalid line) "
                    "(benched-mon active-map bug)",
        ))

    # --- Layer B: SCHEMA-layer validation per parsed event ---
    for lineno, event in events:
        ev = event.get("ev")
        validator = validators.get(ev)
        if validator is None:
            issues.append(Issue(
                lineno=lineno, ev=ev or "?", cls=UNKNOWN_EV,
                message="no schema for event type %r (no data contract yet)" % ev,
            ))
            continue
        errs = sorted(validator.iter_errors(event), key=lambda e: list(e.path))
        for e in errs:
            issues.append(Issue(
                lineno=lineno, ev=ev, cls=SCHEMA,
                path=e.json_path, message=e.message, t=event.get("t"),
            ))

    by_class = Counter(i.cls for i in issues)
    stats = OrderedDict([
        ("lines", len(lines)),
        ("events", len(events)),
        ("dup_key", by_class.get(DUP_KEY, 0)),
        ("schema_violations", by_class.get(SCHEMA, 0)),
        ("unknown_ev", by_class.get(UNKNOWN_EV, 0)),
        ("total_issues", len(issues)),
    ])
    return issues, stats


def _read_lines(path):
    if path == "-":
        return sys.stdin.read().splitlines()
    if not os.path.exists(path):
        raise SystemExit("log file not found: %s" % path)
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Telemetry JSONL log validator (host-side). Parse-layer dup-key "
                    "check + per-event JSON Schema validation.")
    parser.add_argument("logfile", nargs="?",
                        default="build/Luminescent_ExLaunch/socket.log",
                        help="log file path, or '-' for stdin "
                             "(default: build/Luminescent_ExLaunch/socket.log)")
    parser.add_argument("--strict", action="store_true",
                        help="exit non-zero if ANY issue is found (for CI / Tier-2 gating)")
    parser.add_argument("--json", action="store_true",
                        help="emit a machine-readable JSON report instead of text")
    args = parser.parse_args(argv)

    lines = _read_lines(args.logfile)
    issues, stats = validate_lines(lines)

    if args.json:
        out = OrderedDict([
            ("source", args.logfile),
            ("stats", stats),
            ("issues", [i.as_dict() for i in issues]),
        ])
        print(json.dumps(out, indent=2))
    else:
        print("Telemetry LOG VALIDATOR")
        print("source: %s" % args.logfile)
        print("%d line(s), %d event(s)" % (stats["lines"], stats["events"]))
        print("")
        if issues:
            # group by class for a clear report
            for cls in (DUP_KEY, SCHEMA, UNKNOWN_EV):
                group = [i for i in issues if i.cls == cls]
                if not group:
                    continue
                print("-- %s (%d) %s" % (cls, len(group), "-" * (60 - len(cls))))
                for i in sorted(group, key=lambda x: (x.lineno or 0, x.path or "")):
                    print("  " + i.render())
                print("")
        else:
            print("no issues found.")
        print("SUMMARY: %d lines, %d events, %d dup-key, %d schema violations, "
              "%d unknown-ev (%d total issues)"
              % (stats["lines"], stats["events"], stats["dup_key"],
                 stats["schema_violations"], stats["unknown_ev"],
                 stats["total_issues"]))

    if args.strict and stats["total_issues"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
