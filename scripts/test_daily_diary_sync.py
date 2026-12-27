from datetime import date
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("diary", Path(__file__).with_name("daily-diary-sync.py"))
diary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diary)


class DiaryTest(unittest.TestCase):
    def test_retry_preserves_manual_notes_and_other_days(self):
        day = date(2026, 11, 23)
        original = "# 월 일지\n## 11-23\n작성자 메모\n## 11-22\n이전 기록\n"
        first = diary.merge(original, day, "- 초안")
        second = diary.merge(first, day, "- 최종")
        self.assertEqual(second, diary.merge(second, day, "- 최종"))
        self.assertEqual(second.count("## 11-23"), 1)
        self.assertIn("작성자 메모", second)
        self.assertTrue(second.endswith("## 11-22\n이전 기록\n"))
        self.assertNotIn("초안", second)

    def test_catchup_only_advances_after_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            class Clock(date):
                @classmethod
                def today(cls):
                    return cls(2026, 11, 25)
            with patch.object(diary, "STATE", state), patch.object(diary, "date", Clock), patch(
                "sys.argv", ["sync", "--start", "2026-11-22", "--folder", "example"]
            ), patch.object(diary, "sync", side_effect=["empty", RuntimeError(), "verified", "verified", "verified", "skipped"]) as sync:
                with self.assertRaises(RuntimeError):
                    diary.main()
                self.assertEqual((state / "last-day").read_text(), "2026-11-22")
                diary.main()
                diary.main()
                self.assertEqual([call.args[0].day for call in sync.call_args_list], [22, 23, 23, 24, 25, 25])
                self.assertEqual((state / "last-day").read_text(), "2026-11-24")
                self.assertEqual(sync.call_args_list[-1].args[2], state / "today-input")

    def test_unchanged_day_skips_summary_and_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "today-input"
            day = date(2026, 11, 25)
            with patch.object(diary, "run", return_value=b"sessions"), patch.object(
                diary, "upload", side_effect=["verified", "verified"]
            ) as upload:
                self.assertEqual(diary.sync(day, "example", marker), "verified")
                self.assertEqual(diary.sync(day, "example", marker), "skipped")
                self.assertEqual(upload.call_count, 1)
            with patch.object(diary, "run", return_value=b"more sessions"), patch.object(
                diary, "upload", side_effect=RuntimeError()
            ):
                stamp = marker.read_text()
                with self.assertRaises(RuntimeError):
                    diary.sync(day, "example", marker)
                self.assertEqual(marker.read_text(), stamp)

    def test_summarize_requires_timed_bullets(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)

            def fake_run(output):
                def _run(args, **kwargs):
                    self.assertEqual(args[:2], ["claude", "-p"])
                    self.assertEqual(args[args.index("--tools") + 1], "")
                    self.assertIn("--no-session-persistence", args)
                    return output.encode()
                return _run

            valid = "- 06:00 — 상태 표시줄 수정 요청\n- 14:01~15:18 — 일지 동기화 주기 변경 요청\n- 16:00 (에이전트 ~16:40) — 점검 요청\n- 17:00~17:10 — [지니] SAM-1 점검 완료\n"
            with patch.object(diary, "run", side_effect=fake_run(valid)):
                self.assertEqual(diary.summarize("# 세션 요약\n**1. app** (06:00)\n", directory), valid.strip())

            for bad in (
                "- 시간 없는 요약\n",
                "- 25:00 — 잘못된 시각\n",
                "- 06:00 (에이전트 ~25:00) — 잘못된 종료 시각\n",
                "# 제목\n- 06:00 — 요약\n",
                "- 06:00 — 요약\n<!-- comment -->\n",
            ):
                with patch.object(diary, "run", side_effect=fake_run(bad)):
                    with self.assertRaises(ValueError):
                        diary.summarize("# 세션 요약\n**1. app** (06:00)\n", directory)

    def test_publish_kl_isolated_worktree_and_dirty_checkout(self):
        def git(repo, *args):
            return subprocess.run(
                ["git", "-C", str(repo), *args],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            ).stdout.strip()

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            origin = base / "origin.git"
            subprocess.run(["git", "init", "--bare", "-b", "main", str(origin)], check=True, capture_output=True)
            seed = base / "seed"
            subprocess.run(["git", "clone", str(origin), str(seed)], check=True, capture_output=True)
            git(seed, "config", "user.name", "Test")
            git(seed, "config", "user.email", "test@example.com")
            (seed / "README.md").write_text("# KL\n")
            git(seed, "add", "README.md")
            git(seed, "commit", "-m", "init")
            git(seed, "push", "-u", "origin", "main")

            local = base / "local"
            subprocess.run(["git", "clone", str(origin), str(local)], check=True, capture_output=True)
            git(local, "config", "user.name", "Test")
            git(local, "config", "user.email", "test@example.com")
            # Dirty local checkout must not be modified or committed.
            (local / "README.md").write_text("# local edit\n")

            day = date(2026, 12, 13)
            summary = "- 09:00 — KL 보관 테스트"
            rev1 = diary.publish_kl(local, day, summary)
            self.assertEqual(git(origin, "rev-parse", "refs/heads/main"), rev1)
            self.assertEqual((local / "README.md").read_text(), "# local edit\n")
            stored = git(origin, "show", f"{rev1}:source/openclaw-system/data/daily-sessions/2026-12-13.md")
            self.assertIn("- 09:00 — KL 보관 테스트", stored)

            # Repeating the exact same content is a no-op (no duplicate commit).
            rev2 = diary.publish_kl(local, day, summary)
            self.assertEqual(rev2, rev1)

            # Once local checkout is clean, a new completed day fast-forwards local main.
            git(local, "checkout", "--", "README.md")
            rev3 = diary.publish_kl(local, date(2026, 12, 14), "- 10:00 — 다음 날")
            self.assertEqual(git(local, "rev-parse", "HEAD"), rev3)
            self.assertTrue((local / "source/openclaw-system/data/daily-sessions/2026-12-14.md").exists())

    def test_main_passes_kl_only_for_completed_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            kl = Path(tmp) / "kl"
            class Clock(date):
                @classmethod
                def today(cls):
                    return cls(2026, 11, 24)
            with patch.object(diary, "STATE", state), patch.object(diary, "date", Clock), patch(
                "sys.argv", ["sync", "--start", "2026-11-23", "--folder", "example", "--kl", str(kl)]
            ), patch.object(diary, "sync", side_effect=["verified", "verified"]) as sync:
                diary.main()
                self.assertEqual(sync.call_args_list[0].kwargs.get("kl"), kl)
                self.assertIsNone(sync.call_args_list[1].kwargs.get("kl"))
