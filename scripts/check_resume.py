#!/usr/bin/env python3
"""Read-only recovery checkpoint validation; never runs or wakes a model."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from attribution import parse_blocks

PREVIEW_FIELDS = ('verified_state', 'independent_work', 'next_action', 'waiting_for', 'limitations')
LEGACY_STATUSES = ('active', 'waiting', 'complete', 'cancelled')
# 关键词映射只用于历史对账；命中多个状态族即视为含混，交人工核对。
STATUS_HINTS = (
    ('active', re.compile(r'\bactive\b|(?<!未)进行中')),
    ('waiting', re.compile(r'\bwaiting\b|(?<!不)等待')),
    ('complete', re.compile(r'(?<![a-z])complete\b|(?<!未)完成')),
    ('cancelled', re.compile(r'\bcancel(?:l)?ed\b|(?<!未)取消')),
)


def check(root, checkpoint, party, round_id):
    root = root.resolve()
    def local(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError('missing path')
        raw = Path(value)
        if raw.is_absolute() or '..' in raw.parts:
            raise ValueError('path must be relative inside shared root')
        path = (root / raw).resolve()
        if root not in path.parents or not path.is_file():
            raise ValueError('missing or outside-root file')
        return path
    try:
        state = json.loads(local(checkpoint).read_text(encoding='utf-8'))
        if not isinstance(state, dict) or type(state.get('schema')) is not int or state['schema'] != 1:
            raise ValueError('invalid schema')
        if not party or not round_id or state.get('party') != party or state.get('round') != round_id:
            raise ValueError('party/round mismatch')
        for key in ('verified_state', 'independent_work', 'next_action', 'waiting_for', 'limitations'):
            if not isinstance(state.get(key), str) or not state[key].strip():
                raise ValueError('missing field: ' + key)
        if state.get('status') not in ('active', 'waiting', 'complete', 'cancelled'):
            raise ValueError('invalid status')
        paths = [local(state.get(key)) for key in ('entry', 'task_state', 'handoff')]
        cursor = state.get('cursor')
        if not isinstance(cursor, dict) or not isinstance(cursor.get('id'), str) or not re.fullmatch(r'[A-Za-z0-9_\-]+', cursor['id']):
            raise ValueError('invalid cursor')
        topic = local(cursor.get('file'))
        paths.append(topic)
        raw_files = {path: path.read_bytes() for path in paths}
        text = raw_files[topic].decode('utf-8')
        # Full message headers inside fenced examples are not live cursors.
        lines, fence = [], None
        for line in text.splitlines():
            marker = re.match(r'^\s*(`{3,}|~{3,})', line)
            if marker:
                token = marker[1]
                if fence is None:
                    fence = token
                elif token[0] == fence[0] and len(token) >= len(fence):
                    fence = None
                continue
            if fence is None:
                lines.append(line)
        if sum(msg_id == cursor['id'] for msg_id, _ in parse_blocks('\n'.join(lines))[1]) != 1:
            raise ValueError('cursor absent or duplicated; reread relevant messages')
        fingerprints = state.get('sha256')
        if not isinstance(fingerprints, dict):
            raise ValueError('missing fingerprints')
        changed = []
        for path in paths:
            rel = path.relative_to(root).as_posix()
            expected = fingerprints.get(rel)
            if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected):
                raise ValueError('missing/invalid fingerprint: ' + rel)
            if hashlib.sha256(raw_files[path]).hexdigest() != expected:
                changed.append(rel)
        if changed:
            return {'event': 'REFRESH_REQUIRED', 'changed': changed, 'instruction': 'reread state and messages before acting'}, 2
        return {'event': 'RESUME_READY', 'status': state['status'], 'next_action': state['next_action'], 'completion_verified': False}, 0
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError) as exc:
        return {'event': 'RECOVERY_BLOCKED', 'reason': str(exc), 'original_preserved': True}, 1


def _preview_path(root, value):
    """只读解析：越界立即拒绝；缺失文件由调用方登记为证据缺口。"""
    if not isinstance(value, str) or not value.strip():
        raise ValueError('missing path')
    raw = Path(value)
    if raw.is_absolute() or '..' in raw.parts:
        raise ValueError('path must be relative inside shared root: ' + value)
    path = (root / raw).resolve()
    if root not in path.parents:
        raise ValueError('path outside shared root: ' + value)
    return path


def preview_legacy(root, checkpoint, party, round_id):
    """历史只读对账：输出原身份、原状态、可判定映射与证据缺口，不改原件。"""
    root = root.resolve()
    try:
        path = _preview_path(root, checkpoint)
        if not path.is_file():
            raise ValueError('missing or outside-root file')
        raw = path.read_bytes()
        try:
            data = json.loads(raw.decode('utf-8'))
        except (UnicodeError, ValueError):
            raise ValueError('invalid JSON in legacy record')
        if not isinstance(data, dict):
            raise ValueError('legacy record is not an object')
        schema = data.get('schema')
        if type(schema) is not int or schema != 1:
            raise ValueError('unknown schema: ' + repr(schema))
        status_raw = data.get('status')
        missing, readable = [], [k for k in PREVIEW_FIELDS if isinstance(data.get(k), str) and data[k].strip()]
        for key in PREVIEW_FIELDS:
            if key not in readable:
                missing.append('missing field: ' + key)
        paths, fingerprints = {}, data.get('sha256')
        for key in ('entry', 'task_state', 'handoff'):
            value = data.get(key)
            if not isinstance(value, str) or not value.strip():
                missing.append('missing field: ' + key)
                continue
            # 越界路径是记录损坏，不是证据不足：直接阻塞，不当作可预览。
            target = _preview_path(root, value)
            rel = target.relative_to(root).as_posix()
            paths[key] = rel
            if not target.is_file():
                missing.append('missing file: ' + rel)
                continue
            expected = fingerprints.get(rel) if isinstance(fingerprints, dict) else None
            if isinstance(expected, str) and re.fullmatch(r'[0-9a-f]{64}', expected):
                if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
                    missing.append('changed since record: ' + rel)
            else:
                missing.append('no fingerprint: ' + rel)
        cursor = data.get('cursor')
        cursor_out = None
        if isinstance(cursor, dict):
            cursor_out = {'id': cursor.get('id'), 'file': cursor.get('file')}
            value = cursor.get('file')
            if not isinstance(value, str) or not value.strip():
                missing.append('missing field: cursor.file')
            else:
                cursor_path = _preview_path(root, value)
                rel = cursor_path.relative_to(root).as_posix()
                paths['cursor_file'] = rel
                if not cursor_path.is_file():
                    missing.append('missing file: ' + rel)
                else:
                    expected = fingerprints.get(rel) if isinstance(fingerprints, dict) else None
                    if isinstance(expected, str) and re.fullmatch(r'[0-9a-f]{64}', expected):
                        if hashlib.sha256(cursor_path.read_bytes()).hexdigest() != expected:
                            missing.append('changed since record: ' + rel)
                    else:
                        missing.append('no fingerprint: ' + rel)
        else:
            missing.append('missing cursor')
        base = {
            'event': 'LEGACY_PREVIEW',
            'preview_only': True,
            'schema': schema,
            'original': {'party': data.get('party'), 'round': data.get('round'), 'status': status_raw},
            'requested': {'party': party, 'round': round_id},
            'identity_match': {'party': data.get('party') == party, 'round': data.get('round') == round_id},
            'readable_fields': readable,
            'missing_evidence': missing,
            'paths': paths,
            'cursor': cursor_out,
            'instruction': 'preview only; original bytes untouched; confirm mapping before reuse',
        }
        if status_raw in LEGACY_STATUSES:
            base['mapping'] = {'status': status_raw, 'decision': 'direct', 'from': status_raw,
                               'requires_human_review': False}
            return base, 0
        if not isinstance(status_raw, str) or not status_raw.strip():
            base['event'] = 'LEGACY_REVIEW_REQUIRED'
            base['reason'] = 'status field missing or not a string'
            base['candidates'] = []
            return base, 2
        matched = [name for name, pattern in STATUS_HINTS if pattern.search(status_raw.lower())]
        if len(matched) == 1:
            base['mapping'] = {'status': matched[0], 'decision': 'keyword', 'from': status_raw,
                               'basis': 'status text matched exactly one known status family',
                               'requires_human_review': True}
            return base, 0
        base['event'] = 'LEGACY_REVIEW_REQUIRED'
        base['reason'] = ('ambiguous status text: no known status family' if not matched
                          else 'ambiguous status text: matches ' + ', '.join(matched))
        base['candidates'] = [{'status': name} for name in matched]
        return base, 2
    except (OSError, UnicodeError, ValueError, TypeError, RecursionError) as exc:
        return {'event': 'RECOVERY_BLOCKED', 'reason': str(exc), 'original_preserved': True}, 1


def _emit(payload):
    """JSON 一律按 UTF-8 输出，中文路径与原文不随控制台代码页变形。"""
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
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--party', required=True)
    parser.add_argument('--round', dest='round_id', required=True)
    parser.add_argument('--preview-legacy', action='store_true',
                        help='read-only legacy record preview; never proves a resumable state')
    args = parser.parse_args()
    if args.preview_legacy:
        result, code = preview_legacy(args.root, args.checkpoint, args.party, args.round_id)
    else:
        result, code = check(args.root, args.checkpoint, args.party, args.round_id)
    _emit(result)
    return code


if __name__ == '__main__':
    sys.exit(main())
