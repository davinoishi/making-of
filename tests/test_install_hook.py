"""Tests for hooks/install-hook.py, on scratch settings files."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.realpath(tmp.name)
        self.settings = os.path.join(self.dir, "settings.json")

    def run_it(self, *args, code=0):
        r = subprocess.run([sys.executable, "-B", os.path.join(HOOKS, "install-hook.py"),
                            "--settings", self.settings, *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout

    def put(self, data):
        with open(self.settings, "w") as f:
            json.dump(data, f)

    def commands(self):
        with open(self.settings) as f:
            return [h["command"] for g in json.load(f)["hooks"]["Stop"] for h in g["hooks"]]

    def test_new_file_then_again(self):
        self.run_it("--root", self.dir)
        want = [f'python3 "{HOOKS}/making-of-stop.py" --root "{self.dir}"']
        self.assertEqual(self.commands(), want)
        self.assertIn("Already installed", self.run_it())
        self.assertEqual(self.commands(), want)

    def test_other_settings_stay(self):
        other = {"hooks": [{"type": "command", "command": "say done"}]}
        self.put({"model": "x", "hooks": {"Stop": [other]}})
        self.run_it()
        self.assertEqual(self.commands()[0], "say done")
        with open(self.settings) as f:
            self.assertEqual(json.load(f)["model"], "x")

    def test_moved_checkout_is_repaired_and_keeps_its_root(self):
        self.put({"hooks": {"Stop": [{"hooks": [{"type": "command", "timeout": 10,
            "command": f'python3 "/gone/hooks/making-of-stop.py" --root "{self.dir}"'}]}]}})
        self.assertIn("Repaired", self.run_it())
        self.assertEqual(self.commands(), [f'python3 "{HOOKS}/making-of-stop.py" --root "{self.dir}"'])

    def test_both_ways_to_write_a_root(self):
        self.put({"hooks": {"Stop": [{"hooks": [{"type": "command",
            "command": f"python3 /gone/making-of-stop.py --root={self.dir}"}]}]}})
        self.run_it()
        self.assertEqual(self.commands(), [f'python3 "{HOOKS}/making-of-stop.py" --root "{self.dir}"'])

    def test_other_scripts_stay(self):
        others = ["python3 /gone/check-making-of-stop.py", "echo making-of-stop.py", "say 'oops"]
        self.put({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": c} for c in others]}]}})
        self.run_it()
        self.assertEqual(self.commands()[:3], others)
        self.assertEqual(len(self.commands()), 4)

    def test_missing_root_is_mentioned(self):
        self.assertIn("don't exist", self.run_it("--root", self.dir + "/nope"))

    def test_invalid_json_is_left_alone(self):
        with open(self.settings, "w") as f:
            f.write("{oops")
        self.run_it(code=1)
        with open(self.settings) as f:
            self.assertEqual(f.read(), "{oops")


if __name__ == "__main__":
    unittest.main()
