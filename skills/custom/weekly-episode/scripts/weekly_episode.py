#!/usr/bin/env python3
"""한 주의 산출물에서 다짐과 행동이 어긋난 곳을 찾아 브랜드별 이야기 초안을 만든다.

발행하지 않는다. 근거 수집(코드) → 초안(claude, 도구 없음) → 사실 검사(코드) → HTML 저장 순서다.
"""
import argparse
from datetime import date, datetime, timedelta
import fcntl
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

WORKSPACE = Path.home() / "workspace"
STATE = Path.home() / ".local/state/weekly-episode"
WWW = Path.home() / ".local/share/weekly-episode/www"
PROMPT = Path(__file__).resolve().parent.parent / "references/prompt.md"
NAMES = {"kimnoz": "김노즈", "mimo": "미모"}
WEEKDAYS = "월화수목금토일"
MAX_FAILURES = 2
# 모델에 넘기기 전에 줄 단위로 제외한다.
PRIVATE = re.compile(r"수면|취침|기상|연봉|급여|대출|계좌|병원|약 복용|가족|아내|남편|부모님|비밀번호|"
                     r"api[ _-]?key|token=|secret|[\w.+-]+@[\w-]+\.\w+", re.I)
# 공개 저장소에 남기지 않을 제외어. 한 줄에 하나씩 적으며, 파일이 없으면 실행하지 않는다.
PRIVATE_WORDS = Path.home() / ".config/weekly-episode/private-words.txt"
extra_private = []
ROUTINE = re.compile(r"^(diary:|chore: (sync|record)|Sync public notes|Mirror published|Merge (remote|branch|pull)|"
                     r"Add context packs|Daily review closeout)|infinity.*(card|카드)|SAM-\d+.*카드", re.I)
EPISODE = {
    "type": "object",
    "required": ["brand", "skip_reason", "bets", "viewer", "title", "scenes", "ending", "next_bet", "to_confirm"],
    "properties": {
        "brand": {"enum": list(NAMES)},
        "skip_reason": {"type": "string"},
        "bets": {"type": "array", "maxItems": 3, "items": {
            "type": "object", "required": ["promise", "clash", "ids"],
            "properties": {"promise": {"type": "string"}, "clash": {"type": "string"},
                           "ids": {"type": "array", "items": {"type": "string"}}}}},
        "viewer": {"type": "string"},
        "title": {"type": "string"},
        "scenes": {"type": "array", "maxItems": 5, "items": {
            "type": "object", "required": ["date", "narration", "screen", "quote", "ids"],
            "properties": {"date": {"type": "string", "description": "MM-DD"}, "narration": {"type": "string"},
                           "screen": {"type": "string"}, "quote": {"type": "string"},
                           "ids": {"type": "array", "items": {"type": "string"}}}}},
        "ending": {"type": "object", "required": ["text", "ids"], "properties": {
            "text": {"type": "string"}, "ids": {"type": "array", "items": {"type": "string"}}}},
        "next_bet": {"type": "string"},
        "to_confirm": {"type": "array", "items": {"type": "string"}},
    },
}
SCHEMA = {"type": "object", "required": ["episodes"], "properties": {
    "episodes": {"type": "array", "minItems": 2, "maxItems": 2, "items": EPISODE}}}


def is_private(text):
    return bool(PRIVATE.search(text)) or any(word in text for word in extra_private)


def run(args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, timeout=kwargs.pop("timeout", 120), **kwargs).stdout


def git(repo, *args):
    return run(["git", "-C", str(repo), *args])


def default_ref(repo):
    for ref in ("origin/HEAD", "origin/main", "origin/master"):
        if subprocess.run(["git", "-C", str(repo), "rev-parse", "-q", "--verify", ref + "^{commit}"],
                          capture_output=True).returncode == 0:
            return ref
    return None


def week_start(text):
    return datetime.strptime(text + "-1", "%G-W%V-%u").date()


