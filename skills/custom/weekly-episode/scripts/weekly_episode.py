#!/usr/bin/env python3
"""한 주의 산출물을 글쓰기 자료로 묶고, 에이전트가 쓴 주제 후보와 대본을 검사해 저장한다.

글은 이 스킬을 읽은 에이전트가 쓴다. 이 프로그램은 모델을 부르지 않고 SNS에 발행하지 않는다.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import html
from itertools import combinations, product
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

WORKSPACE = Path.home() / "workspace"
STATE = Path.home() / ".local/state/weekly-episode"
WWW = Path.home() / ".local/share/weekly-episode/www"
REFERENCES = Path(__file__).resolve().parent.parent / "references"
NAMES = {"kimnoz": "김노즈", "mimo": "미모"}
WEEKDAYS = "월화수목금토일"
CHROME = "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe"
HOOK_LIMIT, EVIDENCE_LIMIT = 40, 140
SHAPES = ["도전", "결과", "고백", "반전"]
READERS, RANKED, ROUNDS = 3, 24, 2
# 뒤를 감추기만 하는 끝맺음. 초안 전체에서 각각 두 번까지만 쓴다.
STOCK_ENDINGS = ["생기는 일", "생긴 일", "벌어진 일", "이유", "결과"]
SNS_ITEMS = WORKSPACE / "space/infra-aws-static-sites/sites/sns/dist/data/items.json"
HOOK_PATTERNS = "source/minimal-collect/references/korean-sns-hooks.md"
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
    "required": ["viewer", "title", "scenes", "ending", "next_bet", "to_confirm"],
    "properties": {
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
TOPICS = {"type": "object", "required": ["topics"], "properties": {
    "topics": {"type": "array", "minItems": 6, "maxItems": 8, "items": {
        "type": "object", "required": ["brand", "topic", "drafts", "evidence", "ids"],
        "properties": {"brand": {"enum": list(NAMES)}, "topic": {"type": "string"},
                       "drafts": {"type": "array", "minItems": 4, "maxItems": 4, "items": {
                           "type": "object", "required": ["shape", "hook"],
                           "properties": {"shape": {"enum": SHAPES}, "hook": {"type": "string"}}}},
                       "evidence": {"type": "string"}, "ids": {"type": "array", "items": {"type": "string"}}}}}}}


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


def check_parts(parts, index):
    """(위치, 글, 근거 번호) 목록에서 없는 번호와 근거에 없는 숫자를 찾는다."""
    problems = []
    for where, text, ids in parts:
        unknown = [i for i in ids if i not in index]
        if unknown or not ids:
            problems.append(f"{where}: 근거 번호 없음 또는 잘못됨 {unknown}")
            continue
        allowed = set().union(*(numbers(index[i]["text"]) | numbers(index[i]["date"].replace("-", " ")) for i in ids))
        extra = numbers(text) - allowed
        if extra:
            problems.append(f"{where}: 근거에 없는 숫자 {sorted(extra)}")
        if is_private(text):
            problems.append(f"{where}: 제외해야 할 개인정보 표현이 있다")
    return problems


def check_topics(data, evidence):
    index = {e["id"]: e for e in evidence}
    topics = data["topics"]
    problems = check_parts([(f"주제 {i}", " ".join([t["topic"], t["evidence"], *(d["hook"] for d in t["drafts"])]), t["ids"])
                            for i, t in enumerate(topics, 1)], index)
    for i, topic in enumerate(topics, 1):
        source = squash(" ".join(index[x]["text"] for x in topic["ids"] if x in index))
        for draft in topic["drafts"]:
            hook = draft["hook"].strip()
            if not 0 < len(hook) <= HOOK_LIMIT:
                problems.append(f"주제 {i}: 문구는 1~{HOOK_LIMIT}자여야 한다 ({hook})")
            if draft["shape"] == "도전" and not hook.endswith("기"):
                problems.append(f"주제 {i}: 도전 문구는 '~하기'로 끝나야 한다 ({hook})")
        shapes = [d["shape"] for d in topic["drafts"]]
        if shapes.count("도전") != 2 or len(set(shapes)) != 3:
            problems.append(f"주제 {i}: 도전 2개와 서로 다른 나머지 틀 2개를 쓴다")
        if len(topic["evidence"]) > EVIDENCE_LIMIT:
            problems.append(f"주제 {i}: 근거 요약은 {EVIDENCE_LIMIT}자 이내여야 한다")
        for quote in re.findall(r"[“\"]([^”\"]+)[”\"]", " ".join([topic["evidence"], *(d["hook"] for d in topic["drafts"])])):
            if squash(quote).rstrip(".") not in source:
                problems.append(f"주제 {i}: 큰따옴표 인용이 원문과 다르다")
    hooks = [squash(d["hook"]) for t in topics for d in t["drafts"]]
    if len(set(hooks)) != len(hooks):
        problems.append("문구가 겹친다")
    problems += [f"'{ending}'로 끝나는 문구는 두 개까지만 쓴다" for ending in STOCK_ENDINGS
                 if sum(h.rstrip("?.!").endswith(ending) for h in hooks) > 2]
    return problems


def shuffled(topics, anchors, week):
    """심사 번호 순서대로 (주제 순번, 초안)을 돌려준다. 순번이 없으면 비교하려고 섞은 기준 문구다."""
    entries = [(i, draft) for i, topic in enumerate(topics) for draft in topic["drafts"]]
    entries += [(None, {"shape": "기준", "hook": hook}) for hook in anchors]
    random.Random(week).shuffle(entries)
    return entries


def check_votes(votes, count):
    problems = []
    if not isinstance(votes, list) or len(votes) != READERS:
        return [f"독자 {READERS}명의 결과가 필요하다"]
    for i, vote in enumerate(votes, 1):
        ranking, unclear = (vote.get("ranking"), vote.get("unclear")) if isinstance(vote, dict) else (None, None)
        if not isinstance(ranking, list) or not isinstance(unclear, list):
            problems.append(f"독자 {i}: ranking과 unclear 목록이 필요하다")
        elif any(type(n) is not int or not 1 <= n <= count for n in ranking + unclear):
            problems.append(f"독자 {i}: 목록에 없는 번호가 있다")
        elif len(ranking) != RANKED or len(set(ranking)) != RANKED:
            problems.append(f"독자 {i}: 서로 다른 번호 {RANKED}개를 순위대로 적어야 한다")
    return problems


def points(number, votes):
    """순위 점수의 합. 독자 절반 이상이 뜻을 모르면 0점이다."""
    if sum(number in v["unclear"] for v in votes) * 2 > len(votes):
        return 0
    return sum(RANKED - v["ranking"].index(number) for v in votes if number in v["ranking"])


def standings(topics, anchors, votes, week):
    """점수순 (점수, 주제 순번, 초안, 뜻을 모른 독자 수). 고쳐 쓸 때 본다."""
    rows = [(points(n, votes), i, draft, sum(n in v["unclear"] for v in votes))
            for n, (i, draft) in enumerate(shuffled(topics, anchors, week), 1)]
    return sorted(rows, key=lambda row: -row[0])


def choose(topics, anchors, votes, week):
    """독자 순위로 주제 5개와 문구를 고른다. 브랜드와 틀이 쏠리지 않는 조합을 먼저, 그 안에서 점수를 본다."""
    options = {}
    for score, i, draft, _ in standings(topics, anchors, votes, week):
        if i is not None and score:
            options.setdefault(i, {}).setdefault(draft["shape"], (score, i, draft))

    def value(group):
        brands = [topics[i]["brand"] for _, i, _ in group]
        shapes = [draft["shape"] for _, _, draft in group]
        return (min(brands.count(b) for b in NAMES) >= 2, max(map(shapes.count, shapes)) <= 2,
                shapes.count("도전") == 2, sum(score for score, _, _ in group))

    if not options:
        return []
    groups = (group for picked in combinations(sorted(options), min(5, len(options)))
              for group in product(*(options[i].values() for i in picked)))
    return [{**topics[i], **draft, "score": score}
            for score, i, draft in sorted(max(groups, key=value), key=lambda row: -row[0])]


def check_episode(episode, evidence):
    """대본의 근거 번호·날짜·숫자·인용을 원자료와 대조해 문제 목록을 돌려준다."""
    index, problems = {e["id"]: e for e in evidence}, []
    scenes = episode["scenes"]
    if not 3 <= len(scenes) <= 5:
        problems.append("장면 3~5개가 필요하다")
    parts = [(f"장면 {i}", s["narration"] + " " + s["screen"], s["ids"]) for i, s in enumerate(scenes, 1)]
    parts.append(("결말", episode["ending"]["text"], episode["ending"]["ids"]))
    parts.append(("제목", episode["title"] + " " + episode["viewer"], [i for _, _, ids in parts for i in ids]))
    problems += check_parts(parts, index)
    dates = [s["date"] for s in scenes]
    if dates != sorted(dates):
        problems.append("장면이 날짜순이 아니다")
    for i, scene in enumerate(scenes, 1):
        cited = [index[x] for x in scene["ids"] if x in index]
        if any(e["date"] != scene["date"] for e in cited):
            problems.append(f"장면 {i}: 날짜 {scene['date']}와 근거 날짜가 다르다")
        quote = squash(scene["quote"])
        if quote and not any(e["id"].startswith("N-") and quote in squash(e["text"]) for e in cited):
            problems.append(f"장면 {i}: 인용이 노트 원문과 다르다")
    if is_private(json.dumps(episode, ensure_ascii=False)):
        problems.append("제외해야 할 개인정보 표현이 있다")
    return problems


def check_shape(value, schema, where="결과"):
    """제출한 JSON이 정해진 필드를 지키는지 본다. 사실 검사보다 먼저 한다."""
    kinds = {"object": dict, "array": list, "string": str}
    if "enum" in schema:
        return [] if value in schema["enum"] else [f"{where}: {schema['enum']} 중 하나여야 한다"]
    if not isinstance(value, kinds[schema["type"]]):
        return [f"{where}: {schema['type']} 형식이어야 한다"]
    problems = []
    if schema["type"] == "object":
        for key in schema["required"]:
            problems += (check_shape(value[key], schema["properties"][key], f"{where}.{key}") if key in value
                         else [f"{where}.{key}: 빠졌다"])
    elif schema["type"] == "array":
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            problems.append(f"{where}: 개수가 맞지 않다")
        for i, item in enumerate(value, 1):
            problems += check_shape(item, schema["items"], f"{where}[{i}]")
    return problems


def brief(guide, context, evidence, schema):
    """작성 기준, 제출 형식, 근거를 에이전트가 읽을 글 하나로 묶는다."""
    lines = "\n".join(f"[{e['id']}] ({e['date']}) {e['text']}" for e in evidence)
    return (f"{(REFERENCES / guide).read_text()}\n{context}\n\n## 제출 형식 (JSON Schema)\n"
            f"{json.dumps(schema, ensure_ascii=False)}\n\n## 근거\n{lines}\n\n## 근거 끝\n")


def real_titles(warnings):
    """SNS 대시보드가 모은 영상 가운데 구독자보다 훨씬 많이 본 영상의 원제목. 대시보드 제목은 요약이라 쓰지 않는다."""
    try:
        items = json.loads(SNS_ITEMS.read_text())["items"]
    except (OSError, ValueError) as error:
        warnings.append(f"실제 제목을 읽지 못함: {type(error).__name__}")
        return []
    wanted = [i for i in items if i["platform"] == "youtube" and i.get("video_id") and i["triage_status"] not in ("패스", "제외")
              and (i["triage_status"] == "채택" or (i.get("outlier_ratio") or 0) >= 10)]

    def title(item):
        url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(
            "https://www.youtube.com/watch?v=" + item["video_id"], safe="")
        try:
            with urllib.request.urlopen(url, timeout=10) as response:
                text = squash(json.load(response)["title"])
        except (OSError, ValueError, KeyError):
            return None
        ratio = f"조회수가 구독자의 {item['outlier_ratio']:.0f}배" if item.get("outlier_ratio") else "배율 모름"
        return text, f"{ratio}{', 사용자가 채택' if item['triage_status'] == '채택' else ''}"

    with ThreadPoolExecutor(8) as pool:
        found = [t for t in pool.map(title, sorted(wanted, key=lambda i: -(i.get("outlier_ratio") or 0))[:25]) if t]
    if not found:
        warnings.append("실제 제목을 가져오지 못함")
    return found


def anchor_hooks(feedback, titles):
    """심사지에 섞을 기준 문구: 사용자가 좋다고 한 최근 3개와 실제로 잘된 한국어 제목 3개."""
    liked = [cells[2].strip() for cells in (line.split("|") for line in feedback.splitlines())
             if len(cells) >= 3 and cells[1].strip() == "좋음"]
    short = [squash(re.split(r"[|ㅣ#(\[]", title)[0]) for title, _ in titles]
    return list(dict.fromkeys(liked[-3:] + [t for t in short if 12 <= len(t) <= HOOK_LIMIT and re.search("[가-힣]", t)][:3]))


def hook_material(warnings):
    """문구를 쓸 때 볼 자료(사용자 의견, 실제 제목, 사용자가 모은 문형)와 심사 기준 문구."""
    path = STATE / "hook-feedback.md"
    feedback = path.read_text().strip() if path.exists() else ""
    titles = real_titles(warnings)
    try:
        patterns = git(WORKSPACE / "knowledge-lab", "show", f"origin/HEAD:{HOOK_PATTERNS}")
        patterns = re.sub(r"(?m)^## ", "### ", patterns[patterns.index("## 좋은 사례 패턴"):])
    except (subprocess.SubprocessError, ValueError) as error:
        warnings.append(f"문형 모음을 읽지 못함: {type(error).__name__}")
        patterns = "없음"
    text = ("## 사용자가 남긴 의견\n" + (feedback or "없음") + "\n\n## 실제로 잘된 제목\n"
            + ("\n".join(f"- {title} ({note})" for title, note in titles) or "없음")
            + "\n\n## 사용자가 모은 문형\n" + patterns.strip())
    return text, anchor_hooks(feedback, titles)


def day_name(day, start):
    return next((WEEKDAYS[i] for i in range(7) if (start + timedelta(days=i)).strftime("%m-%d") == day), "")


def render(week, start, record):
    e, index = html.escape, {x["id"]: x for x in record["evidence"]}

    def sources(ids):
        rows = "".join(f"<li>{e(i)} · {e(index[i]['date'])} · {e(index[i]['text'])}</li>" for i in ids if i in index)
        return f"<details><summary>근거 {len(ids)}개</summary><ul>{rows}</ul></details>"

    out = []
    for i, t in enumerate(record["topics"], 1):
        out.append(f"<section><p class=note>{i} · {NAMES[t['brand']]} · {e(t['topic'])}</p><h2>{e(t['hook'])}</h2>"
                   f"<p class=note>근거: {e(t['evidence'])}</p></section>")
    for number, ep in sorted(record["episodes"].items()):
        out.append(f"<hr><section><p class=note>{number}번 대본 · {NAMES[ep['brand']]}</p><h2>{e(ep['title'])}</h2>"
                   f"<p class=note>{e(ep['viewer'])}</p>")
        for s in ep["scenes"]:
            quote = f"<blockquote>{e(s['quote'])}</blockquote>" if s["quote"].strip() else ""
            out.append(f"<article><h3>{day_name(s['date'], start)}요일</h3><p>{e(s['narration'])}</p>{quote}"
                       f"<p class=note>화면: {e(s['screen'])}</p>{sources(s['ids'])}</article>")
        out.append(f"<article><h3>결말</h3><p>{e(ep['ending']['text'])}</p>{sources(ep['ending']['ids'])}</article>"
                   f"<article><h3>다음 주 내기</h3><p>{e(ep['next_bet'])}</p></article>")
        if ep["to_confirm"]:
            out.append("<h3>발행 전 확인</h3><ul>" + "".join(f"<li>{e(x)}</li>" for x in ep["to_confirm"]) + "</ul>")
        out.append("</section>")
    foot = "".join(f"<li>{e(w)}</li>" for w in record["warnings"])
    return f"""<!DOCTYPE html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width">
