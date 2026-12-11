#!/usr/bin/env python3
"""Verify a current manifest-bound observation without deciding task completion."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from validate_round import ID_RE, validate


def read_inside(root, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("missing evidence path")
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("evidence path must be relative inside shared root")
    path = (root / relative).resolve()
    path.relative_to(root)
    if not path.is_file():
        raise ValueError("missing evidence file: " + value)
    return path.read_bytes()


def verify(root, index, record, party, round_id, run_id):
    root = root.resolve()
    if not ID_RE.fullmatch(run_id):
        raise ValueError("invalid run id")
    selected, status = validate(root, index, round_id)
    if status != 0:
        raise ValueError(selected["reason"])
    if selected["closeout_profile"] != "baton_300" or party not in selected["participants"]:
        raise ValueError("round profile or registered observer does not permit this evidence")

    record = json.loads(read_inside(root, record).decode("utf-8"))
    identity = {"schema": 2, "party": party, "round": round_id, "run_id": run_id}
    if not isinstance(record, dict) or any(record.get(k) != v for k, v in identity.items()):
        raise ValueError("record schema, party, round or run id mismatch")
    if record.get("open_items") != [] or record.get("unprocessed_requests") != []:
        raise ValueError("open items or unprocessed requests")
    raw_log = read_inside(root, record.get("log"))
    if hashlib.sha256(raw_log).hexdigest() != record.get("log_sha256"):
        raise ValueError("log fingerprint mismatch")

    events = [json.loads(line) for line in raw_log.decode("utf-8").splitlines() if line.strip()]
    if len(events) < 2 or any(not isinstance(entry, dict) for entry in events):
        raise ValueError("invalid observation event stream")
    first, last = events[0], events[-1]
    if first.get("event") != "START" or last.get("event") != "WINDOW_SATISFIED":
        raise ValueError("a complete quiet-window observation is required")
    if any(entry.get("event") != "MINE_ATTRIBUTED" for entry in events[1:-1]):
        raise ValueError("observation contains an interruption or unattributed event")

    binding = {**identity, **{k: selected[k] for k in ("manifest", "manifest_sha256", "watch_files")}}
    for event in (first, last):
        if any(event.get(k) != v for k, v in binding.items()):
            raise ValueError("observation identity, manifest or watch set changed")
    interval = first.get("interval_sec")
    if first.get("window_sec") != 300 or first.get("max_minutes") != 5 or type(interval) is not int or not 10 <= interval <= 15:
        raise ValueError("observation does not match baton_300 timing")
    quiet, elapsed = last.get("quiet_sec"), last.get("elapsed_ms")
    if type(quiet) is not int or quiet < 300 or type(elapsed) is not int or elapsed // 1000 != quiet:
        raise ValueError("insufficient monotonic quiet time")

    snapshots = []
    for event, key in ((first, "baseline_sha256"), (last, "final_sha256")):
        snapshot = event.get(key)
        if not isinstance(snapshot, dict) or set(snapshot) != set(selected["watch_files"]):
            raise ValueError("missing or unexpected watch fingerprints")
        if not all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in snapshot.values()):
            raise ValueError("invalid watch fingerprint")
        snapshots.append(snapshot)
    if len(events) == 2 and snapshots[0] != snapshots[1]:
        raise ValueError("fingerprints changed without an attributed event")
    for name, expected in snapshots[1].items():
        if hashlib.sha256(read_inside(root, name)).hexdigest() != expected:
            raise ValueError("state changed; reread and process: " + name)

    return {"event": "CLOSEOUT_EVIDENCE_VERIFIED", "party": party, "round": round_id,
            "run_id": run_id, "quiet_sec": quiet, "completion_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--index", required=True)
    parser.add_argument("--record", required=True)
    parser.add_argument("--party", required=True)
    parser.add_argument("--round", required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    try:
        result = verify(args.root, args.index, args.record, args.party, args.round, args.run_id)
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        print(json.dumps({"event": "CLOSEOUT_BLOCKED", "reason": str(exc),
                          "completion_verified": False}, ensure_ascii=True))
        return 1
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
