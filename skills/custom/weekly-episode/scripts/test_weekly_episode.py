from copy import deepcopy
from datetime import date
import unittest

import weekly_episode as we

EVIDENCE = [
    {"id": "N-01", "date": "12-16", "text": "3. 시스템 개선은 마지막에 한다"},
    {"id": "S-01", "date": "12-16", "text": "21:27 — 크론 근본 수정을 요청함."},
    {"id": "S-02", "date": "12-17", "text": "16:43 — 5편 카드뉴스를 제안함."},
    {"id": "M-01", "date": "12-20", "text": "파일 수 1,200개에서 900개"},
]


def scene(day, ids, **extra):
    return {"date": day, "narration": "고쳤다.", "screen": "화면", "quote": "", "ids": ids, **extra}


def draft():
    good = {"brand": "kimnoz", "skip_reason": "", "viewer": "나", "title": "일주일",
            "bets": [{"promise": "다짐", "clash": "어긋남", "ids": ["N-01"]}],
            "scenes": [scene("12-16", ["N-01"], quote="시스템 개선은 마지막에 한다"),
                       scene("12-16", ["S-01"], narration="21시 27분, 또 고쳤다."), scene("12-17", ["S-02"])],
            "ending": {"text": "1200개에서 900개.", "ids": ["M-01"]}, "next_bet": "", "to_confirm": []}
    return {"episodes": [good, {**deepcopy(good), "brand": "mimo", "skip_reason": "근거 부족", "scenes": []}]}


class EpisodeTest(unittest.TestCase):
    def problems(self, change):
        data = draft()
        change(data["episodes"][0])
        return we.check(data, EVIDENCE)

    def test_supported_draft_passes(self):
        self.assertEqual(we.check(draft(), EVIDENCE), [])

    def test_rejects_unsupported_facts(self):
        self.assertTrue(self.problems(lambda e: e["ending"].update(text="300개를 줄였다.")))
        self.assertTrue(self.problems(lambda e: e["ending"].update(ids=["M-99"])))
        self.assertTrue(self.problems(lambda e: e["scenes"][0].update(quote="시스템은 버린다")))
        self.assertTrue(self.problems(lambda e: e["scenes"][2].update(date="12-18")))
        self.assertTrue(self.problems(lambda e: e.update(title="7일 만에 100배")))
        self.assertTrue(self.problems(lambda e: e.update(viewer="가족과 사는 나")))

    def test_local_private_words_are_rejected(self):
        we.extra_private.append("비밀사업")
        self.addCleanup(we.extra_private.clear)
        self.assertTrue(self.problems(lambda e: e.update(viewer="비밀사업을 하는 나")))

    def test_notes_stay_inside_week(self):
        text = "## 12-21\n- 다음 주 메모\n## 12-20 제목\n- [x] 끝낸 일\n- [ ] 남은 일\n\t- [링크](https://a.b) 설명\n## 12-13\n- 지난주\n"
        self.assertEqual(we.note_items(text, [date(2026, 12, 20)]),
                         [("12-20", "끝낸 일 (할 일, 완료 표시됨)"), ("12-20", "남은 일 (할 일, 아직 안 함)"),
                          ("12-20", "링크 설명")])

    def test_week_boundaries_across_year(self):
        self.assertEqual(we.week_start("2026-W51"), date(2026, 12, 14))
        self.assertEqual(we.week_start("2026-W53"), date(2026, 12, 28))

    def test_render_escapes_and_flags_failures(self):
        data = draft()
        data["episodes"][0]["title"] = "<script>"
        page = we.render("2026-W51", date(2026, 12, 14), data, EVIDENCE, ["문제"], [])
        self.assertNotIn("<script>", page)
        self.assertIn("통과하지 못한", page)


if __name__ == "__main__":
    unittest.main()
