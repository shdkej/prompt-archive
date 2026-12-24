#!/usr/bin/env python3
"""오늘(또는 지정 날짜)의 Claude Code, Codex, Antigravity CLI, Hermes 세션 요약 스크립트

사용법:
  python3 daily-sessions.py          # 오늘
  python3 daily-sessions.py 2026-02-20  # 특정 날짜
"""

import json
import re
import sqlite3
import sys
import os
from datetime import datetime, timedelta
from pathlib import Path

CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"
CATEGORIES_FILE = Path.home() / ".claude" / "project-categories.json"

# 기본 분류 규칙
DEFAULT_CATEGORIES = {
    "~/dev/": "업무",
    "~/workspace/": "개인",
}


def load_categories():
    if CATEGORIES_FILE.exists():
        with open(CATEGORIES_FILE) as f:
            data = json.load(f)
        # project-categories.json 실제 구조 지원
        if "categories" in data:
            result = {}
            for key, val in data["categories"].items():
                label = val.get("description", key)
                for p in val.get("patterns", []):
                    result[p] = label
            return result
        return data
    return DEFAULT_CATEGORIES


def dir_to_path(project_dir_name):
    """디렉토리명을 원래 경로로 복원 (DFS + 실제 경로 검증)
    -Users-seongho-noh-workspace-prompt-archive → /Users/seongho-noh/workspace/prompt-archive
    """
    parts = project_dir_name.lstrip("-").split("-")

    def dfs(idx, current_path):
        if idx == len(parts):
            if Path(current_path).exists():
                return current_path
            return None
        segment = parts[idx]
        # 선택 1: 새 디렉토리로 분리 (/)
        new_path = current_path + "/" + segment
        if Path(new_path).exists() or Path(new_path).parent.exists():
            result = dfs(idx + 1, new_path)
            if result:
                return result
        # 선택 2: 현재 세그먼트에 이어붙이기 (-)
        concat_path = current_path + "-" + segment
        result = dfs(idx + 1, concat_path)
        if result:
            return result
        return None

    result = dfs(1, "/" + parts[0])  # 첫 세그먼트는 루트
    return result or ("/" + "-".join(parts))


def classify_path(path):
    categories = load_categories()
    home = str(Path.home())
    for pattern, category in categories.items():
        expanded = pattern.replace("~", home)
        if expanded in path:
            return category
    return "기타"


def extract_user_messages(filepath, max_messages=10):
    """세션 파일에서 사용자 메시지 추출"""
    messages = []
    with open(filepath) as f:
        for line in f:
            try:
                d = json.loads(line)
                role = d.get("message", {}).get("role", "")
                if role != "user":
                    continue
                content = d["message"].get("content", "")
                if isinstance(content, list):
                    for c in content:
                        if isinstance(c, dict) and c.get("type") == "text":
                            t = c["text"].strip()
                            if t and not t.startswith("<"):
                                messages.append(t[:200])
                elif isinstance(content, str):
                    t = content.strip()
                    if t and not t.startswith("<"):
                        messages.append(t[:200])
            except (json.JSONDecodeError, KeyError):
                continue
            if len(messages) >= max_messages:
                break
    return messages


GAP = timedelta(minutes=30)
MIN_AGENT = timedelta(minutes=5)  # 이보다 짧은 에이전트 작업은 따로 적지 않는다
# 사람이 직접 보낸 메시지가 아닌 자동 실행 입력
AUTOMATED = ("<", "[MESSAGE FROM NON-USER SOURCE", "Tool loaded.", "This session is being continued")


# 사용자가 시키지 않은 턴이나 별도 명령의 시작. 이후 응답은 앞 메시지의 작업으로 보지 않는다.
OTHER_TURN = ("<command-", "<task-notification", "[MESSAGE FROM NON-USER SOURCE")


