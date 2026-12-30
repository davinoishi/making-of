"""Checks on the plugin's files that `claude plugin validate` doesn't make."""
import json
import os
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


class PluginFiles(unittest.TestCase):
    def test_marketplace_and_plugin_agree(self):
        entry = json.loads(read(".claude-plugin", "marketplace.json"))["plugins"][0]
        self.assertEqual(entry["name"], json.loads(read(".claude-plugin", "plugin.json"))["name"])

    def test_every_file_named_under_the_plugin_root_exists(self):
        texts = [read("hooks", "hooks.json")]
        texts += [read("skills", s, "SKILL.md") for s in os.listdir(os.path.join(ROOT, "skills"))]
        named = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+\w)", "\n".join(texts))
        self.assertGreaterEqual(len(named), 4)
        for path in named:
            self.assertTrue(os.path.exists(os.path.join(ROOT, path)), path)

    def test_the_declared_command_blocks(self):
        hooks = json.loads(read("hooks", "hooks.json"))["hooks"]["Stop"][0]["hooks"][0]
        with tempfile.TemporaryDirectory() as folder:
            folder = os.path.realpath(folder)
            transcript = os.path.join(folder, "t.jsonl")
            with open(transcript, "w") as f:
                f.write(json.dumps({"type": "assistant", "cwd": folder, "message": {"content": [
                    {"type": "tool_use", "id": "1", "name": "Edit", "input": {"file_path": folder + "/p/a"}}]}}))
            env = {**os.environ, "CLAUDE_PLUGIN_ROOT": ROOT, "CLAUDE_PLUGIN_OPTION_FOLDERS": folder,
                   "CLAUDE_CONFIG_DIR": folder, "CLAUDE_PLUGIN_DATA": folder, "TMPDIR": folder, "PYTHONDONTWRITEBYTECODE": "1"}
            out = subprocess.run(["sh", "-c", hooks["command"]], env=env, capture_output=True, text=True,
                                 input=json.dumps({"session_id": "s", "transcript_path": transcript}))
        self.assertEqual(json.loads(out.stdout)["decision"], "block", out.stderr)

    def test_readme_shows_the_templates_as_they_are(self):
        for name in ("rule.md", "seed.md"):
            self.assertIn(read("templates", name), read("README.md"), name)


if __name__ == "__main__":
    unittest.main()
