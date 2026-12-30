"""Tests for hooks/secret_scan.py. Every key is made up here, at run time, so that nothing in
this file looks like a secret to GitHub or to the scanner itself."""
import os
import random
import string
import subprocess
import sys
import tempfile
import time
import unittest

HOOKS = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))
sys.dont_write_bytecode = True
sys.path.insert(0, HOOKS)
import secret_scan  # noqa: E402

RANDOM = random.Random(4)


def key(n, letters=string.ascii_letters + string.digits):
    return "".join(RANDOM.choice(letters) for _ in range(n))


UPPER, HEX, DIGITS = string.ascii_uppercase + string.digits, "0123456789abcdef", string.digits
SECRETS = {
    "AWS access key": ["AKIA" + key(16, UPPER)],
    "GitHub token": ["ghp_" + key(36), "_ghp_" + key(36) + "_", "github_pat_" + key(22) + "_" + key(59)],
    "GitLab token": ["glpat-" + key(20)],
    "Anthropic key": ["sk-ant-api03-" + key(80)],
    "OpenAI-style key": ["sk-proj-" + key(48), "sk-" + key(48)],
    "Stripe key": ["sk_" + "live_" + key(24)],
    "API key": ["sk_" + key(48, HEX)],
    "Slack token": ["xoxb-" + key(11, DIGITS) + "-" + key(24)],
    "Slack webhook": ["https://hooks.slack.com/services/T" + key(8, UPPER) + "/B" + key(8, UPPER) + "/" + key(24)],
    "Discord webhook": ["https://discord.com/api/webhooks/" + key(18, DIGITS) + "/" + key(68)],
    "Google API key": ["AIza" + key(35)],
    "Google client secret": ["GOCSPX-" + key(28)],
    "npm token": ["npm_" + key(36)],
    "Hugging Face token": ["hf_" + key(34)],
    "SendGrid key": ["SG." + key(22) + "." + key(43)],
    "Resend key": ["re_" + key(8) + "_" + key(24)],
    "Tailscale key": ["tskey-auth-" + key(12) + "-" + key(32)],
    "signed token (JWT)": ["eyJ" + key(30) + ".eyJ" + key(60) + "." + key(43)],
    "private key": ["-----BEGIN OPENSSH PRIVATE" + " KEY-----\n" + key(70),
                    "> -----BEGIN PRIVATE" + " KEY-----\n> " + key(64) + "\n> " + key(64)],
    "password in a URL": ["postgres://bob:" + "Tr0ub4dor" + "@db.local/x"],
    "bearer token": ["Authorization: Bearer " + key(40)],
    "password": ["password: " + "Tr0ub4dor&3", "wifi password: " + "48213377",
                 '{"password":"' + 'Kx9!mmQ2zz"}', "password = " + "correct-horse-battery",
                 "| password | " + "Tr0ub4dor&3 |", "password: " + "pa$sW0rd-99"],
    "value of a password, key or token": ["the password is `" + "hunter2-Blue9`", "API_KEY=" + key(64, HEX),
                                          'DISCORD_TOKEN="' + key(50) + '"'],
}
HARMLESS = [
    "The password is stored in the keychain, and the token: never printed.",
    "Password: case-sensitive", "Password: 12-character minimum", "| Password | Required |",
    "password: required, token: optional, secret: none",
    "ghp_" + "x" * 36, "sk-ant-...", "sk-your-key-goes-here-please", "API_KEY=$MY_API_KEY", "token=${GH_TOKEN}",
    "password: change-me-to-something", "postgres://user:password@localhost/db", "key: R2_SECRET_ACCESS_KEY",
    "service token: 2cb5c537-9833-4529-b0bd-baacac0db35b", "commit 278b95cd107ac8e8b532727e05ee10d8442e4de0",
    "secret: /home/me/.config/app/token.json", "tokens: 93069", "token = 12.5k", "Password: ********",
    "sha256 " + "9f" * 32, "https://example.com:8443/a@b", "-----BEGIN PRIVATE" + " KEY-----",
    "sk-learn-is-a-python-library-for-people", "AKIA" + "IOSFODNN7EXAMPLE",
]


