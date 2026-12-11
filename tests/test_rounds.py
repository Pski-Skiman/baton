import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/validate_round.py'
INDEX = '_轮次/index.json'


class RoundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def add_round(self, rid, state='open', owner='codex', participants=None, profile='baton_300',
                  topics=None, watch_files=None, manifest_id=None):
        base = '_轮次/' + rid
        task = base + '/事项表.md'
        topic = base + '/话题.md'
        self.write(task, 'P-001 已完成\n')
        self.write(topic, '[2026-12-06T09:00:00+08:00] reviewer -> codex: [id=' + rid + '-001] [type=TASK] demo\n')
        topics = [topic] if topics is None else topics
        if watch_files is None:
            watch_files = [task, topic] if profile == 'baton_300' else []
        manifest = {
            'schema': 1,
            'id': manifest_id if manifest_id is not None else rid,
            'owner': owner,
            'participants': list(participants) if participants is not None else ['codex', 'reviewer'],
            'task_state': task,
            'topics': topics,
            'closeout_profile': profile,
            'watch_files': watch_files,
        }
        self.write(base + '/round.json', json.dumps(manifest, ensure_ascii=False))
        return {'id': rid, 'state': state, 'manifest': base + '/round.json'}

    def write_index(self, rounds, schema=1, rel=INDEX):
        payload = json.dumps({'schema': schema, 'rounds': rounds}, ensure_ascii=False)
        return self.write(rel, payload)

    def run_tool(self, expected, event, round_id=None, include_archived=False, index=INDEX):
        before = (self.root / index).read_bytes()
        command = [sys.executable, str(SCRIPT), '--root', str(self.root), '--index', index]
        if round_id is not None:
            command += ['--round', round_id]
        if include_archived:
            command += ['--include-archived']
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(expected, result.returncode, result.stderr + result.stdout)
        payload = json.loads(result.stdout)
        self.assertEqual(event, payload['event'])
        self.assertEqual(before, (self.root / index).read_bytes())
        return payload

    def test_single_open_round_is_ready(self):
        entry = self.add_round('R-open')
        self.write_index([entry])
        payload = self.run_tool(0, 'ROUND_READY')
        self.assertEqual('R-open', payload['id'])
        self.assertEqual('codex', payload['owner'])
        self.assertEqual('_轮次/R-open/事项表.md', payload['task_state'])
        self.assertEqual(['_轮次/R-open/话题.md'], payload['topics'])
        self.assertEqual('baton_300', payload['closeout_profile'])

    def test_two_open_rounds_same_topic_name_require_selection(self):
        first = self.add_round('R-a')
        second = self.add_round('R-b')
        self.write_index([first, second])
        payload = self.run_tool(2, 'ROUND_SELECTION_REQUIRED')
        self.assertEqual(2, len(payload['rounds']))
        self.assertEqual(['R-a', 'R-b'], [item['id'] for item in payload['rounds']])

    def test_zero_rounds_reports_current_status(self):
        self.write_index([])
        payload = self.run_tool(2, 'ROUND_SELECTION_REQUIRED')
        self.assertEqual([], payload['rounds'])

    def test_explicit_round_selects_only_that_round(self):
        first = self.add_round('R-a')
        second = self.add_round('R-b')
        self.write_index([first, second])
        payload = self.run_tool(0, 'ROUND_READY', round_id='R-b')
        self.assertEqual('R-b', payload['id'])
        self.assertEqual(['_轮次/R-b/话题.md'], payload['topics'])

    def test_archived_round_is_read_only_history(self):
        entry = self.add_round('R-old', state='archived')
        self.write_index([entry])
        blocked = self.run_tool(1, 'ROUND_BLOCKED', round_id='R-old')
        self.assertIn('archived', blocked['reason'])
        history = self.run_tool(0, 'ROUND_READY', round_id='R-old', include_archived=True)
        self.assertEqual('archived', history['state'])
        self.assertTrue(history['read_only'])

    def test_unknown_round_lists_candidates(self):
        entry = self.add_round('R-a')
        self.write_index([entry])
        payload = self.run_tool(1, 'ROUND_BLOCKED', round_id='R-absent')
        self.assertEqual([{'id': 'R-a', 'state': 'open'}], payload['candidates'])

    def test_manifest_id_mismatch_blocks(self):
        entry = self.add_round('R-a', manifest_id='R-other')
        self.write_index([entry])
        self.run_tool(1, 'ROUND_BLOCKED')

    def test_duplicate_id_and_manifest_block(self):
        entry = self.add_round('R-a')
        self.write_index([entry, dict(entry)])
        self.run_tool(1, 'ROUND_BLOCKED')
        self.write_index([entry, {'id': 'R-b', 'state': 'open', 'manifest': entry['manifest']}])
        self.run_tool(1, 'ROUND_BLOCKED')

    def test_path_escape_and_missing_file_block(self):
        entry = self.add_round('R-a', topics=['../outside.md'])
        self.write_index([entry])
        self.run_tool(1, 'ROUND_BLOCKED')
        entry = self.add_round('R-a')
        self.write_index([entry])
        (self.root / '_轮次/R-a/话题.md').unlink()
        self.run_tool(1, 'ROUND_BLOCKED')
        entry = self.add_round('R-a', topics=['C:/Windows/win.ini'])
        self.write_index([entry])
        self.run_tool(1, 'ROUND_BLOCKED')

    def test_duplicate_topics_and_watch_entries_block(self):
        entry = self.add_round('R-a', topics=['_轮次/R-a/话题.md', '_轮次/R-a/话题.md'])
        self.write_index([entry])
        self.run_tool(1, 'ROUND_BLOCKED')
        entry = self.add_round('R-a', watch_files=['_轮次/R-a/事项表.md', '_轮次/R-a/事项表.md',
                                                   '_轮次/R-a/话题.md'])
        self.write_index([entry])
        self.run_tool(1, 'ROUND_BLOCKED')

    def test_baton_300_requires_task_state_and_topics_watched(self):
        entry = self.add_round('R-a', watch_files=['_轮次/R-a/事项表.md'])
        self.write_index([entry])
        payload = self.run_tool(1, 'ROUND_BLOCKED')
        self.assertIn('watch_files', payload['reason'])
        plain = self.add_round('R-plain', profile='task_conditions')
        self.write_index([plain])
        self.run_tool(0, 'ROUND_READY')

    def test_owner_must_be_registered_participant(self):
        entry = self.add_round('R-a', owner='codex', participants=['reviewer'])
        self.write_index([entry])
        self.run_tool(1, 'ROUND_BLOCKED')

    def test_new_participant_ids_match_message_prefix_contract(self):
        for owner, participants, reason in (
            ('codex-review', ['codex-review'], 'invalid owner'),
            ('codex', ['codex', 'other-review'], 'invalid participant entry'),
            ('Codex', ['Codex'], 'invalid owner'),
        ):
            with self.subTest(owner=owner, participants=participants):
                self.write_index([self.add_round('R-a', owner=owner, participants=participants)])
                self.assertIn(reason, self.run_tool(1, 'ROUND_BLOCKED')['reason'])
        self.write_index([self.add_round('R-a', owner='codex_review', participants=['codex_review'])])
        self.assertEqual('codex_review', self.run_tool(0, 'ROUND_READY')['owner'])

    def test_optional_watch_files_must_be_a_list_if_present(self):
        topic = '_轮次/R-a/话题.md'
        entry = self.add_round('R-a', profile='task_conditions', watch_files=topic)
        self.write_index([entry])
        self.assertIn('watch_files', self.run_tool(1, 'ROUND_BLOCKED')['reason'])
        entry = self.add_round('R-a', profile='task_conditions', watch_files=[topic])
        self.assertEqual([topic], self.run_tool(0, 'ROUND_READY')['watch_files'])
        path = self.root / entry['manifest']
        manifest = json.loads(path.read_text(encoding='utf-8'))
        del manifest['watch_files']
        self.write(entry['manifest'], json.dumps(manifest))
        self.assertEqual([], self.run_tool(0, 'ROUND_READY')['watch_files'])
        manifest['watch_files'] = None
        self.write(entry['manifest'], json.dumps(manifest))
        self.assertIn('watch_files', self.run_tool(1, 'ROUND_BLOCKED')['reason'])

    def test_invalid_index_and_manifest_schema_block(self):
        entry = self.add_round('R-a')
        self.write_index([entry], schema=2)
        self.run_tool(1, 'ROUND_BLOCKED')
        self.write_index([entry], schema='1')
        self.run_tool(1, 'ROUND_BLOCKED')
        self.write('_轮次/index.json', '[]')
        self.run_tool(1, 'ROUND_BLOCKED')
        self.write('_轮次/index.json', '{')
        self.run_tool(1, 'ROUND_BLOCKED')
        self.write_index([entry])
        manifest = json.loads((self.root / '_轮次/R-a/round.json').read_text(encoding='utf-8'))
        manifest['schema'] = True
        (self.root / '_轮次/R-a/round.json').write_text(json.dumps(manifest), encoding='utf-8')
        self.run_tool(1, 'ROUND_BLOCKED')

    def test_invalid_round_states_block(self):
        entry = self.add_round('R-a')
        entry['state'] = 'paused'
        self.write_index([entry])
        self.run_tool(1, 'ROUND_BLOCKED')


if __name__ == '__main__':
    unittest.main()
