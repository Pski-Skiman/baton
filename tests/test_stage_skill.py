import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/stage_skill.py"


class StageSkillTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.stage = Path(temporary.name) / "isolated/.agents/skills"

    def run_stage(self, command, expected=0):
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), command, *(
            ["--source", str(ROOT), "--base-commit", "a" * 40] if command == "stage" else []
        ), "--output", str(self.stage)], capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_round_trip_and_changed_file_are_verified_by_bytes(self):
        first = self.run_stage("stage")
        self.assertEqual(first["event"], "SKILL_STAGE_VERIFIED")
        self.assertEqual(first, self.run_stage("verify"))
        staged_skill = self.stage / "ai-collaboration/SKILL.md"
        self.assertEqual(staged_skill.read_bytes(), (ROOT / "SKILL.md").read_bytes())
        with staged_skill.open("ab") as output:
            output.write(b"\nchanged\n")
        self.assertIn("changed=['SKILL.md']", self.run_stage("verify", 1)["reason"])

    def test_existing_stage_is_preserved_and_extra_file_is_reported(self):
        self.run_stage("stage")
        staged_skill = self.stage / "ai-collaboration/SKILL.md"
        before = staged_skill.read_bytes()
        self.assertEqual(self.run_stage("stage", 1)["event"], "SKILL_STAGE_BLOCKED")
        self.assertEqual(staged_skill.read_bytes(), before)
        (staged_skill.parent / "extra.md").write_text("scope marker", encoding="utf-8")
        self.assertIn("added=['extra.md']", self.run_stage("verify", 1)["reason"])
