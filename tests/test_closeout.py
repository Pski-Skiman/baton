import hashlib
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_closeout
import quiet_window_watch as watcher


class CloseoutTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.index = {"schema": 1, "rounds": [
            {"id": "R-demo", "state": "open", "manifest": "round.json"}
        ]}
        self.manifest = {"schema": 1, "id": "R-demo", "owner": "codex",
                         "participants": ["codex", "reviewer"], "closeout_profile": "baton_300",
                         "task_state": "事项.md", "topics": ["话题.md"],
                         "watch_files": ["事项.md", "话题.md"]}
        self.topic = self.root / "话题.md"
        self.topic.write_text("Topic\n", encoding="utf-8")
        (self.root / "事项.md").write_text("Task\n", encoding="utf-8")
        self.write_json("index.json", self.index)
        self.write_json("round.json", self.manifest)

    def write_json(self, name, value):
        (self.root / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def watch(self, change=None, at=10, me="codex"):
        now = 0
        args = ["watch", "--dir", str(self.root), "--me", me,
                "--manifest", "round.json", "--run-id", "run-1"]

        def sleep(seconds):
            nonlocal now
            now += seconds
            if change and now == at:
                change()

        output = io.StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(output), \
                patch.object(watcher.time, "monotonic", side_effect=lambda: now), \
                patch.object(watcher.time, "sleep", side_effect=sleep):
            code = watcher.main()
        return code, [json.loads(line) for line in output.getvalue().splitlines()]

    def add(self, party):
        with self.topic.open("a", encoding="utf-8") as out:
            out.write(f"[sample] {party} -> codex: [id={party}-task-001] [type=TASK] demo\n")

    def save_evidence(self, events, **updates):
        raw = "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events).encode("utf-8")
        (self.root / "window.jsonl").write_bytes(raw)
        record = {"schema": 2, "party": "codex", "round": "R-demo", "run_id": "run-1",
                  "log": "window.jsonl", "log_sha256": hashlib.sha256(raw).hexdigest(),
                  "open_items": [], "unprocessed_requests": []}
        self.write_json("evidence.json", {**record, **updates})

    def verify(self, party="codex", round_id="R-demo", run_id="run-1"):
        return check_closeout.verify(self.root, "index.json", "evidence.json", party, round_id, run_id)

    def test_success_and_own_append_keep_current_evidence(self):
        code, events = self.watch(change=lambda: self.add("codex"))
        self.assertEqual(code, 0)
        self.assertEqual([e["event"] for e in events], ["START", "MINE_ATTRIBUTED", "WINDOW_SATISFIED"])
        self.assertEqual(events[-1]["watch_files"], self.manifest["watch_files"])
        self.assertEqual(events[-1]["elapsed_ms"], 300000)
        self.assertNotEqual(events[-1]["final_sha256"], events[0]["baseline_sha256"])
        self.save_evidence(events)
        result = self.verify()
        self.assertEqual(result["event"], "CLOSEOUT_EVIDENCE_VERIFIED")
        self.assertFalse(result["completion_verified"])

    def test_work_at_290_seconds_returns_without_a_quiet_result(self):
        code, events = self.watch(change=lambda: self.add("reviewer"), at=290)
        self.assertEqual(code, 4)
        self.assertEqual([e["event"] for e in events], ["START", "WORK_PENDING"])
        self.assertEqual(events[-1]["new_other"][0]["file"], "话题.md")
        self.save_evidence(events)
        with self.assertRaisesRegex(ValueError, "complete quiet-window"):
            self.verify()

    def test_unreadable_unknown_and_manifest_changes_block(self):
        changes = (
            self.topic.unlink,
            lambda: self.topic.write_text("Unexpected change\n", encoding="utf-8"),
            lambda: self.write_json("round.json", {**self.manifest, "owner": "reviewer"}),
        )
        for change in changes:
            with self.subTest(change=change):
                self.topic.write_text("Topic\n", encoding="utf-8")
                self.write_json("round.json", self.manifest)
                code, events = self.watch(change=change)
                self.assertEqual(code, 5)
                self.assertEqual(events[-1]["event"], "OBSERVATION_BLOCKED")

    def test_plain_round_and_unregistered_observer_do_not_run_a_window(self):
        self.manifest["closeout_profile"] = "task_conditions"
        self.write_json("round.json", self.manifest)
        code, events = self.watch()
        self.assertEqual(code, 0)
        self.assertEqual([e["event"] for e in events], ["OBSERVATION_NOT_REQUIRED"])
        code, events = self.watch(me="someone")
        self.assertEqual(code, 5)
        self.assertEqual([e["event"] for e in events], ["OBSERVATION_BLOCKED"])

    def test_cancel_returns_an_interrupted_run(self):
        def cancel():
            raise KeyboardInterrupt

        code, events = self.watch(change=cancel)
        self.assertEqual(code, 3)
        self.assertEqual(events[-1]["event"], "INTERRUPTED")
        self.assertEqual(events[-1]["run_id"], "run-1")

    def test_wrong_round_actor_set_run_and_post_window_drift_are_refused(self):
        code, events = self.watch()
        self.assertEqual(code, 0)
        self.save_evidence(events)
        for kwargs in ({"party": "reviewer"}, {"round_id": "R-other"}, {"run_id": "run-2"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.verify(**kwargs)
        self.save_evidence([events[0], {**events[-1], "watch_files": ["话题.md"]}])
        with self.assertRaisesRegex(ValueError, "watch set"):
            self.verify()
        self.save_evidence(events)
        self.add("reviewer")
        with self.assertRaisesRegex(ValueError, "state changed"):
            self.verify()

    def test_pending_items_timeout_and_archived_round_are_refused(self):
        _, events = self.watch()
        self.save_evidence(events, unprocessed_requests=["reviewer-task-001"])
        with self.assertRaisesRegex(ValueError, "unprocessed"):
            self.verify()
        self.save_evidence([events[0], {**events[-1], "event": "TIMEOUT"}])
        with self.assertRaisesRegex(ValueError, "complete quiet-window"):
            self.verify()
        self.save_evidence(events)
        self.index["rounds"][0]["state"] = "archived"
        self.write_json("index.json", self.index)
        with self.assertRaisesRegex(ValueError, "archived"):
            self.verify()