def spans(turns):
    """메시지 시각을 30분 넘게 비면 끊어 `HH:MM~HH:MM` 활동 구간으로 묶는다.

    turns는 [메시지 시각, 에이전트 종료 시각 또는 None] 목록이다. 구간은 메시지 시각만으로 정하고,
    에이전트가 5분 이상 더 늦게 끝났으면 `(에이전트 ~HH:MM)`을 따로 붙인다.
    """
    blocks = []
    for start, done in sorted(turns, key=lambda turn: turn[0]):
        if blocks and start - blocks[-1][1] <= GAP:
            blocks[-1][1] = start
        else:
            blocks.append([start, start, start])
        blocks[-1][2] = max(blocks[-1][2], done or start)
    labels = []
    for block in blocks:
        long_run = block[2] - block[1] >= MIN_AGENT
        first, last, done = (t.strftime("%H:%M") for t in block)
        label = first if first == last else f"{first}~{last}"
        labels.append(f"{label} (에이전트 ~{done})" if long_run else label)
    return ", ".join(labels)


def claude_times(filepath, target_date):
    """대상 날짜에 사용자가 직접 보낸 메시지와 그 턴의 마지막 응답 시각. OpenClaw 내부 실행은 제외한다."""
    times = []
    turn = None
    with open(filepath, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
                role = d.get("message", {}).get("role")
                if role == "assistant" and d.get("type", role) == role and turn and not d.get("isSidechain"):
                    stamp = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).astimezone()
                    if stamp.strftime("%Y-%m-%d") == target_date:
                        turn[1] = stamp.replace(tzinfo=None)
                    continue
                if role != "user" or d.get("type", role) != role:
                    continue
                if (d.get("origin") or {}).get("kind", "human") != "human":
                    turn = None  # 백그라운드 알림, 다른 세션 등이 깨운 턴
                    continue
                if d.get("isMeta"):
                    continue
                if "/.openclaw" in d.get("cwd", ""):
                    return []
                content = d["message"].get("content", "")
                parts = content if isinstance(content, list) else [{"type": "text", "text": content}]
                text = "".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
                if text.startswith(OTHER_TURN):
                    turn = None
                if not text or text.startswith(AUTOMATED) or "<<<BEGIN_OPENCLAW" in text:
                    continue
                stamp = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).astimezone()
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            turn = None
            if stamp.strftime("%Y-%m-%d") == target_date:
                turn = [stamp.replace(tzinfo=None), None]
                times.append(turn)
    return times


DIARY_SYNC_MARKER = "너는 일일 활동 로그 유지자"


def is_diary_sync_session(filepath):
    """diary-sync.sh가 claude -p로 만든 세션인지 판별"""
    try:
        with open(filepath) as f:
            for line in f:
                try:
                    d = json.loads(line)
                    if d.get("message", {}).get("role") != "user":
                        continue
                    content = d["message"].get("content", "")
                    if isinstance(content, list):
                        text = " ".join(
                            c.get("text", "")
                            for c in content
                            if isinstance(c, dict) and c.get("type") == "text"
                        )
                    else:
                        text = content if isinstance(content, str) else ""
                    return DIARY_SYNC_MARKER in text
                except (json.JSONDecodeError, KeyError):
                    continue
    except OSError:
        pass
    return False


def find_claude_sessions(target_date):
    """대상 날짜에 수정된 세션 파일 탐색"""
    sessions = []
    if not CLAUDE_PROJECTS.exists():
        return sessions

    start = datetime.strptime(target_date, "%Y-%m-%d")
    end = start + timedelta(days=1)

    for project_dir in CLAUDE_PROJECTS.iterdir():
        # OpenClaw 워크스페이스의 세션은 사용자가 아니라 에이전트가 자동 실행한 것이다.
        if not project_dir.is_dir() or "--openclaw" in project_dir.name:
            continue
        for f in project_dir.glob("*.jsonl"):
            if "subagents" in str(f):
                continue
            mtime = datetime.fromtimestamp(f.stat().st_mtime)
            if start <= mtime < end:
                if is_diary_sync_session(f):
                    continue
                sessions.append(
                    {
                        "file": f,
                        "path": dir_to_path(project_dir.name),
                        "source": "Claude",
                        "mtime": mtime,
                        "times": claude_times(f, target_date),
                    }
                )

    sessions.sort(key=lambda s: s["mtime"])
    return sessions


