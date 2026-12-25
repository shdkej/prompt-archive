import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).with_name("prompt_library.py")


class PromptLibraryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "root"
        self.root.mkdir()

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), "--root", str(self.root), *args], capture_output=True)

    def add(self, task, body, *extra):
        source = self.root / "input.txt"
        source.write_bytes(body)
        return self.run_tool("add", "--task", task, "--title", "제목", "--prompt-file", str(source), *extra)

    def test_add_then_get_returns_same_bytes(self):
        body = "첫 줄\n---\n둘째 줄  ".encode()
        self.assertEqual(self.add("sample", body).returncode, 0)
        self.assertEqual(self.run_tool("get", "sample").stdout, body)
        self.assertEqual(self.run_tool("check").returncode, 0)

    def test_duplicate_task_is_rejected_and_file_unchanged(self):
        self.add("sample", b"one")
        before = (self.root / "prompts/sample.md").read_bytes()
        self.assertNotEqual(self.add("sample", b"two").returncode, 0)
        self.assertEqual((self.root / "prompts/sample.md").read_bytes(), before)

    def test_missing_image_is_rejected(self):
        self.assertNotEqual(self.add("sample", b"one", "--image", "none.png").returncode, 0)
        self.assertFalse((self.root / "prompts/sample.md").exists())

    def test_check_fails_when_image_changes_by_one_byte(self):
        image = self.root / "ref.png"
        image.write_bytes(b"abc")
        self.assertEqual(self.add("sample", b"one", "--image", "ref.png").returncode, 0)
        self.assertEqual(self.run_tool("check").returncode, 0)
        image.write_bytes(b"abd")
        result = self.run_tool("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"sha256", result.stdout)

    def test_secret_in_body_is_rejected(self):
        result = self.add("sample", b"token ghp_" + b"a" * 36)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "prompts/sample.md").exists())

    def test_check_fails_when_body_is_not_in_source(self):
        notes = self.root.parent / "notes"
        notes.mkdir()

        def git(*args):
            command = ["git", "-C", str(notes), "-c", "user.name=t", "-c", "user.email=t",
                       "-c", "commit.gpgsign=false", *args]
            return subprocess.run(command, check=True, capture_output=True).stdout.decode().strip()

        git("init", "-q")
        (notes / "note.md").write_text("original line\n", encoding="utf-8")
        git("add", "note.md")
        git("commit", "-q", "-m", "note")
        self.add("sample", b"changed line", "--source", "shdkej.github.io:note.md",
                 "--source-rev", git("rev-parse", "HEAD"))
        result = self.run_tool("check", "--notes-repo", str(notes))
        self.assertEqual(result.returncode, 1)
        self.assertIn("본문이 원문에 없습니다".encode(), result.stdout)
        skipped = self.run_tool("check")
        self.assertEqual(skipped.returncode, 0)
        self.assertIn("건너뜀 1건".encode(), skipped.stdout)

    def test_get_rejects_path_outside_prompts(self):
        (self.root / "outside.md").write_bytes(b"---\ntask: x\n---\nhidden")
        (self.root / "prompts").mkdir()
        self.assertNotEqual(self.run_tool("get", "../outside").returncode, 0)

    def test_symlinks_cannot_reach_outside_root(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        (self.root / "prompts").symlink_to(outside, target_is_directory=True)
        self.assertNotEqual(self.add("sample", b"one").returncode, 0)
        self.assertEqual(list(outside.iterdir()), [])
        (self.root / "prompts").unlink()
        (self.root / "prompts").mkdir()
        (outside / "x.md").write_bytes(b"---\ntask: leak\ntitle: t\n---\nhidden")
        (self.root / "prompts/leak.md").symlink_to(outside / "x.md")
        self.assertNotEqual(self.run_tool("get", "leak").returncode, 0)
        self.assertNotIn(b"leak", self.run_tool("list").stdout)
        self.assertEqual(self.run_tool("check").returncode, 1)


if __name__ == "__main__":
    unittest.main()