def note_items(text, days):
    """월간 노트에서 해당 날짜 절의 줄을 (날짜, 문장)으로 꺼낸다."""
    wanted, current, items = {d.strftime("%m-%d") for d in days}, None, []
    for line in text.splitlines():
        heading = re.match(r"^## (\d\d-\d\d)\b\s*(.*)$", line)
        if heading:
            current = heading[1] if heading[1] in wanted else None
            line = heading[2]
        elif re.match(r"^#{1,2} ", line):
            current = None
        box = re.match(r"^\s*[-*]\s*\[([ xX])\]", line)
        body = re.sub(r"^\s*(#{3,}|[-*]|\d+\.)\s*(\[[ xX]\]\s*)?", "", line).strip()
        body = re.sub(r"\[([^\]]*)\]\([^)]*\)|https?://\S+", lambda m: m[1] or "", body).strip()
        if current and len(body) > 3:
            mark = "" if not box else " (할 일, 아직 안 함)" if box[1] == " " else " (할 일, 완료 표시됨)"
            items.append((current, body[:400] + mark))
    return items


def collect(start, warnings):
    days = [start + timedelta(days=i) for i in range(7)]
    since, until = f"{start}T00:00:00+09:00", f"{start + timedelta(days=7)}T00:00:00+09:00"
    evidence = []

    def add(kind, day, text):
        if not is_private(text):
            number = sum(e["id"].startswith(kind) for e in evidence) + 1
            evidence.append({"id": f"{kind}-{number:02}", "date": day, "text": text})

    repos = sorted(p.parent for p in WORKSPACE.glob("*/.git") if p.is_dir())
    for repo in repos:
        try:
            git(repo, "fetch", "-q", "origin")
        except (subprocess.SubprocessError, OSError):
            warnings.append(f"{repo.name}: 최신 상태를 받지 못해 저장된 기록을 사용")

    notes = WORKSPACE / "shdkej.github.io"
    for month in sorted({d.strftime("%Y-%m") for d in days}):
        try:
            text = git(notes, "show", f"{default_ref(notes)}:content/{month}.md")
            for day, line in note_items(text, [d for d in days if d.strftime("%Y-%m") == month]):
                add("N", day, line)
        except subprocess.CalledProcessError:
            warnings.append(f"{month} 노트를 읽지 못함")

    kl = WORKSPACE / "knowledge-lab"
    for day in days:
        try:
            text = git(kl, "show", f"{default_ref(kl)}:source/openclaw-system/data/daily-sessions/{day}.md")
        except subprocess.CalledProcessError:
            warnings.append(f"{day:%m-%d} 대화 기록 없음")
            continue
        for line in text.splitlines():
            if re.match(r"^- \d\d:\d\d", line):
                add("S", day.strftime("%m-%d"), line[2:])

    try:
        remote = {r["name"]: r for r in json.loads(run(
            ["gh", "repo", "list", "shdkej", "--limit", "200", "--json", "name,visibility,createdAt"]))}
    except (subprocess.SubprocessError, OSError, ValueError):
        remote = {}
        warnings.append("GitHub 저장소 목록을 읽지 못해 새 프로젝트를 확인하지 못함")

    def label(name):
        return name if remote.get(name, {}).get("visibility") == "PUBLIC" else "비공개 저장소"

    total = 0
    for repo in repos:
        ref = default_ref(repo)
        if not ref:
            continue
        name = git(repo, "remote", "get-url", "origin").strip().rsplit("/", 1)[-1].removesuffix(".git")
        log = git(repo, "log", ref, "--no-merges", f"--since={since}", f"--until={until}", "--reverse",
                  "--date=format-local:%m-%d %H:%M", "--format=%ad%x09%s")
        kept = [row.split("\t", 1) for row in log.splitlines() if "\t" in row]
        kept = [(when, subject) for when, subject in kept if not ROUTINE.search(subject)]
        total += len(kept)
        for when, subject in kept:
            add("C", when[:5], f"{when[6:]} [{label(name)}] {subject[:180]}")
        before = git(repo, "rev-list", "-1", f"--before={since}", ref).strip()
        after = git(repo, "rev-list", "-1", f"--before={until}", ref).strip()
        if before and after and before != after:
            counts = [len(git(repo, "ls-tree", "-r", "--name-only", sha).splitlines()) for sha in (before, after)]
            status = [r[0] for r in git(repo, "diff", "--name-status", "--find-renames", before, after).splitlines() if r]
            what = "지식 문서 저장소" if name == "knowledge-lab" else label(name)
            add("M", days[-1].strftime("%m-%d"),
                f"{what}: 파일 수 {counts[0]}개에서 {counts[1]}개. 한 주 사이 사라진 파일 {status.count('D')}개, "
                f"새로 생긴 파일 {status.count('A')}개(이름 변경은 제외, 합치거나 나눈 파일은 포함될 수 있음)")
    add("M", days[-1].strftime("%m-%d"), f"자동 기록을 뺀 커밋 {total}건")

    for name, info in remote.items():
        created = datetime.fromisoformat(info["createdAt"].replace("Z", "+00:00")).astimezone().date()
        if created in days:
            add("R", created.strftime("%m-%d"), f"새 프로젝트 생성: {label(name)}")

    for day in days:
        for folder in sorted((WORKSPACE / "outputs/managed" / str(day)).glob("*/")):
            if folder.name.startswith("local-weekly-episode"):
                continue
            title = next((line.lstrip("# ").strip() for f in ("summary.md", "README.md") if (folder / f).is_file()
                          for line in (folder / f).read_text(errors="replace").splitlines() if line.startswith("# ")), "")
            if title:
                add("O", day.strftime("%m-%d"), f"산출물: {title[:180]}")
    return evidence