def codex_session(filepath, day):
    """한 세션의 현지 날짜별 실제 사용자 이벤트만 모은다."""
    messages = []
    times = []
    turn = None
    last_time = None
    cwd = None
    first_request = True
    pending = {}
    with filepath.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            payload = record.get("payload")
            if not isinstance(payload, dict):
                continue
            if record.get("type") == "session_meta":
                source = payload.get("source")
                if isinstance(source, dict) and "subagent" in source:
                    return None
                if source == "exec" and cwd is None:
                    return None  # `codex exec`로 시작한 자동 실행(Red 검토 등)
                cwd = payload.get("cwd")
                continue
            if record.get("type") != "event_msg":
                continue
            kind = payload.get("type")
            if kind == "task_started":
                pending.clear()
                turn = None
                continue
            if kind in ("task_complete", "turn_aborted"):
                try:
                    stamp = datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).astimezone()
                except (KeyError, ValueError, AttributeError):
                    continue
                if turn and stamp.date() == day:
                    turn[1] = stamp.replace(tzinfo=None)
                turn = None
                continue
            if kind == "user_message":
                msg = payload.get("message")
            elif kind == "item_completed":
                item = payload.get("item")
                if not isinstance(item, dict) or item.get("type") != "UserMessage":
                    continue
                msg = "\n".join(
                    part["text"] for part in item.get("content", [])
                    if isinstance(part, dict) and part.get("type") == "text"
                    and isinstance(part.get("text"), str)
                )
            else:
                continue
            if not isinstance(msg, str):
                continue
            msg = msg.strip()
            if not msg or msg.startswith(("# AGENTS.md instructions for ", "<environment_context>",
                                          "<INSTRUCTIONS>", "<subagent_notification>")):
                continue
            if first_request:
                if DIARY_SYNC_MARKER in msg:
                    return None
                first_request = False
            try:
                stamp = datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")).astimezone()
            except (KeyError, ValueError, AttributeError):
                continue
            if stamp.date() != day:
                continue
            # 일부 버전은 동일 턴에서 두 이벤트 형식으로 같은 발화를 남긴다.
            other = "item_completed" if kind == "user_message" else "user_message"
            if pending.get((msg, other), 0):
                pending[msg, other] -= 1
                continue
            pending[msg, kind] = pending.get((msg, kind), 0) + 1
            last_time = stamp.replace(tzinfo=None)
            turn = [last_time, None]
            times.append(turn)
            if len(messages) < 5:
                messages.append(msg[:200])
    if messages and isinstance(cwd, str):
        return {"path": cwd, "source": "Codex", "mtime": last_time, "messages": messages, "times": times}


def find_codex_sessions(target_date):
    day = datetime.strptime(target_date, "%Y-%m-%d")
    root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    sessions = []
    for folder in ("sessions", "archived_sessions"):
        for filepath in (root / folder).rglob("rollout-*.jsonl"):
            try:
                # 시작 디렉터리가 전날이어도 오늘 재개한 세션을 포함한다.
                if filepath.stat().st_mtime < day.timestamp():
                    continue
                session = codex_session(filepath, day.date())
            except FileNotFoundError:
                continue  # 실행 중 보관 폴더로 이동된 경우
            if session:
                sessions.append(session)
    return sessions


