from datetime import date
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import weekly_episode as we

EVIDENCE = [
    {"id": "N-01", "date": "12-16", "text": "3. 시스템 개선은 마지막에 한다"},
    {"id": "S-01", "date": "12-16", "text": "21:27 — 크론 근본 수정을 요청함."},
    {"id": "S-02", "date": "12-17", "text": "16:43 — 5편 카드뉴스를 제안함."},
    {"id": "M-01", "date": "12-20", "text": "파일 수 1,200개에서 900개"},
]


def scene(day, ids, **extra):
    return {"date": day, "narration": "고쳤다.", "screen": "화면", "quote": "", "ids": ids, **extra}


def episode(**extra):
    return {"viewer": "나", "title": "일주일",
            "scenes": [scene("12-16", ["N-01"], quote="시스템 개선은 마지막에 한다"),
                       scene("12-16", ["S-01"], narration="21시 27분, 또 고쳤다."), scene("12-17", ["S-02"])],
            "ending": {"text": "1200개에서 900개.", "ids": ["M-01"]}, "next_bet": "", "to_confirm": [], **extra}


def topic(**extra):
    return {"brand": "kimnoz", "topic": "미루기로 한 일", "hook": "미루기로 한 일 하루 동안 안 건드리기",
            "evidence": "수요일 노트에 “시스템 개선은 마지막에 한다”고 적었다.", "ids": ["N-01", "S-01"], **extra}


class EpisodeTest(unittest.TestCase):
    def test_supported_results_pass(self):
        self.assertEqual(we.check_episode(episode(), EVIDENCE), [])
        self.assertEqual(we.check_topics({"topics": [topic()]}, EVIDENCE), [])

    def test_topics_reject_unsupported_facts(self):
        for change in ({"hook": "100개 버리기"}, {"hook": ""}, {"hook": "가" * 40 + "기"}, {"hook": "미룬 일을 먼저 했다"}, {"evidence": "가" * 141},
                       {"evidence": "“시스템은 버린다”고 적었다."}, {"ids": []}, {"ids": ["N-99"]},
                       {"topic": "가족 이야기"}):
            with self.subTest(change):
                self.assertTrue(we.check_topics({"topics": [topic(**change)]}, EVIDENCE))
        self.assertTrue(we.check_topics({"topics": [topic(), topic()]}, EVIDENCE))

    def test_episode_rejects_unsupported_facts(self):
        scenes = episode()["scenes"]
        for change in ({"ending": {"text": "300개를 줄였다.", "ids": ["M-01"]}},
                       {"ending": {"text": "끝.", "ids": ["M-99"]}}, {"title": "7일 만에 100배"},
                       {"viewer": "가족과 사는 나"}, {"scenes": scenes[:2]}, {"scenes": scenes[::-1]},
                       {"scenes": [scene("12-16", ["N-01"], quote="시스템은 버린다"), *scenes[1:]]},
                       {"scenes": [*scenes[:2], scene("12-18", ["S-02"])]}):
            with self.subTest(change):
                self.assertTrue(we.check_episode(episode(**change), EVIDENCE))

    def test_local_private_words_are_rejected(self):
        we.extra_private.append("비밀사업")
        self.addCleanup(we.extra_private.clear)
        self.assertTrue(we.check_topics({"topics": [topic(hook="비밀사업을 멈췄다")]}, EVIDENCE))

    def test_notes_stay_inside_week(self):
        text = ("## 12-21\n- 다음 주 메모\n## 12-20 제목\n- [x] 끝낸 일\n- [ ] 남은 일\n"
                "\t- [링크](https://a.b) 설명\n## 12-13\n- 지난주\n")
        self.assertEqual(we.note_items(text, [date(2026, 12, 20)]),
                         [("12-20", "끝낸 일 (할 일, 완료 표시됨)"), ("12-20", "남은 일 (할 일, 아직 안 함)"),
                          ("12-20", "링크 설명")])

    def test_week_boundaries_across_year(self):
        self.assertEqual(we.week_start("2026-W51"), date(2026, 12, 14))
        self.assertEqual(we.week_start("2026-W53"), date(2026, 12, 28))

    def test_render_escapes_and_flags_failures(self):
        page = we.render("2026-W51", date(2026, 12, 14), {
            "topics": [topic(hook="<script>")], "evidence": EVIDENCE, "problems": ["문제"], "warnings": [],
            "episodes": {"1": {**episode(), "brand": "kimnoz", "problems": []}}})
        self.assertNotIn("<h2><script>", page)
        self.assertEqual(page.count("<script>"), 1)  # 높이를 재는 스크립트 하나뿐이다
        self.assertIn("통과하지 못했어요", page)
        self.assertIn("1번 대본", page)

    def notify(self, replies):
        """실제 전송 없이 매시간 실행을 흉내 내고 전송 명령 목록을 돌려준다."""
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(we, "STATE", Path(folder)), \
                mock.patch.object(we, "make_png"), \
                mock.patch.object(we, "run", side_effect=[json.dumps(x) for x in replies]) as run:
            (Path(folder) / "2026-W51.json").write_text(json.dumps({"topics": [topic()]}))
            for _ in range(5):
                try:
                    we.notify_once("2026-W51", date(2026, 12, 14), "slack:#desk")
                except ValueError:
                    pass
            return [call.args[0] for call in run.call_args_list]

    def test_notification_is_sent_once(self):
        sent = self.notify([{"success": True}])
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][:5], ["hermes", "send", "--json", "--to", "slack:#desk"])
        self.assertIn("MEDIA:", sent[0][5])

    def test_failed_notification_retries_then_stops(self):
        self.assertEqual(len(self.notify([{"error": "x"}, {"success": True}])), 2)
        self.assertEqual(len(self.notify([{"error": "x"}] * 3)), we.MAX_SENDS)


if __name__ == "__main__":
    unittest.main()