class Scan(unittest.TestCase):
    def test_each_kind(self):
        for kind, examples in SECRETS.items():
            for text in examples:
                found = secret_scan.scan("first line\n" + text + "\nlast")
                self.assertEqual([(n, k) for n, k, _ in found], [(2, kind)], kind)

    def test_every_known_shape_has_an_example(self):
        self.assertLessEqual({kind for kind, _ in secret_scan.KNOWN}, set(SECRETS))

    def test_harmless(self):
        for text in HARMLESS:
            self.assertEqual(secret_scan.scan(text), [], text)

    def test_long_input_is_quick(self):
        for text in ("A", "a.", "eyJa", "x://", "password", "password: ", "bearer ", "-", "a:", "sk-", "\n",
                     "password: required\n", "password: Ab3$efgh\n", "-----BEGIN PRIVATE" + " KEY-----AAAA\n"):
            start = time.time()
            secret_scan.scan(text * (1_000_000 // len(text)))
            self.assertLess(time.time() - start, 3, text)

    def test_two_on_one_line(self):
        found = secret_scan.scan("ghp_" + key(36) + " and AKIA" + key(16, UPPER))
        self.assertEqual([k for _, k, _ in found], ["GitHub token", "AWS access key"])

    def test_one_value_with_two_names_is_one_finding(self):
        self.assertEqual(len(secret_scan.scan("password: token=" + key(20))), 1)
        self.assertEqual(len(secret_scan.scan("sk-ant-" + key(20) + "-sk-" + key(30))), 1)

    def test_private_keys_that_start_alike_differ(self):
        head = "-----BEGIN OPENSSH PRIVATE" + " KEY-----\n" + key(70) + "\n"
        a, b = (secret_scan.scan(head + key(70) + "\n-----END")[0][2] for _ in range(2))
        self.assertNotEqual(a, b)

    def test_redact(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.md")
            one, two, pem = key(36), key(36), key(70)
            with open(path, "wb") as f:
                f.write(f"caf\u00e9\r\nuse `ghp_{one}` now\nthen ghp_{two}\n-----BEGIN PRIVATE KE".encode() + b"\xff\n")
                f.write(("-----BEGIN PRIVATE" + f" KEY-----\n{pem}\n{pem}\n-----END PRIVATE KEY-----\n").encode())
            tool = [sys.executable, "-B", os.path.join(HOOKS, "secret_scan.py"), "--redact", path]
            r = subprocess.run([*tool, "2"], capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (0, f"{path}:2: removed GitHub token\n"))
            with open(path, "rb") as f:
                data = f.read()
            self.assertIn("caf\u00e9\r\nuse `ghp_[removed: GitHub token]` now\n".encode(), data)
            self.assertIn(two.encode(), data)
            self.assertIn(b"\xff", data)
            r = subprocess.run(tool, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0)
            with open(path, "rb") as f:
                data = f.read()
            self.assertNotIn(two.encode(), data)
            self.assertNotIn(pem.encode(), data)
            self.assertIn(b"\n-----END PRIVATE KEY-----", data)
            self.assertNotEqual(subprocess.run(tool, capture_output=True).returncode, 0)

    def test_names_with_control_characters(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a\n\x1b[31m.md")
            tool = [sys.executable, "-B", os.path.join(HOOKS, "secret_scan.py")]
            with open(path, "w") as f:
                f.write("ghp_" + key(36))
            for args in ([path], ["--redact", path], [path + "x"]):
                r = subprocess.run(tool + args, capture_output=True, text=True)
                out = r.stdout + r.stderr
                self.assertIn("a??[31m.md", out)
                self.assertNotIn("\x1b", out)

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.md")
            secret = key(36)
            for text, code in (("fine\n", 0), ("ghp_" + secret, 1)):
                with open(path, "w") as f:
                    f.write(text)
                r = subprocess.run([sys.executable, "-B", os.path.join(HOOKS, "secret_scan.py"), path],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, code, r.stderr)
                self.assertNotIn(secret, r.stdout)
        self.assertEqual(r.stdout, f"{path}:1: GitHub token\n")


if __name__ == "__main__":
    unittest.main()