def find_agy_sessions(target_date):
    """Antigravity CLI(agy) 입력 기록에서 대상 날짜의 대화를 모은다."""
    root = Path(os.environ.get("AGY_HOME") or Path.home() / ".gemini" / "antigravity-cli")
    day = datetime.strptime(target_date, "%Y-%m-%d").date()
    conversations = {}
    seen = set()
    try:
        stream = (root / "history.jsonl").open(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    with stream:
        for line in stream:
            try:
                record = json.loads(line)
                msg = record["display"].strip()
                stamp = datetime.fromtimestamp(record["timestamp"] / 1000)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError):
                continue
            # 같은 입력이 대화 ID 없이 한 번, 있는 채로 한 번 기록되기도 한다.
            if stamp.date() != day or not msg or msg.startswith("/") or (msg, stamp) in seen:
                continue
            seen.add((msg, stamp))
            path = record.get("workspace") if isinstance(record.get("workspace"), str) else ""
            key = record.get("conversationId") or path
            session = conversations.setdefault(key, {"path": path, "source": "Antigravity",
                                                     "mtime": stamp, "messages": [], "times": []})
            session["mtime"] = max(session["mtime"], stamp)
            session["times"].append([stamp, None])  # 입력 기록에는 종료 시각이 없다
            if len(session["messages"]) < 5:
                session["messages"].append(msg[:200])
    return [s for s in conversations.values()
            if s["path"] and DIARY_SYNC_MARKER not in s["messages"][0]]


HERMES_NOTICES = ("[ASYNC DELEGATION", "[IMPORTANT:", "[System:", "[CONTEXT COMPACTION", "[STILL IN PROGRESS",
                  "You've reached the max")
SLACK_SENDER = re.compile(r"\[[^\]|\n]+ \| Slack user <@(\w+)>\] ?")


def hermes_owner(root):
    """Slack에서 사용자의 글을 가려낼 ID. 공개 저장소에 적지 않고 Hermes 홈 채널 설정에서 읽는다."""
    try:
        import yaml
        config = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
        return config["platforms"]["slack"]["home_channel"]["user_id"]
    except (ImportError, OSError, KeyError, TypeError):
        return None


def hermes_request(text, owner):
    """Slack에서 다른 에이전트가 지니에게 맡긴 글만 머리말·스레드 인용을 떼고 돌려준다. 아니면 None."""
    if text.startswith("[OUT-OF-BAND USER MESSAGE"):
        text = text.partition("\n")[2].replace("[/OUT-OF-BAND USER MESSAGE]", "")
    sender = None
    if text.startswith("Gateway message origin"):
        _, header, text = (text.split("\n", 2) + ["", ""])[:3]
        sender = json.loads(header).get("user_id")
        text = text.partition("\n\n")[2]
    if text.startswith("[Thread context"):
        text = text.partition("[End of thread context]")[2].strip().removeprefix("[New message]").strip()
    match = SLACK_SENDER.match(text)
    if match:
        sender = match.group(1)
        text = text[match.end():]
    text = text.strip()
    if not owner or not sender or sender == owner:
        return None
    return text if text and not text.startswith(HERMES_NOTICES) else None


