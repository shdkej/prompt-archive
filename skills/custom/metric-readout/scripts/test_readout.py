#!/usr/bin/env python3
"""readout.py 단위 테스트. 실행: python3 -m unittest test_readout.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import readout  # noqa: E402

HEAD = "item_id,item_type,channel,published_at,observed_at,metric,value,surface,source\n"
P = "2026-01-01T09:00:00+09:00"


def write(body):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    f.write(HEAD + body)
    f.close()
    return f.name


def run(body, windows=(1, 24), min_n=3):
    return readout.analyze(readout.load(write(body)), list(windows), min_n)


def series(res, item, metric="views"):
    return next(s for s in res["series"] if s["item_id"] == item and s["metric"] == metric)


class Rules(unittest.TestCase):
    def test_delta_not_sum(self):
        r = run(f"a,original,t,{P},2026-01-01T09:05:00+09:00,views,0,x,s\n"
                f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,5,x,s\n"
                f"a,original,t,{P},2026-01-01T13:00:00+09:00,views,21,x,s\n")
        s = series(r, "a")
        self.assertEqual((s["baseline"], s["last"], s["delta"]), (0, 21, 21))

    def test_null_not_zero(self):
        r = run(f"a,original,t,{P},2026-01-01T09:01:00+09:00,views,,x,s\n"
                f"a,original,t,{P},2026-01-01T09:40:00+09:00,views,43,x,s\n"
                f"a,original,t,{P},2026-01-02T09:00:00+09:00,views,49,x,s\n")
        s = series(r, "a")
        self.assertEqual((s["baseline"], s["delta"]), (43, 6))
        self.assertIn("baseline_shifted", s["flags"])

    def test_level_only_and_unknown_elapsed(self):
        r = run("b,reply,t,,2026-01-01T09:00:00+09:00,views,0,x,s\n")
        s = series(r, "b")
        self.assertIsNone(s["delta"])
        self.assertIn("level_only", s["flags"])
        self.assertIn("elapsed_unknown", s["flags"])

    def test_surface_change_and_decrease(self):
        r = run(f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,10,x,s\n"
                f"a,original,t,{P},2026-01-01T11:00:00+09:00,views,8,y,s\n")
        s = series(r, "a")
        self.assertIn("surface_change", s["flags"])
        self.assertIn("decrease", s["flags"])

    def test_duplicate_same_value_merged(self):
        r = run(f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,10,x,s1\n"
                f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,10,x,s2\n")
        s = series(r, "a")
        self.assertEqual(s["observations"], 1)
        self.assertEqual(s["sources"], ["s1", "s2"])

    def test_conflicting_duplicate_rejected(self):
        with self.assertRaises(readout.InputError):
            run(f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,10,x,s\n"
                f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,11,x,s\n")

    def test_missing_timezone_rejected(self):
        with self.assertRaises(readout.InputError):
            run(f"a,original,t,{P},2026-01-01T10:00:00,views,10,x,s\n")

    def test_missing_source_rejected(self):
        with self.assertRaises(readout.InputError):
            run(f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,10,x,\n")

    def test_window_needs_min_n_and_no_interpolation(self):
        body = ""
        for i, v in enumerate([10, 20]):
            body += f"p{i},original,t,{P},2026-01-02T09:00:00+09:00,views,{v},x,s\n"
        body += f"p9,original,t,{P},2026-01-01T19:00:00+09:00,views,99,x,s\n"  # 10h: 24h 창 밖
        c = next(c for c in run(body)["comparisons"] if c["window_h"] == 24)
        self.assertEqual(c["verdict"], "판단 보류")
        self.assertEqual(len(c["points"]), 2)
        self.assertTrue(any(e["item_id"] == "p9" for e in c["excluded"]))

    def test_window_comparable(self):
        body = "".join(f"p{i},original,t,{P},2026-01-02T09:00:00+09:00,views,{v},x,s\n"
                       for i, v in enumerate([10, 20, 30]))
        c = next(c for c in run(body)["comparisons"] if c["window_h"] == 24)
        self.assertEqual(c["verdict"], "가설 후보")

    def test_mixed_surface_window_held(self):
        body = "".join(f"p{i},original,t,{P},2026-01-02T09:00:00+09:00,views,{v},{sf},s\n"
                       for i, (v, sf) in enumerate([(10, "x"), (20, "x"), (30, "y")]))
        c = next(c for c in run(body)["comparisons"] if c["window_h"] == 24)
        self.assertEqual(c["verdict"], "판단 보류")

    def test_mixed_channel_not_compared(self):
        body = "".join(f"p{i},original,{ch},{P},2026-01-02T09:00:00+09:00,views,{v},x,s\n"
                       for i, (v, ch) in enumerate([(10, "t"), (20, "t"), (900, "ig")]))
        c = next(c for c in run(body)["comparisons"] if c["window_h"] == 24 and c["channel"] == "t")
        self.assertEqual(c["verdict"], "판단 보류")
        self.assertEqual(len(c["points"]), 2)

    def test_nan_rejected(self):
        with self.assertRaises(readout.InputError):
            run(f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,nan,x,s\n")

    def test_inconsistent_attributes_rejected(self):
        with self.assertRaises(readout.InputError):
            run(f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,1,x,s\n"
                f"a,reply,t,{P},2026-01-01T11:00:00+09:00,views,2,x,s\n")

    def test_duplicate_surface_conflict_rejected(self):
        with self.assertRaises(readout.InputError):
            run(f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,1,x,s\n"
                f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,1,y,s\n")

    def test_empty_key_rejected(self):
        with self.assertRaises(readout.InputError):
            run(f",original,t,{P},2026-01-01T10:00:00+09:00,views,1,x,s\n")

    def test_bom_and_note_column(self):
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8-sig")
        f.write(HEAD.strip() + ",note\n" + f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,,x,s,login_wall\n")
        f.close()
        res = readout.analyze(readout.load(f.name), [24], 3)
        self.assertEqual(series(res, "a")["points"][0]["note"], "login_wall")

    def test_bad_args_exit_2(self):
        path = write(f"a,original,t,{P},2026-01-01T10:00:00+09:00,views,1,x,s\n")
        self.assertEqual(readout.main([path, "--min-n", "0"]), 2)
        self.assertEqual(readout.main([path, "--windows", "0,-1"]), 2)


if __name__ == "__main__":
    unittest.main()
