import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "feedback_loop.py"

SAMPLE_CSV_REELS = """item_id,item_type,channel,published_at,observed_at,metric,value,surface,source,note
ep01,reels,instagram,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,views,4200,ig_insights,manual:test,
ep01,reels,instagram,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,saves,180,ig_insights,manual:test,
ep02,reels,instagram,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,views,12800,ig_insights,manual:test,
ep02,reels,instagram,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,saves,40,ig_insights,manual:test,
ep03,reels,instagram,2026-12-19T07:30:00+09:00,2026-12-20T07:30:00+09:00,views,890,ig_insights,manual:test,
ep03,reels,instagram,2026-12-19T07:30:00+09:00,2026-12-20T07:30:00+09:00,saves,120,ig_insights,manual:test,
"""

SAMPLE_CSV_SMALL = """item_id,item_type,channel,published_at,observed_at,metric,value,surface,source,note
v1,slideshow,tiktok,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,views,420,tiktok_studio,manual:test,
v1,slideshow,tiktok,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,deed_saved,3,posthog_virtue,manual:test,
v2,slideshow,tiktok,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,views,200,tiktok_studio,manual:test,
v2,slideshow,tiktok,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,deed_saved,0,posthog_virtue,manual:test,
"""

SAMPLE_CSV_VIEWS_ONLY = """item_id,item_type,channel,published_at,observed_at,metric,value,surface,source,note
v1,shorts,youtube,2026-12-17T07:30:00+09:00,2026-12-18T07:35:00+09:00,views,600,yt_studio,manual:test,
v2,shorts,youtube,2026-12-18T07:30:00+09:00,2026-12-19T07:25:00+09:00,views,1500,yt_studio,manual:test,
v3,shorts,youtube,2026-12-19T07:30:00+09:00,2026-12-20T07:30:00+09:00,views,220,yt_studio,manual:test,
"""

SAMPLE_HOOKS = {
    "items": [
        {
            "item_id": "ep01",
            "channel": "instagram",
            "format": "reels",
            "hook_text": "좁은 책상, 조명은 어디에 두세요?",
            "hook_category": "질문형",
            "cta_text": "다음 발견도 함께 살펴봐요",
            "subtitle_style": "kr-note",
            "viewed_vs_swiped": "64% viewed",
            "avg_watch_sec": "13.1s / 17s",
            "retention_dip": "9초 설명 컷에서 12% 하락",
            "rewatch_spike": "3초 조명 팔 접는 장면",
            "comment_notes": "모델명 묻는 댓글 5건",
        },
        {
            "item_id": "ep02",
            "channel": "instagram",
            "format": "reels",
            "hook_text": "선반 하나가 이사 때마다 따라오는 이유",
            "hook_category": "질문형",
            "cta_text": "프로필 링크 확인",
            "subtitle_style": "kr-plain",
            "comment_notes": "감탄 댓글 많으나 저장 유도 약함",
        },
        {
            "item_id": "ep03",
            "channel": "instagram",
            "format": "reels",
            "hook_text": "디자이너가 전선을 없앤 방법",
            "hook_category": "반전형",
            "cta_text": "다음 발견도 함께 살펴봐요",
            "subtitle_style": "kr-reverse",
            "dropoff_note": "1초 초반 이탈 큼",
        },
    ]
}


class ContentFeedbackLoopTest(unittest.TestCase):
    def run_cli(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
        )

    def test_four_quadrant_reels_saves_and_retention_notes(self):
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "snap.csv"
            hooks_p = Path(td) / "hooks.json"
            csv_p.write_text(SAMPLE_CSV_REELS, encoding="utf-8")
            hooks_p.write_text(json.dumps(SAMPLE_HOOKS, ensure_ascii=False), encoding="utf-8")

            proc = self.run_cli([str(csv_p), "--hooks", str(hooks_p), "--conversion-metric", "saves", "--format", "json"])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)

            self.assertEqual(data["stage"], "가설 후보")
            self.assertEqual(data["medians"], {"views": 4200, "conversion": 120})
            quads = {r["item_id"]: r["quadrant"] for r in data["items"]}
            self.assertEqual(quads, {"ep01": "SCALE", "ep02": "FIX_CTA", "ep03": "FIX_HOOK"})

            cats = {c["hook_category"]: c for c in data["categories"]}
            self.assertEqual(cats["질문형"]["verdict"], "확장 후보")
            self.assertEqual(cats["반전형"]["verdict"], "표본 부족(n<2)")

            q_by_id = {q["item_id"]: q for q in data["qualitative"]}
            self.assertEqual(q_by_id["ep01"]["viewed_vs_swiped"], "64% viewed")
            self.assertEqual(q_by_id["ep01"]["rewatch_spike"], "3초 조명 팔 접는 장면")
            # Legacy dropoff_note maps cleanly into retention_dip
            self.assertEqual(q_by_id["ep03"]["retention_dip"], "1초 초반 이탈 큼")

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

    def test_views_only_fallback_for_shorts(self):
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

    def test_markdown_output_contains_retention_and_comments(self):
        with tempfile.TemporaryDirectory() as td:
            csv_p = Path(td) / "snap.csv"
            hooks_p = Path(td) / "hooks.json"
            out_p = Path(td) / "report.md"
            csv_p.write_text(SAMPLE_CSV_REELS, encoding="utf-8")
            hooks_p.write_text(json.dumps(SAMPLE_HOOKS, ensure_ascii=False), encoding="utf-8")

            proc = self.run_cli([
                str(csv_p), "--hooks", str(hooks_p), "--conversion-metric", "saves", "--out", str(out_p)
            ])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            md = out_p.read_text(encoding="utf-8")
            self.assertIn("시청선택: 64% viewed", md)
            self.assertIn("재시청(spike): 3초 조명 팔 접는 장면", md)
            self.assertIn("모델명 묻는 댓글 5건", md)
            self.assertIn("`FIX_CTA`", md)

    def test_invalid_csv_propagates_exit_2(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.csv"
            bad.write_text("wrong_col\n1\n", encoding="utf-8")
            proc = self.run_cli([str(bad)])
            self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