def numbers(text):
    return {n.replace(",", "").lstrip("0") or "0" for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def check(data, evidence):
    """초안의 근거 번호·날짜·숫자·인용을 원자료와 대조해 문제 목록을 돌려준다."""
    index, problems = {e["id"]: e for e in evidence}, []
    if sorted(e["brand"] for e in data["episodes"]) != sorted(NAMES):
        problems.append("kimnoz와 mimo가 하나씩 있어야 한다")
    for episode in data["episodes"]:
        brand = episode["brand"]
        if episode["skip_reason"].strip():
            continue
        if not 3 <= len(episode["scenes"]) <= 5 or not episode["bets"]:
            problems.append(f"{brand}: 내기 1개 이상과 장면 3~5개가 필요하다")
        parts = [(f"내기 {i}", b["promise"] + " " + b["clash"], b["ids"]) for i, b in enumerate(episode["bets"], 1)]
        parts += [(f"장면 {i}", s["narration"] + " " + s["screen"], s["ids"])
                  for i, s in enumerate(episode["scenes"], 1)]
        parts.append(("결말", episode["ending"]["text"], episode["ending"]["ids"]))
        used = [i for _, _, ids in parts for i in ids]
        parts.append(("제목", " ".join([episode["title"], episode["viewer"]]), used))
        for where, text, ids in parts:
            unknown = [i for i in ids if i not in index]
            if unknown or not ids:
                problems.append(f"{brand} {where}: 근거 번호 없음 또는 잘못됨 {unknown}")
                continue
            allowed = set().union(*(numbers(index[i]["text"]) | numbers(index[i]["date"].replace("-", " ")) for i in ids))
            extra = numbers(text) - allowed
            if extra:
                problems.append(f"{brand} {where}: 근거에 없는 숫자 {sorted(extra)}")
        dates = [s["date"] for s in episode["scenes"]]
        if dates != sorted(dates):
            problems.append(f"{brand}: 장면이 날짜순이 아니다")
        for i, scene in enumerate(episode["scenes"], 1):
            cited = [index[x] for x in scene["ids"] if x in index]
            if any(e["date"] != scene["date"] for e in cited):
                problems.append(f"{brand} 장면 {i}: 날짜 {scene['date']}와 근거 날짜가 다르다")
            quote = squash(scene["quote"])
            if quote and not any(e["id"].startswith("N-") and quote in squash(e["text"]) for e in cited):
                problems.append(f"{brand} 장면 {i}: 인용이 노트 원문과 다르다")
        if is_private(json.dumps(episode, ensure_ascii=False)):
            problems.append(f"{brand}: 제외해야 할 개인정보 표현이 있다")
    return problems


def ask(prompt):
    with tempfile.TemporaryDirectory() as folder:
        reply = json.loads(run(
            ["claude", "-p", "--tools", "", "--setting-sources", "project", "--strict-mcp-config",
             "--no-session-persistence", "--model", "opus", "--output-format", "json",
             "--json-schema", json.dumps(SCHEMA)], input=prompt, cwd=folder, timeout=900))
    if reply.get("is_error") or not reply.get("structured_output"):
        raise ValueError("초안 응답이 비어 있음")
    return reply["structured_output"]


def write_draft(week, evidence, previous):
    lines = "\n".join(f"[{e['id']}] ({e['date']}) {e['text']}" for e in evidence)
    past = "\n".join(f"- {NAMES[b]}: {q}" for b, q in previous.items() if q) or "- 없음"
    prompt = f"{PROMPT.read_text()}\n## 지난 화의 질문\n{past}\n\n## 근거 ({week})\n{lines}\n"
    draft = ask(prompt)
    problems = check(draft, evidence)
    if problems:
        draft = ask(prompt + "\n## 직전 초안\n" + json.dumps(draft, ensure_ascii=False)
                    + "\n\n## 고칠 문제\n- " + "\n- ".join(problems) + "\n문제를 고친 전체 결과를 다시 낸다.\n")
        problems = check(draft, evidence)
    return draft, problems


def day_name(day, start):
    return next((WEEKDAYS[i] for i in range(7) if (start + timedelta(days=i)).strftime("%m-%d") == day), "")


def render(week, start, draft, evidence, problems, warnings):
    e, index = html.escape, {x["id"]: x for x in evidence}

    def sources(ids):
        rows = "".join(f"<li>{e(i)} · {e(index[i]['date'])} · {e(index[i]['text'])}</li>" for i in ids if i in index)
        return f"<details><summary>근거 {len(ids)}개</summary><ul>{rows}</ul></details>"

    out = []
    for ep in sorted(draft["episodes"], key=lambda x: list(NAMES).index(x["brand"])):
        out.append(f"<section><p class=brand>{NAMES[ep['brand']]}</p>")
        if ep["skip_reason"].strip():
            out.append(f"<h2>이번 주는 쉬어요</h2><p>{e(ep['skip_reason'])}</p></section>")
            continue
        out.append(f"<h2>{e(ep['title'])}</h2><p class=viewer>{e(ep['viewer'])}</p>")
        for s in ep["scenes"]:
            quote = f"<blockquote>{e(s['quote'])}</blockquote>" if s["quote"].strip() else ""
            out.append(f"<article><h3>{day_name(s['date'], start)}요일</h3><p>{e(s['narration'])}</p>{quote}"
                       f"<p class=screen>화면: {e(s['screen'])}</p>{sources(s['ids'])}</article>")
        out.append(f"<article><h3>결말</h3><p>{e(ep['ending']['text'])}</p>{sources(ep['ending']['ids'])}</article>"
                   f"<article><h3>다음 주 내기</h3><p>{e(ep['next_bet'])}</p></article>")
        if ep["to_confirm"]:
            out.append("<h3>발행 전 확인</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in ep["to_confirm"]) + "</ul>")
        if ep["bets"][1:]:
            out.append("<h3>다른 내기 후보</h3><ul>" + "".join(
                f"<li>{e(b['promise'])}<br>{e(b['clash'])}</li>" for b in ep["bets"][1:]) + "</ul>")
        out.append("</section>")
    alert = ("<p class=alert>사실 검사를 통과하지 못한 초안이에요. 아래를 고치기 전에는 쓰지 마세요.</p><ul>"
             + "".join(f"<li>{e(p)}</li>" for p in problems) + "</ul>") if problems else ""
    foot = "".join(f"<li>{e(w)}</li>" for w in warnings)
    return f"""<!DOCTYPE html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width">
<meta name=robots content=noindex><title>{week} 주간 이야기</title><style>
:root{{color-scheme:light dark}}body{{max-width:38rem;margin:auto;padding:1.5rem 1.1rem 4rem;font:17px/1.7 Pretendard,system-ui,sans-serif;word-break:keep-all;overflow-wrap:anywhere}}
h1{{font-size:1rem;font-weight:500}}h2{{font-size:1.6rem;line-height:1.35;margin:.2rem 0 .6rem}}h3{{font-size:1rem;margin:1.6rem 0 .2rem}}
section{{margin:3rem 0 5rem}}p{{margin:.3rem 0}}.brand,.viewer,.screen,details,footer{{opacity:.72}}.screen,details,footer{{font-size:.86rem}}
blockquote{{margin:.7rem 0;padding-left:.9rem;border-left:2px solid}}summary{{cursor:pointer;padding:.5rem 0}}.alert{{font-weight:700}}</style>
<h1>{week} · {start:%m.%d}~{start + timedelta(days=6):%m.%d} · 비공개 초안</h1>{alert}{''.join(out)}
<footer>근거 {len(evidence)}개. 콘텐츠 조회수·좋아요는 자동 수집 경로가 없어 포함하지 않았어요.<ul>{foot}</ul></footer></html>"""


def publish_local(week, page):
    WWW.mkdir(parents=True, exist_ok=True)
    (WWW / f"{week}.html").write_text(page)
    weeks = sorted((p.stem for p in WWW.glob("20*-W*.html")), reverse=True)
    links = "".join(f'<li><a href="{w}.html">{w}</a></li>' for w in weeks)
    (WWW / "index.html").write_text(
        '<!DOCTYPE html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width">'
        '<title>주간 이야기</title><style>:root{color-scheme:light dark}body{max-width:38rem;margin:auto;'
        f'padding:1.5rem;font:18px/2.2 system-ui}}</style><h1>주간 이야기</h1><ul>{links}</ul></html>')


def previous_bets(week):
    past = sorted(p for p in STATE.glob("20*-W*.json") if p.stem < week)
    if not past:
        return {}
    data = json.loads(past[-1].read_text())
    return {} if data["problems"] else {e["brand"]: e["next_bet"] for e in data["draft"]["episodes"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--week", help="예: 2026-W51. 생략하면 지난주")
    parser.add_argument("--force", action="store_true", help="이미 만든 주도 다시 만든다")
    parser.add_argument("--collect-only", action="store_true", help="모델을 부르지 않고 근거만 출력한다")
    args = parser.parse_args()
    os.umask(0o077)
    os.environ["TZ"] = "Asia/Seoul"
    time.tzset()
    STATE.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    week = args.week or (now.date() - timedelta(days=7)).strftime("%G-W%V")
    start = week_start(week)
    if start + timedelta(days=7) > now.date():
        parser.error("아직 끝나지 않은 주")
    # 일요일 대화 기록이 월요일 00:10에 올라오므로 자동 실행은 1시부터 만든다.
    if not args.week and now < datetime.combine(start + timedelta(days=7), datetime.min.time()) + timedelta(hours=1):
        return
    extra_private[:] = [w.strip() for w in PRIVATE_WORDS.read_text().splitlines() if w.strip()]
    warnings = []
    if args.collect_only:
        for item in collect(start, warnings):
            print(f"[{item['id']}] ({item['date']}) {item['text']}")
        print(*warnings, sep="\n", file=sys.stderr)
        return
    with (STATE / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        done, failures = STATE / f"{week}.json", STATE / f"{week}.failures"
        failed = int(failures.read_text()) if failures.exists() else 0
        if not args.force and (done.exists() or failed >= MAX_FAILURES):
            return
        try:
            evidence = collect(start, warnings)
            draft, problems = write_draft(week, evidence, previous_bets(week))
        except Exception:
            failures.write_text(str(failed + 1))
            if failed + 1 >= MAX_FAILURES and not done.exists():
                publish_local(week, "<!DOCTYPE html><html lang=ko><meta charset=utf-8><title>생성 실패</title>"
                              f"<p>{week} 이야기를 만들지 못했어요. 자동 재시도도 멈췄어요.</p></html>")
            raise
        page = render(week, start, draft, evidence, problems, warnings)
        folder = WORKSPACE / "outputs/managed" / str(now.date()) / f"local-weekly-episode-{week}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "episode.html").write_text(page)
        record = json.dumps({"draft": draft, "evidence": evidence, "problems": problems, "warnings": warnings},
                            ensure_ascii=False, indent=1)
        (folder / "episode.json").write_text(record)
        titles = "".join(f"- {NAMES[e['brand']]}: {e['title'] or '쉼 — ' + e['skip_reason']}\n" for e in draft["episodes"])
        (folder / "summary.md").write_text(
            f"# {week} 주간 이야기 초안\n\n관측: {now:%Y-%m-%d %H:%M} KST\n\n{titles}\n"
            f"사실 검사: {'통과' if not problems else '미통과 ' + str(len(problems)) + '건'}\n다음 행동: 읽고 채택 여부 결정(미발행)\n")
        (folder / ".managed-output.json").write_text(json.dumps(
            {"task_id": folder.name, "date": str(now.date()), "observed_at": now.astimezone().isoformat(timespec="seconds"),
             "period": f"{start}..{start + timedelta(days=6)}", "status": "draft-private",
             "files": ["summary.md", "episode.html", "episode.json"]}, ensure_ascii=False))
        publish_local(week, page)
        done.write_text(record)
        failures.unlink(missing_ok=True)
        print(now.isoformat(timespec="seconds"), week, "passed" if not problems else f"problems={len(problems)}",
              folder, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # 명령에 계정 정보가 들어갈 수 있어 실패 종류만 남긴다.
        print(datetime.now().isoformat(timespec="seconds"), type(error).__name__,
              error.cmd[0:1] if isinstance(error, subprocess.SubprocessError) else "", file=sys.stderr)
        sys.exit(1)
