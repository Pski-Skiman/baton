#!/usr/bin/env python3
"""Read-only round index resolution; never writes, runs or wakes a model."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ID_RE = re.compile(r'[A-Za-z0-9_\-]+')
PARTY_ID_RE = re.compile(r'[a-z0-9_]+')
STATES = ('open', 'archived')
PROFILES = ('baton_300', 'task_conditions')


def _rel(root, value, what):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('missing path: ' + what)
    raw = Path(value)
    if raw.is_absolute() or '..' in raw.parts:
        raise ValueError('path must be relative inside shared root: ' + value)
    path = (root / raw).resolve()
    if path != root and root not in path.parents:
        raise ValueError('path outside shared root: ' + value)
    return path


def _touch(path, what, rel):
    if not path.is_file():
        raise ValueError('missing file: ' + what + ' -> ' + rel)
    try:
        with path.open('rb') as handle:
            handle.read(1)
    except OSError as exc:
        raise ValueError('unreadable file: ' + what + ' -> ' + rel + ' (' + str(exc.strerror) + ')')


def _load(root, value, what):
    path = _rel(root, value, what)
    if not path.is_file():
        raise ValueError('missing file: ' + what + ' -> ' + _posix(root, path))
    try:
        raw = path.read_bytes()
        return path, json.loads(raw.decode('utf-8')), hashlib.sha256(raw).hexdigest()
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError('invalid JSON: ' + what + ' (' + str(exc) + ')')


def _posix(root, path):
    return path.relative_to(root).as_posix()


def _path_list(root, values, what):
    if not isinstance(values, list) or not values:
        raise ValueError('invalid ' + what)
    seen, paths = [], []
    for value in values:
        path = _rel(root, value, what)
        key = str(path).lower()
        if key in seen:
            raise ValueError('duplicate ' + what + ': ' + str(value))
        seen.append(key)
        _touch(path, what, str(value))
        paths.append(path)
    return paths


def load_manifest(root, rel, index_id=None):
    path, data, digest = _load(root, rel, 'manifest')
    if not isinstance(data, dict):
        raise ValueError('manifest is not an object: ' + rel)
    if type(data.get('schema')) is not int or data['schema'] != 1:
        raise ValueError('unknown manifest schema: ' + rel)
    round_id = data.get('id')
    if not isinstance(round_id, str) or not ID_RE.fullmatch(round_id):
        raise ValueError('invalid manifest id: ' + rel)
    if index_id is not None and round_id != index_id:
        raise ValueError('manifest id ' + repr(round_id) + ' does not match index id ' + index_id)
    owner = data.get('owner')
    if not isinstance(owner, str) or not PARTY_ID_RE.fullmatch(owner):
        raise ValueError('invalid owner in ' + rel)
    participants = data.get('participants')
    if not isinstance(participants, list) or not participants:
        raise ValueError('invalid participants in ' + rel)
    known = set()
    for item in participants:
        if not isinstance(item, str) or not PARTY_ID_RE.fullmatch(item):
            raise ValueError('invalid participant entry in ' + rel)
        if item in known:
            raise ValueError('duplicate participant in ' + rel)
        known.add(item)
    if owner not in known:
        raise ValueError('owner not registered in participants: ' + rel)
    closeout = data.get('closeout_profile')
    if closeout not in PROFILES:
        raise ValueError('invalid closeout_profile in ' + rel)
    task_state = _rel(root, data.get('task_state'), 'task_state')
    _touch(task_state, 'task_state', _posix(root, task_state))
    topics = _path_list(root, data.get('topics'), 'topics')
    watch = data.get('watch_files', [])
    if not isinstance(watch, list):
        raise ValueError('watch_files must be a list in ' + rel)
    watch_paths = _path_list(root, watch, 'watch_files') if watch else []
    if closeout == 'baton_300':
        watched = [str(p).lower() for p in watch_paths]
        for required, label in [(task_state, 'task_state')] + [(t, 'topics') for t in topics]:
            if str(required).lower() not in watched:
                raise ValueError('baton_300 watch_files must include ' + label + ': ' + _posix(root, required))
    return {
        'id': round_id,
        'owner': owner,
        'participants': participants,
        'closeout_profile': closeout,
        'task_state': _posix(root, task_state),
        'topics': [_posix(root, p) for p in topics],
        'watch_files': [_posix(root, p) for p in watch_paths],
        'manifest': _posix(root, path),
        'manifest_sha256': digest,
    }


def validate(root, index_rel, round_id=None, include_archived=False):
    root = root.resolve()
    try:
        index_path, index, _ = _load(root, index_rel, 'index')
        if not isinstance(index, dict):
            raise ValueError('index is not an object: ' + index_rel)
        if type(index.get('schema')) is not int or index['schema'] != 1:
            raise ValueError('unknown index schema: ' + index_rel)
        entries = index.get('rounds')
        if not isinstance(entries, list):
            raise ValueError('rounds must be a list: ' + index_rel)
        rounds, seen_ids, seen_manifests = [], [], []
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError('round entry is not an object: ' + index_rel)
            rid = entry.get('id')
            if not isinstance(rid, str) or not ID_RE.fullmatch(rid):
                raise ValueError('invalid round id in ' + index_rel)
            if rid in seen_ids:
                raise ValueError('duplicate round id: ' + rid)
            seen_ids.append(rid)
            if entry.get('state') not in STATES:
                raise ValueError('invalid round state for ' + rid)
            manifest_path = _rel(root, entry.get('manifest'), 'manifest of ' + rid)
            if str(manifest_path).lower() in seen_manifests:
                raise ValueError('duplicate manifest path in ' + index_rel)
            seen_manifests.append(str(manifest_path).lower())
            rounds.append({'id': rid, 'state': entry['state'], 'manifest': _posix(root, manifest_path)})

        if round_id is not None:
            matched = [item for item in rounds if item['id'] == round_id]
            if not matched:
                return {'event': 'ROUND_BLOCKED', 'reason': 'unknown round id: ' + round_id,
                        'candidates': [{'id': item['id'], 'state': item['state']} for item in rounds]}, 1
            chosen = matched[0]
            if chosen['state'] == 'archived' and not include_archived:
                return {'event': 'ROUND_BLOCKED', 'round': chosen['id'],
                        'reason': 'archived round is read-only and not eligible for recovery',
                        'instruction': 'read history with --include-archived; do not resume writes'}, 1
            manifest = load_manifest(root, chosen['manifest'], chosen['id'])
            result = {'event': 'ROUND_READY', 'state': chosen['state']}
            result.update(manifest)
            if chosen['state'] == 'archived':
                result['read_only'] = True
            return result, 0

        open_rounds = [item for item in rounds if item['state'] == 'open']
        if not open_rounds:
            return {'event': 'ROUND_SELECTION_REQUIRED', 'rounds': [],
                    'reason': 'no open round registered in ' + _posix(root, index_path)}, 2
        manifests = {}
        for item in open_rounds:
            manifests[item['id']] = load_manifest(root, item['manifest'], item['id'])
        if len(open_rounds) > 1:
            return {'event': 'ROUND_SELECTION_REQUIRED',
                    'rounds': [{'id': item['id'], 'state': item['state'], 'manifest': item['manifest']}
                               for item in open_rounds],
                    'reason': 'multiple open rounds; name one with --round'}, 2
        only = open_rounds[0]
        result = {'event': 'ROUND_READY', 'state': only['state']}
        result.update(manifests[only['id']])
        return result, 0
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError) as exc:
        return {'event': 'ROUND_BLOCKED', 'reason': str(exc), 'original_preserved': True}, 1


def _emit(payload):
    """JSON 一律按 UTF-8 输出，中文路径不随控制台代码页变形。"""
    text = json.dumps(payload, ensure_ascii=False) + '\n'
    buffer = getattr(sys.stdout, 'buffer', None)
    if buffer is None:
        sys.stdout.write(text)
        return
    buffer.write(text.encode('utf-8'))
    buffer.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--index', required=True)
    parser.add_argument('--round', dest='round_id', default=None)
    parser.add_argument('--include-archived', action='store_true')
    args = parser.parse_args()
    result, code = validate(args.root, args.index, args.round_id, args.include_archived)
    _emit(result)
    return code


if __name__ == '__main__':
    sys.exit(main())
