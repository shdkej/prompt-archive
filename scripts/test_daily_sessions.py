import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


COLLECTOR = Path(__file__).with_name("daily-sessions.py")


class DailySessionsTest(unittest.TestCase):
    def test_combined_daily_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            project = home / "workspace" / "example"
            project.mkdir(parents=True)
            codex = home / "custom-codex"
            folder = codex / "sessions/2026/02/19"
            folder.mkdir(parents=True)
            before = "2026-02-19T14:59:59Z"
            after = "2026-02-19T15:00:00Z"

            def event(kind, **fields):
                return {"type": "event_msg", "timestamp": after,
                        "payload": {"type": kind, **fields}}

            def meta(source):
                return {"type": "session_meta", "payload": {"cwd": str(project), "source": source}}

            def write(path, records):
                path.write_text("".join(json.dumps(r) + "\n" for r in records) + "{")

            def run():
                return subprocess.check_output(
                    [sys.executable, str(COLLECTOR), "2026-02-20"], text=True,
                    env={**os.environ, "HOME": tmp, "CODEX_HOME": str(codex), "TZ": "Asia/Seoul"},
                )

            request = event("user_message", message="repeat")
            completed = event("item_completed", item={"type": "UserMessage",
                              "content": [{"type": "text", "text": "repeat"}]})
            write(folder / "rollout-main.jsonl", [
                meta("vscode"), event("user_message", message="# AGENTS.md instructions for example"),
                {**event("user_message", message="yesterday"), "timestamp": before},
                request, completed, event("task_started"), completed,
                event("item_completed", item={"type": "AgentMessage", "text": "internal"}),
                *[event("user_message", message=f"extra-{i}") for i in range(4)],
            ])
            write(folder / "rollout-child.jsonl", [meta({"subagent": {}}), request])
            write(folder / "rollout-exec.jsonl", [meta("exec"), event("user_message", message="auto review")])
            write(folder / "rollout-diary.jsonl", [
                meta("cli"), {**event("user_message", message="너는 일일 활동 로그 유지자"), "timestamp": before},
                request,
            ])
            archive = codex / "archived_sessions"
            archive.mkdir()
            write(archive / "rollout-old.jsonl", [meta("cli"), event("user_message", message="archived")])
            output = run()
            self.assertIn("총 2개 세션", output)
            self.assertIn("## 개인", output)
            self.assertEqual(output.count("example [Codex]"), 2)
            self.assertEqual(output.count("  - repeat\n"), 2)
            self.assertIn("  - archived", output)
            for excluded in ("AGENTS.md", "yesterday", "internal", "extra-3", "auto review"):
                self.assertNotIn(excluded, output)

            claude = home / ".claude/projects" / str(project).replace("/", "-")
            claude.mkdir(parents=True)
            transcript = claude / "example.jsonl"
            write(transcript, [{"message": {"role": "user", "content": "claude request"}}])
            os.utime(transcript, (1771513200, 1771513200))  # 2026-02-20 00:00 KST
            output = run()
            self.assertIn("총 3개 세션", output)
            self.assertIn("  - claude request", output)

            def said(text, stamp):
                return {"timestamp": stamp, "message": {"role": "user", "content": text}}
            write(transcript, [
                said("yesterday", before), said("claude request", "2026-02-20T01:00:00Z"),
                said("next", "2026-02-20T01:25:00Z"), said("<command-name>", "2026-02-20T01:40:00Z"),
                said("[MESSAGE FROM NON-USER SOURCE", "2026-02-20T01:45:00Z"),
                said("later", "2026-02-20T05:00:00Z"),
            ])
            os.utime(transcript, (1771570800, 1771570800))
            self.assertIn("example** (10:00~10:25, 14:00)", run())

            def replied(stamp, **fields):
                return {"timestamp": stamp, "message": {"role": "assistant", "content": []}, **fields}
            write(transcript, [
                said("claude request", "2026-02-20T01:00:00Z"), replied("2026-02-20T01:05:00Z"),
                said("next", "2026-02-20T01:25:00Z"),
                {"timestamp": "2026-02-20T01:30:00Z", "message": {"role": "user", "content": [{"type": "tool_result"}]}},
                replied("2026-02-20T02:10:00Z"), replied("2026-02-20T02:20:00Z", isSidechain=True),
                {**said("<task-notification>", "2026-02-20T03:00:00Z"), "origin": {"kind": "task-notification"}},
                replied("2026-02-20T03:30:00Z"),
                said("later", "2026-02-20T05:00:00Z"), replied("2026-02-20T05:04:00Z"),
                said("<command-name>/x", "2026-02-20T05:10:00Z"), replied("2026-02-20T05:20:00Z"),
                said("night", "2026-02-20T14:50:00Z"), replied("2026-02-20T14:55:00Z"),
                replied("2026-02-20T15:10:00Z"),  # 자정 이후
            ])
            os.utime(transcript, (1771570800, 1771570800))
            self.assertIn("example** (10:00~10:25 (에이전트 ~11:10), 14:00, 23:50 (에이전트 ~23:55))", run())

            def at(record, stamp):
                return {**record, "timestamp": stamp}
            write(folder / "rollout-timed.jsonl", [
                meta("cli"), event("task_started"),
                at(event("user_message", message="timed"), "2026-02-20T01:00:00Z"),
                at(event("task_complete"), "2026-02-20T01:40:00Z"),
                event("task_started"), at(event("task_complete"), "2026-02-20T03:00:00Z"),  # 사용자 입력 없는 턴
            ])
            self.assertIn("example [Codex]** (10:00 (에이전트 ~10:40))", run())
            (folder / "rollout-timed.jsonl").unlink()

            agy = home / ".gemini/antigravity-cli"
            agy.mkdir(parents=True)
            today, yesterday = 1771513200000, 1771513199000  # 2026-02-20 00:00 KST, 1초 전
            def prompt(text, stamp=today, conversation=None):
                record = {"display": text, "timestamp": stamp, "workspace": str(project)}
                return {**record, "conversationId": conversation} if conversation else record
            write(agy / "history.jsonl", [
                prompt("agy request"), prompt("agy request", conversation="a"),
                prompt("/usage", conversation="a"), prompt("agy old", yesterday, "a"),
                prompt("other request", today + 1, "b"),
                prompt("너는 일일 활동 로그 유지자", today, "c"),
            ])
            output = run()
            self.assertIn("총 5개 세션", output)
            self.assertEqual(output.count("example [agy]"), 2)
            self.assertIn("  - other request", output)
            for excluded in ("/usage", "agy old", "일일 활동"):
                self.assertNotIn(excluded, output)


if __name__ == "__main__":
    unittest.main()
