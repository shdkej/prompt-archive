from datetime import date
import importlib.util
from pathlib import Path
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
                    Path(args[args.index("-o") + 1]).write_text(output)
                    return b""
                return _run

            valid = "- 06:00 — 상태 표시줄 수정 요청\n- 14:01~15:18 — 일지 동기화 주기 변경 요청\n"
            with patch.object(diary, "run", side_effect=fake_run(valid)):
                self.assertEqual(diary.summarize("# 세션 요약\n**1. app** (06:00)\n", directory), valid.strip())

            for bad in (
                "- 시간 없는 요약\n",
                "- 25:00 — 잘못된 시각\n",
                "# 제목\n- 06:00 — 요약\n",
                "- 06:00 — 요약\n<!-- comment -->\n",
            ):
                with patch.object(diary, "run", side_effect=fake_run(bad)):
                    with self.assertRaises(ValueError):
                        diary.summarize("# 세션 요약\n**1. app** (06:00)\n", directory)
