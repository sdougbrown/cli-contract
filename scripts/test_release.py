import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = dict(
            os.environ,
            BUMP="",
            VERSION="",
            DRY_RUN="",
            MAKEFLAGS="",
            MAKEOVERRIDES="",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
        )
        for name in ["GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"]:
            self.env.pop(name, None)
        self.call("git", "init", "-b", "main")
        self.call("git", "config", "user.email", "test@example.org")
        self.call("git", "config", "user.name", "Release test")
        self.call("git", "init", "--bare", "remote.git")
        self.call("git", "remote", "add", "origin", str(self.root / "remote.git"))
        (self.root / "scripts").mkdir()
        shutil.copy("scripts/release.py", self.root / "scripts")
        fixtures = {
            "python/pyproject.toml": '[project]\nversion = "0.1.0"\n',
            "blood/package.blood": 'Package {\n    version: "0.1.0"\n}\n',
            "typescript/package.json": '{"name":"demo","version":"0.1.0"}',
            "typescript/package-lock.json": (
                '{"name":"demo","version":"0.1.0","lockfileVersion":3,'
                '"packages":{"":{"name":"demo","version":"0.1.0"}}}'
            ),
        }
        for name, contents in fixtures.items():
            (self.root / name).parent.mkdir(exist_ok=True)
            (self.root / name).write_text(contents)
        (self.root / ".gitignore").write_text("remote.git/\n")
        (self.root / "Makefile").write_text('test-%:\n\t@test -z "$$FAIL"\n')
        self.call("git", "add", ".")
        self.commit("initial")
        self.call("git", "tag", "v0.10.0")
        self.call("git", "push", "origin", "main", "--tags")

    def call(self, *args, fail=False, **env):
        p = subprocess.run(
            args,
            cwd=self.root,
            env=self.env | env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        self.assertEqual(p.returncode != 0, fail, p.stdout)
        return p.stdout.strip()

    def commit(self, subject):
        self.call("git", "commit", "-am", subject)

    def release(self, sdk, **kwargs):
        return self.call("python3", "scripts/release.py", sdk, **kwargs)

    def test_independent_versions(self):
        self.assertIn("v0.10.1", self.release("go", DRY_RUN="1"))
        self.assertEqual(self.call("git", "tag"), "v0.10.0")
        self.release("go", BUMP="minor")
        self.assertIn("v0.11.0", self.call("git", "ls-remote", "--tags", "origin"))
        for sdk in ("blood", "python", "typescript"):
            self.release(sdk)
            self.release(sdk, BUMP="minor")
            self.call(
                "python3", "scripts/release.py", sdk, "--check-tag", f"{sdk}/v0.2.0"
            )
            self.assertIn(
                f"{sdk}/v0.2.0", self.call("git", "ls-remote", "--tags", "origin")
            )
        self.release("blood", VERSION="1.2.3")
        self.assertIn("blood/v1.2.4", self.release("blood", DRY_RUN="1"))
        self.release("blood", VERSION="1.2.3", fail=True)
        self.assertEqual(self.call("git", "status", "--porcelain"), "")

    def test_go_notes_include_nested_packages(self):
        path = self.root / "cmd/cli-contract/main.go"
        path.parent.mkdir(parents=True)
        path.write_text("package main\n")
        self.call("git", "add", "cmd")
        self.commit("update checker")
        self.call("git", "tag", "v0.11.0")
        notes = self.call("python3", "scripts/release.py", "go", "--notes", "v0.11.0")
        self.assertIn("update checker", notes)

    def test_notes_ignore_other_tags_and_include_shared_changes(self):
        self.call("git", "tag", "python/v0.0.9")
        (self.root / "spec").mkdir()
        (self.root / "spec/index.json").write_text("{}")
        self.call("git", "add", "spec")
        self.commit("shared case")
        self.call("git", "tag", "typescript/v2.0.0")
        (self.root / "blood/package.blood").write_text("unrelated")
        self.commit("other runtime")
        self.call("git", "tag", "python/v0.1.0")
        notes = self.call(
            "python3", "scripts/release.py", "python", "--notes", "python/v0.1.0"
        )
        self.assertIn("python/v0.0.9", notes)
        self.assertIn("shared case", notes)
        self.assertNotIn("other runtime", notes)
        self.assertNotIn("initial", notes)

    def test_guards(self):
        self.release("python", VERSION="1.0.0", FAIL="yes", fail=True)
        self.assertEqual(self.call("git", "status", "--porcelain"), "")
        self.release("python", BUMP="minor", VERSION="1.0.0", fail=True)
        self.release("go", VERSION="2.0.0", fail=True)
        self.call(
            "python3",
            "scripts/release.py",
            "python",
            "--check-tag",
            "python/v0.9.0",
            fail=True,
        )
        (self.root / "dirty").touch()
        self.release("go", fail=True)
        self.call("git", "add", "dirty")
        self.commit("ahead of origin")
        self.release("go", fail=True)
        self.assertEqual(self.call("git", "tag"), "v0.10.0")


if __name__ == "__main__":
    unittest.main()