<meta name=robots content=noindex><title>{week} 주제 후보</title><style>
:root{{color-scheme:light dark}}body{{max-width:38rem;margin:auto;padding:1.5rem 1.1rem 4rem;font:17px/1.7 Pretendard,system-ui,sans-serif;word-break:keep-all;overflow-wrap:anywhere}}
h1{{font-size:1rem;font-weight:500}}h2{{font-size:1.5rem;line-height:1.35;margin:.2rem 0 .5rem}}h3{{font-size:1rem;margin:1.6rem 0 .2rem}}
section{{margin:2.6rem 0}}p{{margin:.3rem 0}}.note,details,footer{{opacity:.72;font-size:.9rem}}
blockquote{{margin:.7rem 0;padding-left:.9rem;border-left:2px solid}}summary{{cursor:pointer;padding:.5rem 0}}.alert{{font-weight:700}}</style>
<h1>{week} · {start:%m.%d}~{start + timedelta(days=6):%m.%d} · 비공개 주제 후보</h1>{''.join(out)}
<footer>콘텐츠 조회수·좋아요는 자동 수집 경로가 없어 포함하지 않았어요.<ul>{foot}</ul></footer><script>document.documentElement.dataset.height=document.documentElement.scrollHeight</script></html>"""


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
    episodes = json.loads(past[-1].read_text())["episodes"].values() if past else []
    return "\n".join(f"- {NAMES[e['brand']]}: {e['next_bet']}" for e in episodes) or "- 없음"


def save(week, start, now, record):
    page = render(week, start, record)
    folder = WORKSPACE / "outputs/managed" / str(now.date()) / f"local-weekly-episode-{week}"
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(record, ensure_ascii=False, indent=1)
    (folder / "episode.html").write_text(page)
    (folder / "episode.json").write_text(text)
    rows = "".join(f"{i}. [{NAMES[t['brand']]}] {t['topic']}\n   - 후킹: {t['hook']}\n   - 근거: {t['evidence']}\n"
                   for i, t in enumerate(record["topics"], 1))
    picked = ", ".join(sorted(record["episodes"])) or "없음"
    (folder / "summary.md").write_text(
        f"# {week} 주제 후보\n\n관측: {now:%Y-%m-%d %H:%M} KST\n\n{rows}\n대본을 만든 후보: {picked}\n"
        f"사실 검사: 통과\n다음 행동: 후보 선택(미발행)\n")
    (folder / ".managed-output.json").write_text(json.dumps(
        {"task_id": folder.name, "date": str(now.date()), "observed_at": now.astimezone().isoformat(timespec="seconds"),
         "period": f"{start}..{start + timedelta(days=6)}", "status": "draft-private",
         "files": ["summary.md", "episode.html", "episode.json"]}, ensure_ascii=False))
    publish_local(week, page)
    (STATE / f"{week}.json").write_text(text)


def make_png(week, start, record, target):
    """후보 화면 전체를 한 장으로 찍는다. 대본은 넣지 않는다. WSL에서 Windows Chrome을 쓴다."""
    def windows(path):
        return run(["wslpath", "-w", str(path)]).strip()

    temp = run(["/mnt/c/Windows/System32/cmd.exe", "/c", "echo %TEMP%"], cwd="/mnt/c", stdin=subprocess.DEVNULL).strip()
    windows_temp = run(["wslpath", "-u", temp]).strip()
    with tempfile.TemporaryDirectory(dir=windows_temp, ignore_cleanup_errors=True) as folder:
        page, shot = Path(folder) / "topics.html", Path(folder) / "topics.png"
        page.write_text(render(week, start, {**record, "episodes": {}}))
        base = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                f"--user-data-dir={windows(folder)}\\profile"]
        url = "file:///" + windows(page).replace("\\", "/")
        dom = run([*base, "--window-size=680,600", "--dump-dom", url], timeout=60, stdin=subprocess.DEVNULL)
        height = int(re.search(r'data-height="(\d+)"', dom)[1])
        run([*base, f"--window-size=680,{height}", "--force-device-scale-factor=2",
             f"--screenshot={windows(folder)}\\topics.png", url], timeout=60, stdin=subprocess.DEVNULL)
        if not shot.is_file() or not shot.stat().st_size:
            raise ValueError("이미지가 비어 있음")
        shutil.copyfile(shot, target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "contest", "review", "submit"],
                        help="prepare: 자료를 묶는다. contest: 문구를 검사해 심사지를 만든다. review: 심사 결과를 보여준다. submit: 검사하거나 심사 결과로 골라 저장한다")
    parser.add_argument("--week", help="예: 2026-W51. 생략하면 지난주")
    parser.add_argument("--pick", type=int, metavar="번호", help="후보 대신 고른 후보의 대본을 다룬다")
    parser.add_argument("--force", action="store_true", help="대본이 있는 주의 후보도 바꾼다. 그 주의 대본은 비운다")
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
    extra_private[:] = [w.strip() for w in PRIVATE_WORDS.read_text().splitlines() if w.strip()]
    done, collected = STATE / f"{week}.json", STATE / f"{week}.evidence.json"
    record = json.loads(done.read_text()) if done.exists() else {"topics": [], "episodes": {}}
    if args.pick is not None and not 1 <= args.pick <= len(record["topics"]):
        parser.error("없는 후보 번호")
    if args.pick is not None and args.action in ("contest", "review"):
        parser.error("대본은 심사하지 않는다")
    if args.pick is None and record["episodes"] and not args.force:
        parser.error("이미 대본이 있는 주. 후보를 바꾸려면 --force")
    name = f"{week}.pick-{args.pick}" if args.pick is not None else f"{week}.topics"
    material, draft = STATE / f"{name}.md", STATE / f"{name}.draft.json"
    ballot, entered, votes = (STATE / f"{week}.contest.{kind}" for kind in ("md", "json", "votes.json"))

    if args.action == "prepare":
        if args.pick is not None:
            text = brief("episode.md", "## 고른 주제\n" + json.dumps(record["topics"][args.pick - 1], ensure_ascii=False),
                         record["evidence"], EPISODE)
        else:
            warnings = []
            evidence = collect(start, warnings)
            material_text, anchors = hook_material(warnings)
            text = brief("topics.md", f"## 지난 화의 질문\n{previous_bets(week)}\n\n{material_text}", evidence, TOPICS)
            collected.write_text(json.dumps(
                {"evidence": evidence, "warnings": warnings, "anchors": anchors}, ensure_ascii=False))
            for old in (ballot, entered, votes):
                old.unlink(missing_ok=True)
        material.write_text(text)
        draft.unlink(missing_ok=True)
        print(f"자료: {material} ({len(text.splitlines())}줄, 마지막 줄은 '## 근거 끝')\n초안 저장 위치: {draft}")
        return

    source = json.loads(collected.read_text()) if args.pick is None else record
    judged = args.pick is None and args.action in ("review", "submit")
    contest = json.loads(entered.read_text()) if args.pick is None and entered.exists() else {"round": 0}
    if judged and contest["round"] < (1 if args.action == "review" else ROUNDS):
        parser.error(f"contest를 먼저 실행한다(지금까지 {contest['round']}차). 저장은 {ROUNDS}차 심사 뒤에 한다")
    try:
        result = json.loads((votes if judged else draft).read_text())
    except (OSError, ValueError) as error:
        sys.exit(f"저장하지 않음. JSON을 읽지 못함: {error}")
    if judged:
        topics, anchors = contest["topics"], contest["anchors"]
        problems = check_votes(result, sum(len(t["drafts"]) for t in topics) + len(anchors))
    else:
        schema, check = (TOPICS, check_topics) if args.pick is None else (EPISODE, check_episode)
        problems = check_shape(result, schema) or check(result, source["evidence"])
    if args.action == "contest" and contest["round"] and not votes.exists():
        problems.append(f"{contest['round']}차 심사 결과를 먼저 저장한다")
    if problems:
        sys.exit("저장하지 않음. 고칠 문제:\n- " + "\n- ".join(problems))
    if args.action == "contest":
        anchors, turn = source.get("anchors", []), contest["round"] + 1
        entered.write_text(json.dumps({"round": turn, "topics": result["topics"], "anchors": anchors}, ensure_ascii=False))
        votes.unlink(missing_ok=True)
        rows = "\n".join(f"{n}. {d['hook']}" for n, (_, d) in enumerate(shuffled(result["topics"], anchors, week), 1))
        ballot.write_text(f"{(REFERENCES / 'reader.md').read_text()}\n## 문구\n{rows}\n")
        print(f"{turn}차 심사지: {ballot}\n독자 {READERS}명의 결과를 JSON 목록으로 저장할 위치: {votes}")
    elif args.action == "review":
        for score, i, d, unclear in standings(topics, anchors, result, week):
            print(f"{score}점 | {'기준 문구' if i is None else f'주제 {i + 1}'} | {d['shape']} | {d['hook']}"
                  + (f" | 뜻을 모른 독자 {unclear}명" if unclear else ""))
    elif judged:
        chosen = choose(topics, anchors, result, week)
        if not chosen:
            sys.exit("저장하지 않음. 독자가 고른 문구가 없다")
        record = {"topics": chosen, "evidence": source["evidence"], "warnings": source["warnings"], "episodes": {}}
        image = STATE / f"{week}.png"
        make_png(week, start, record, image)
        save(week, start, now, record)
        print(f"{start:%m.%d}~{start + timedelta(days=6):%m.%d} 주제 후보 {len(chosen)}개가 나왔어요.\nMEDIA:{image}")
    else:
        record["episodes"][str(args.pick)] = {**result, "brand": record["topics"][args.pick - 1]["brand"]}
        save(week, start, now, record)
        print(f"저장: {WWW / week}.html")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # 명령에 계정 정보가 들어갈 수 있어 실행 파일 이름만 남긴다.
        print(type(error).__name__, error.cmd[:1] if isinstance(error, subprocess.SubprocessError) else error, file=sys.stderr)
        sys.exit(1)
