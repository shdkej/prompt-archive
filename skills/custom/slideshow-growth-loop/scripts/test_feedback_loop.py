import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "feedback_loop.py"

SAMPLE_CSV_3 = """item_id,item_type,channel,published_at,observed_at,metric,value,surface,source,note
v1,slideshow,tiktok,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,views,4200,tiktok_studio,manual:test,
v1,slideshow,tiktok,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,deed_saved,18,posthog_virtue,manual:test,
v2,slideshow,tiktok,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,views,12800,tiktok_studio,manual:test,
v2,slideshow,tiktok,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,deed_saved,4,posthog_virtue,manual:test,
v3,slideshow,tiktok,2026-12-19T07:30:00+09:00,2026-12-20T07:30:00+09:00,views,890,tiktok_studio,manual:test,
v3,slideshow,tiktok,2026-12-19T07:30:00+09:00,2026-12-20T07:30:00+09:00,deed_saved,12,posthog_virtue,manual:test,
"""

SAMPLE_CSV_SMALL = """item_id,item_type,channel,published_at,observed_at,metric,value,surface,source,note
v1,slideshow,tiktok,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,views,420,tiktok_studio,manual:test,
v1,slideshow,tiktok,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,deed_saved,3,posthog_virtue,manual:test,
v2,slideshow,tiktok,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,views,200,tiktok_studio,manual:test,
v2,slideshow,tiktok,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,deed_saved,0,posthog_virtue,manual:test,
"""

SAMPLE_CSV_VIEWS_ONLY = """item_id,item_type,channel,published_at,observed_at,metric,value,surface,source,note
v1,slideshow,tiktok,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,views,600,tiktok_studio,manual:test,
v2,slideshow,tiktok,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,views,1500,tiktok_studio,manual:test,
v3,slideshow,tiktok,2026-12-19T07:30:00+09:00,2026-12-20T07:30:00+09:00,views,220,tiktok_studio,manual:test,
"""

SAMPLE_HOOKS = {
    "items": [
        {
            "item_id": "v1",
            "hook_text": "여친이 내 업보 보면 다음 생엔 돌멩이래",
            "hook_category": "인물-갈등",
            "cta_text": "Virtue 프로필 링크",
            "comment_notes": "앱 이름 묻는 댓글 4건",
            "dropoff_note": "3번 컷에서 소폭 이탈",
        },
        {
            "item_id": "v2",
            "hook_text": "편의점 쓰레기 주웠더니 환생종이 바뀜",
            "hook_category": "인물-갈등",
            "cta_text": "프로필 링크 확인",
            "comment_notes": "재밌다는 반응 많으나 링크 클릭 언급 없음",
            "dropoff_note": "",
        },
        {
            "item_id": "v3",
            "hook_text": "착한 일 기록 앱 2주 써본 후기",
            "hook_category": "일상-후기",
            "cta_text": "Virtue 프로필 링크",
            "comment_notes": "",
            "dropoff_note": "1번 컷 초반 이탈 큼",
        },
    ]
}


class FeedbackLoopTest(unittest.TestCase):
    def run_cli(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
        )

    def test_four_quadrant_and_korean_categories(self):
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "snap.csv"
            hooks_p = Path(td) / "hooks.json"
            csv_p.write_text(SAMPLE_CSV_3, encoding="utf-8")
            hooks_p.write_text(json.dumps(SAMPLE_HOOKS, ensure_ascii=False), encoding="utf-8")

            proc = self.run_cli([str(csv_p), "--hooks", str(hooks_p), "--format", "json"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)

            self.assertEqual(data["stage"], "가설 후보")
            self.assertEqual(data["medians"], {"views": 4200, "conversion": 12})
            quads = {r["item_id"]: r["quadrant"] for r in data["items"]}
            self.assertEqual(quads, {"v1": "SCALE", "v2": "FIX_CTA", "v3": "FIX_HOOK"})

            cats = {c["hook_category"]: c for c in data["categories"]}
            self.assertEqual(cats["인물-갈등"]["verdict"], "확장 후보")
            self.assertEqual(cats["일상-후기"]["verdict"], "표본 부족(n<2)")
            self.assertEqual(len(data["qualitative"]), 3)

    def test_small_sample_downgrades_to_signal_and_reset(self):
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "small.csv"
            csv_p.write_text(SAMPLE_CSV_SMALL, encoding="utf-8")
            proc = self.run_cli([str(csv_p), "--min-n", "3", "--format", "json"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)

            self.assertEqual(data["stage"], "신호(판단 보류)")
            quads = {r["item_id"]: r["quadrant"] for r in data["items"]}
            self.assertEqual(quads["v2"], "RESET")

    def test_views_only_fallback_when_no_conversion_rows(self):
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "views.csv"
            csv_p.write_text(SAMPLE_CSV_VIEWS_ONLY, encoding="utf-8")
            proc = self.run_cli([str(csv_p), "--format", "json"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)

            self.assertEqual(data["stage"], "가설 후보(조회 단독)")
            self.assertIsNone(data["conversion_metric"])
            quads = {r["item_id"]: r["quadrant"] for r in data["items"]}
            self.assertEqual(quads["v2"], "VIEWS_HIGH_ONLY")
            self.assertEqual(quads["v3"], "VIEWS_LOW_ONLY")

    def test_markdown_output_and_out_file(self):
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "snap.csv"
            hooks_p = Path(td) / "hooks.json"
            out_p = Path(td) / "report.md"
            csv_p.write_text(SAMPLE_CSV_3, encoding="utf-8")
            hooks_p.write_text(json.dumps(SAMPLE_HOOKS, ensure_ascii=False), encoding="utf-8")

            proc = self.run_cli([str(csv_p), "--hooks", str(hooks_p), "--out", str(out_p)])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            md = out_p.read_text(encoding="utf-8")
            self.assertIn("인물-갈등", md)
            self.assertIn("앱 이름 묻는 댓글 4건", md)
            self.assertIn("`FIX_CTA`", md)

    def test_invalid_csv_propagates_exit_2(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.csv"
            bad.write_text("wrong_col\n1\n", encoding="utf-8")
            proc = self.run_cli([str(bad)])
            self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
