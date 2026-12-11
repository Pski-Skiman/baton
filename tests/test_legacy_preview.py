import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/check_resume.py'
TOPIC = '[2026-10-06 12:00:00 +08:00] codex -> reviewer: [id=codex-old-001] [type=FIN] scoped closeout\n'


class LegacyPreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name, data in (('entry.md', b'entry'), ('state.md', b'state'),
                           ('handoff.md', b'handoff'), ('topic.md', TOPIC.encode('utf-8'))):
            (self.root / name).write_bytes(data)
        self.record = {
            'schema': 1, 'party': 'Codex', 'round': 'R-old',
            'status': 'scoped closeout complete; response ending',
            'verified_state': 'reloaded', 'independent_work': 'none', 'next_action': 'read entry',
            'waiting_for': 'none', 'limitations': 'fresh sessions untested',
            'entry': 'entry.md', 'task_state': 'state.md', 'handoff': 'handoff.md',
            'cursor': {'file': 'topic.md', 'id': 'codex-old-001'},
            'sha256': {name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
                       for name in ('entry.md', 'state.md', 'handoff.md', 'topic.md')},
        }
        self.write_record()

    def write_record(self, raw=None, **overrides):
        if raw is None:
            data = dict(self.record)
            data.update(overrides)
            raw = json.dumps(data, ensure_ascii=False)
        (self.root / 'record.json').write_text(raw, encoding='utf-8')

    def run_preview(self, expected, event, party='Codex', round_id='R-old'):
        before = (self.root / 'record.json').read_bytes()
        command = [sys.executable, str(SCRIPT), '--root', str(self.root), '--checkpoint', 'record.json',
                   '--party', party, '--round', round_id, '--preview-legacy']
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(expected, result.returncode, result.stderr + result.stdout)
        payload = json.loads(result.stdout)
        self.assertEqual(event, payload['event'])
        self.assertEqual(before, (self.root / 'record.json').read_bytes())
        self.assertTrue(payload['preview_only'] if event == 'LEGACY_PREVIEW' else True)
        return payload

    def test_direct_enum_status_previews_without_review(self):
        self.write_record(status='active')
        payload = self.run_preview(0, 'LEGACY_PREVIEW')
        self.assertEqual('direct', payload['mapping']['decision'])
        self.assertEqual('active', payload['mapping']['status'])
        self.assertFalse(payload['mapping']['requires_human_review'])
        self.assertEqual({'party': True, 'round': True}, payload['identity_match'])

    def test_keyword_status_is_previewed_but_flagged(self):
        self.write_record()
        payload = self.run_preview(0, 'LEGACY_PREVIEW')
        self.assertEqual('complete', payload['mapping']['status'])
        self.assertEqual('keyword', payload['mapping']['decision'])
        self.assertTrue(payload['mapping']['requires_human_review'])
        self.assertEqual('scoped closeout complete; response ending', payload['mapping']['from'])
        self.assertEqual('scoped closeout complete; response ending', payload['original']['status'])

    def test_ambiguous_status_requires_human_decision(self):
        self.write_record(status='waiting for complete closeout')
        payload = self.run_preview(2, 'LEGACY_REVIEW_REQUIRED')
        self.assertEqual(['waiting', 'complete'], [item['status'] for item in payload['candidates']])
        self.assertNotIn('mapping', payload)

    def test_unknown_status_requires_human_decision(self):
        self.write_record(status='paused pending review')
        payload = self.run_preview(2, 'LEGACY_REVIEW_REQUIRED')
        self.assertEqual([], payload['candidates'])

    def test_missing_status_is_not_a_preview(self):
        record = dict(self.record)
        record.pop('status')
        self.write_record(raw=json.dumps(record, ensure_ascii=False))
        self.run_preview(2, 'LEGACY_REVIEW_REQUIRED')

    def test_corrupt_record_is_blocked(self):
        for raw in ('{', '[]', '{"schema": 2, "status": "active"}', '{"schema": "1"}', 'null'):
            with self.subTest(raw=raw):
                self.write_record(raw=raw)
                self.run_preview(1, 'RECOVERY_BLOCKED')

    def test_outside_path_blocks_instead_of_previewing(self):
        self.write_record(entry='../outside.md')
        blocked = self.run_preview(1, 'RECOVERY_BLOCKED')
        self.assertIn('relative', blocked['reason'])

    def test_stale_fingerprint_is_evidence_not_a_block(self):
        (self.root / 'state.md').write_bytes(b'state changed later')
        payload = self.run_preview(0, 'LEGACY_PREVIEW')
        self.assertIn('changed since record: state.md', payload['missing_evidence'])

    def test_missing_file_is_evidence_not_a_block(self):
        (self.root / 'handoff.md').unlink()
        payload = self.run_preview(0, 'LEGACY_PREVIEW')
        self.assertIn('missing file: handoff.md', payload['missing_evidence'])

    def test_identity_mismatch_is_reported_not_blocked(self):
        payload = self.run_preview(0, 'LEGACY_PREVIEW', party='other', round_id='R-new')
        self.assertEqual({'party': False, 'round': False}, payload['identity_match'])

    def test_normal_mode_still_blocks_the_legacy_status(self):
        self.write_record()
        command = [sys.executable, str(SCRIPT), '--root', str(self.root), '--checkpoint', 'record.json',
                   '--party', 'Codex', '--round', 'R-old']
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(1, result.returncode, result.stderr + result.stdout)
        self.assertEqual('invalid status', json.loads(result.stdout)['reason'])


if __name__ == '__main__':
    unittest.main()
