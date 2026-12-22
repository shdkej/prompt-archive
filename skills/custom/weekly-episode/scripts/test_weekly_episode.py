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


def drafts(name="", **first):
    return [{"shape": "도전", "hook": f"{name}미루기로 한 일 하루 동안 안 건드리기", **first},
            {"shape": "도전", "hook": f"{name}한 번도 안 고치고 하루 보내기"},
            {"shape": "고백", "hook": f"{name}미루기로 해 놓고 또 고쳤어요"},
            {"shape": "반전", "hook": f"{name}고칠수록 일이 안 끝난다"}]


def topic(**extra):
    return {"brand": "kimnoz", "topic": "미루기로 한 일", "drafts": drafts(),
            "evidence": "수요일 노트에 “시스템 개선은 마지막에 한다”고 적었다.", "ids": ["N-01", "S-01"], **extra}


class EpisodeTest(unittest.TestCase):
    def test_supported_results_pass(self):
        self.assertEqual(we.check_episode(episode(), EVIDENCE), [])
        self.assertEqual(we.check_topics({"topics": [topic()]}, EVIDENCE), [])

    def test_topics_reject_unsupported_facts(self):
        for change in ({"drafts": drafts(hook="100개 버리기")}, {"drafts": drafts(hook="")},
                       {"drafts": drafts(hook="가" * 40 + "기")}, {"drafts": drafts(hook="미룬 일을 먼저 했다")},
                       {"drafts": drafts()[:2] * 2}, {"evidence": "가" * 141},
                       {"evidence": "“시스템은 버린다”고 적었다."}, {"ids": []}, {"ids": ["N-99"]},
                       {"topic": "가족 이야기"}):
            with self.subTest(change):
                self.assertTrue(we.check_topics({"topics": [topic(**change)]}, EVIDENCE))
        self.assertTrue(we.check_topics({"topics": [topic(), topic()]}, EVIDENCE))
        stock = [topic(drafts=[*drafts(n)[:3], {"shape": "반전", "hook": f"{n} 일이 안 끝나는 이유"}]) for n in "가나다"]
        self.assertEqual(we.check_topics({"topics": stock[:2]}, EVIDENCE), [])
        self.assertTrue(we.check_topics({"topics": stock}, EVIDENCE))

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
        self.assertTrue(we.check_topics({"topics": [topic(drafts=drafts(hook="비밀사업 멈추기"))]}, EVIDENCE))

    def test_notes_stay_inside_week(self):
        text = ("## 12-21\n- 다음 주 메모\n## 12-20 제목\n- [x] 끝낸 일\n- [ ] 남은 일\n"
                "\t- [링크](https://a.b) 설명\n## 12-13\n- 지난주\n")
        self.assertEqual(we.note_items(text, [date(2026, 12, 20)]),
                         [("12-20", "끝낸 일 (할 일, 완료 표시됨)"), ("12-20", "남은 일 (할 일, 아직 안 함)"),
                          ("12-20", "링크 설명")])

    def test_week_boundaries_across_year(self):
        self.assertEqual(we.week_start("2026-W51"), date(2026, 12, 14))
        self.assertEqual(we.week_start("2026-W53"), date(2026, 12, 28))

    def test_render_escapes(self):
        page = we.render("2026-W51", date(2026, 12, 14), {
            "topics": [topic(hook="<script>")], "evidence": EVIDENCE, "warnings": [],
            "episodes": {"1": {**episode(), "brand": "kimnoz"}}})
        self.assertNotIn("<h2><script>", page)
        self.assertEqual(page.count("<script>"), 1)  # 높이를 재는 스크립트 하나뿐이다
        self.assertIn("1번 대본", page)

    def test_shape_is_checked_before_facts(self):
        self.assertEqual(we.check_shape({"topics": [topic()] * 6}, we.TOPICS), [])
        self.assertEqual(we.check_shape(episode(), we.EPISODE), [])
        missing = topic()
        del missing["ids"]
        for bad in ([], {}, {"topics": []}, {"topics": [topic()] * 9}, {"topics": [missing] * 6},
                    {"topics": [topic(brand="x")] * 6}, {"topics": [topic(ids="N-01")] * 6},
                    {"topics": [topic(drafts=["가"] * 4)] * 6}):
            with self.subTest(bad):
                self.assertTrue(we.check_shape(bad, we.TOPICS))

    def test_readers_decide(self):
        topics = [topic(brand=brand, drafts=drafts(name)) for name, brand in
                  zip("가나다라마바", ["kimnoz"] * 4 + ["mimo"] * 2)]
        number = {d["hook"]: n for n, (_, d) in enumerate(we.shuffled(topics, ["기준"], "w"), 1)}
        self.assertEqual(sorted(number.values()), list(range(1, 26)))
        # 주제 순서대로 틀을 하나씩 채운다. 1위 문구는 두 독자가 뜻을 모른다고 했다.
        ranking = [number[t["drafts"][k]["hook"]] for k in range(4) for t in topics]
        vote = {"ranking": ranking, "unclear": []}
        votes = [{**vote, "unclear": ranking[:1]}, {**vote, "unclear": ranking[:1]}, vote]
        self.assertEqual(we.check_votes(votes, 25), [])
        chosen = we.choose(topics, ["기준"], votes, "w")
        self.assertEqual(len({t["drafts"][0]["hook"] for t in chosen}), 5)
        self.assertEqual([t["brand"] for t in chosen].count("mimo"), 2)
        self.assertEqual(sorted(t["shape"] for t in chosen), ["고백", "고백", "도전", "도전", "반전"])
        self.assertEqual(chosen[0]["hook"], topics[1]["drafts"][0]["hook"])
        self.assertNotIn(topics[0]["drafts"][0]["hook"], [t["hook"] for t in chosen])
        rows = we.standings(topics, ["기준"], votes, "w")
        self.assertEqual([r[0] for r in rows], sorted((r[0] for r in rows), reverse=True))
        self.assertIn((None, "기준"), [(r[1], r[2]["hook"]) for r in rows])
        for bad in (votes[:2], {}, [vote, vote, {**vote, "ranking": ranking[:23]}],
                    [vote, vote, {**vote, "ranking": [ranking[0]] * 24}], [vote, vote, {**vote, "unclear": [26]}],
                    [vote, vote, {"ranking": ranking}], [vote, vote, "x"]):
            with self.subTest(bad):
                self.assertTrue(we.check_votes(bad, 25))

    def test_anchors_come_from_liked_hooks_and_real_titles(self):
        feedback = "- 12-22 | 좋음 | 스마트폰 없이 하루 작업하기 | 예시\n- 12-22 | 별로 | 싫은 문구 |\n메모"
        titles = [("짧다", ""), ("i tried brain stacking for 7 days", ""), ("물건을 줄였더니 돈이 모이기 시작했습니다 | 방법", "")]
        self.assertEqual(we.anchor_hooks(feedback, titles),
                         ["스마트폰 없이 하루 작업하기", "물건을 줄였더니 돈이 모이기 시작했습니다"])

    def test_only_checked_and_judged_topics_are_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "words").write_text("비밀사업\n")
            (root / "2026-W50.evidence.json").write_text(json.dumps({"evidence": EVIDENCE, "warnings": [], "anchors": ["기준 문구"]}))
            draft, done = root / "2026-W50.topics.draft.json", root / "2026-W50.json"
            votes = root / "2026-W50.contest.votes.json"
            good = [topic(drafts=drafts(name)) for name in "가나다라마바"]
            self.addCleanup(we.extra_private.clear)

            def act(action):
                with mock.patch("sys.argv", ["x", action, "--week", "2026-W50"]):
                    we.main()

            with mock.patch.multiple(we, STATE=root, WWW=root / "www", WORKSPACE=root, PRIVATE_WORDS=root / "words",
                                     make_png=mock.DEFAULT), \
                    mock.patch("builtins.print") as out, mock.patch("sys.stderr"):
                for bad in ("{", json.dumps({"topics": [topic(drafts=drafts(hook="100개 버리기")), *good[1:]]})):
                    draft.write_text(bad)
                    with self.assertRaises(SystemExit):
                        act("contest")
                draft.write_text(json.dumps({"topics": good}))
                with self.assertRaises(SystemExit):
                    act("submit")
                act("contest")
                ballot = (root / "2026-W50.contest.md").read_text()
                self.assertIn(good[0]["drafts"][0]["hook"], ballot)
                self.assertNotIn(good[0]["evidence"], ballot)
                with self.assertRaises(SystemExit):
                    act("submit")
                self.assertFalse(done.exists())
                with self.assertRaises(SystemExit):
                    act("contest")  # 1차 심사 결과 없이 2차로 넘어가지 않는다
                self.assertIn("기준 문구", ballot)
                answer = json.dumps([{"ranking": list(range(1, 25)), "unclear": []}] * 3)
                votes.write_text(answer)
                act("review")
                with self.assertRaises(SystemExit):
                    act("submit")
                self.assertFalse(done.exists())
                act("contest")
                self.assertFalse(votes.exists())
                votes.write_text(answer)
                act("submit")
                self.assertTrue(done.exists())
                self.assertIn(f"MEDIA:{root / '2026-W50.png'}", out.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