def find_hermes_sessions(target_date):
    """지니(Hermes)가 스스로 한 작업. 사용자와 직접 나눈 대화는 제외한다.

    크론·일회성 실행은 실행마다 시작·종료 시각과 최종 답변을, Slack은 다른 에이전트의 요청을 모은다.
    하위 에이전트는 부모 실행에 포함되므로 따로 적지 않는다. 할 일이 없던 크론은 답변이 없어 빠진다.
    """
    root = Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes")
    if not (root / "state.db").exists():
        return []
    owner = hermes_owner(root)
    start = datetime.strptime(target_date, "%Y-%m-%d")
    day = (start.timestamp(), (start + timedelta(days=1)).timestamp())
    db = sqlite3.connect(f"{(root / 'state.db').as_uri()}?mode=ro", uri=True, timeout=10)
    try:
        runs = db.execute(
            "SELECT s.source, s.title, s.started_at, MAX(m.timestamp),"
            " (SELECT content FROM messages WHERE session_id = s.id AND role = 'assistant'"
            "  AND TRIM(COALESCE(content, '')) <> '' ORDER BY id DESC LIMIT 1)"
            " FROM sessions s JOIN messages m ON m.session_id = s.id"
            " WHERE s.source IN ('cron', 'oneshot', 'tool') AND s.ended_at IS NOT NULL"
            " AND s.started_at >= ? AND s.started_at < ? GROUP BY s.id", day).fetchall()
        rows = db.execute(
            "SELECT s.id, m.role, m.content, m.display_kind, m.timestamp"
            " FROM sessions s JOIN messages m ON m.session_id = s.id"
            " WHERE s.source = 'slack' AND m.role IN ('user', 'assistant')"
            " AND m._compressed_summary = 0 AND m.timestamp >= ? AND m.timestamp < ? ORDER BY m.timestamp, m.id",
            day).fetchall()
    finally:
        db.close()
    sessions = []
    for source, title, begun, done, answer in runs:
        lines = [line.strip() for line in (answer or "").splitlines() if line.strip()]
        if not lines or lines[0].startswith("[SILENT]"):
            continue
        begun = datetime.fromtimestamp(begun)
        done = min(datetime.fromtimestamp(done), start + timedelta(hours=23, minutes=59))
        sessions.append({"path": str(Path.home()), "source": "Hermes", "mtime": begun, "messages": lines,
                         "name": (title or source).split(" · ")[0], "run": (begun, done)})
    requests = {}
    turns = {}
    seen = set()
    for key, role, content, kind, timestamp in rows:
        stamp = datetime.fromtimestamp(timestamp)
        if role == "assistant":
            if turns.get(key):
                turns[key][1] = stamp
            continue
        try:
            msg = hermes_request(content or "", owner) if kind in (None, "steer") else None
        except (ValueError, AttributeError):
            msg = None
        if msg and (msg, timestamp) in seen:
            continue  # 대화 압축 때 다시 저장된 같은 글
        turns[key] = None  # 사용자의 글이나 알림이 시작한 턴
        if not msg:
            continue
        seen.add((msg, timestamp))
        turns[key] = [stamp, None]
        session = requests.setdefault(key, {"path": str(Path.home()), "source": "Hermes", "name": "Slack 요청",
                                            "messages": [], "times": []})
        session["mtime"] = stamp
        session["times"].append(turns[key])
        session["messages"].append("요청: " + msg)
    return sessions + list(requests.values())


def main():
    if len(sys.argv) > 1:
        target_date = sys.argv[1]
    else:
        target_date = datetime.now().strftime("%Y-%m-%d")

    print(f"# 세션 요약 - {target_date}\n")

    sessions = (find_claude_sessions(target_date) + find_codex_sessions(target_date)
                + find_agy_sessions(target_date) + find_hermes_sessions(target_date))
    sessions.sort(key=lambda s: s["mtime"])
    if not sessions:
        print("세션 없음")
        return

    by_category = {}
    for s in sessions:
        cat = classify_path(s["path"])
        by_category.setdefault(cat, []).append(s)

    for cat, items in by_category.items():
        print(f"## {cat}\n")
        for i, s in enumerate(items, 1):
            project_name = Path(s["path"]).name or s["path"]
            if "run" in s:  # 에이전트 단독 실행은 시작~종료를 그대로 적는다
                begun, done = (t.strftime("%H:%M") for t in s["run"])
                time_str = begun if begun == done else f"{begun}~{done}"
            else:
                time_str = spans(s["times"]) or s["mtime"].strftime("%H:%M")
            messages = s["messages"] if "messages" in s else extract_user_messages(s["file"])
            if s["source"] == "Codex":
                project_name += " [Codex]"
            elif s["source"] == "Antigravity":
                project_name += " [agy]"
            elif s["source"] == "Hermes":
                project_name = f"[지니] {s['name']}"

            print(f"**{i}. {project_name}** ({time_str})")
            if messages:
                for m in messages[:5]:
                    # 긴 메시지는 첫 줄만
                    first_line = m.split("\n")[0][:300 if s["source"] == "Hermes" else 120]
                    print(f"  - {first_line}")
            else:
                print("  - (메시지 없음)")
            print()

    print(f"---\n총 {len(sessions)}개 세션")


if __name__ == "__main__":
    main()
