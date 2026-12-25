#!/usr/bin/env python3
"""태스크별 프롬프트·이미지 레퍼런스 저장·조회·점검 도구."""
import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

TASK_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SECRET_RE = {
    "sk-": r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}",
    "ghp_": r"ghp_[A-Za-z0-9]{20,}",
    "github_pat_": r"github_pat_[A-Za-z0-9_]{20,}",
    "lin_api_": r"lin_api_[A-Za-z0-9]{16,}",
    "xox*-": r"xox[a-z]-[A-Za-z0-9-]{10,}",
    "AKIA": r"AKIA[0-9A-Z]{16}",
    "개인키": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "이메일": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}",
}
NOTES_PREFIX = "shdkej.github.io:"
ARCHIVE_PREFIX = "prompt-archive:"


def secrets_in(data):
    text = data.decode("utf-8", "replace")
    return [name for name, pattern in SECRET_RE.items() if re.search(pattern, text)]


def image_file(root, rel):
    """루트 안에 있는 이미지 파일 경로. 없거나 루트 밖이면 None."""
    path = (root / rel).resolve()
    if Path(rel).is_absolute() or not path.is_relative_to(root.resolve()):
        return None
    return path if path.is_file() else None


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse(data):
    """(머리글 (키, 값) 목록, 본문 바이트)."""
    end = data.find(b"\n---\n", 3)
    if not data.startswith(b"---\n") or end < 0:
        raise ValueError("머리글(---)이 없습니다")
    fields = []
    for line in data[4:end].decode("utf-8").split("\n"):
        key, sep, value = line.partition(": ")
        if not sep:
            raise ValueError(f"머리글 줄을 읽을 수 없습니다: {line}")
        fields.append((key, value))
    return fields, data[end + 5:]


# 검사와 열기 사이에 경로가 링크로 바뀌어도 따라가지 않도록, 지원하는 OS에서는
# prompts 폴더를 한 번 열어 그 핸들 기준으로 파일을 다룬다.
SAFE_OPEN = os.open in os.supports_dir_fd and os.listdir in os.supports_fd and hasattr(os, "O_NOFOLLOW")


def open_folder(root):
    return os.open(root / "prompts", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)


def open_task(root, name, flags):
    """prompts 안의 파일 핸들. 심볼릭 링크면 OSError."""
    if SAFE_OPEN:
        folder = open_folder(root)
        try:
            return os.open(name, flags | os.O_NOFOLLOW, 0o644, dir_fd=folder)
        finally:
            os.close(folder)
    path = root / "prompts" / name
    if path.is_symlink() or path.parent.is_symlink():
        raise OSError("심볼릭 링크")
    return os.open(path, flags | getattr(os, "O_BINARY", 0), 0o644)


def read_task(root, name):
    with os.fdopen(open_task(root, name, os.O_RDONLY), "rb") as handle:
        return handle.read()


def entries(root):
    """prompts 안의 태스크 파일 이름."""
    try:
        if SAFE_OPEN:
            folder = open_folder(root)
            try:
                names = os.listdir(folder)
            finally:
                os.close(folder)
        else:
            names = os.listdir(root / "prompts")
    except FileNotFoundError:
        return []
    return sorted(n for n in names if n.endswith(".md") and n != "README.md")


def add(args):
    if not TASK_RE.fullmatch(args.task):
        return f"task 이름은 소문자·숫자·하이픈만 씁니다: {args.task}"
    head = [("task", args.task), ("title", args.title)]
    head += [(k, v) for k, v in (("source", args.source), ("source_rev", args.source_rev)) if v]
    for rel in args.image:
        path = image_file(args.root, rel)
        if path is None:
            return f"저장소 안에 이미지가 없습니다: {rel}"
        head.append(("image", f"{rel} sha256={sha256(path)}"))
    if not args.title.strip() or any("\n" in v or "\r" in v for _, v in head):
        return "title은 비울 수 없고, 머리글 값에는 줄바꿈을 넣을 수 없습니다"
    body = Path(args.prompt_file).read_bytes()
    if not body.strip():
        return "본문이 비어 있습니다"
    header = "".join(f"{k}: {v}\n" for k, v in head)
    data = b"---\n" + header.encode("utf-8") + b"---\n" + body
    found = secrets_in(data)
    if found:
        return f"비밀값으로 보이는 문자열이 있어 저장하지 않습니다: {', '.join(found)}"
    name = f"{args.task}.md"
    (args.root / "prompts").mkdir(exist_ok=True)
    try:
        with os.fdopen(open_task(args.root, name, os.O_WRONLY | os.O_CREAT | os.O_EXCL), "wb") as handle:
            handle.write(data)
    except FileExistsError:
        return f"이미 있는 task입니다: {args.task}"
    except OSError as error:
        return f"저장할 수 없습니다(심볼릭 링크는 거부합니다): {error}"
    print(args.root / "prompts" / name)


def get(args):
    if not TASK_RE.fullmatch(args.task):
        return f"없는 task입니다: {args.task}"
    try:
        data = read_task(args.root, f"{args.task}.md")
    except OSError:
        return f"없는 task입니다: {args.task}"
    sys.stdout.buffer.write(parse(data)[1])


def list_tasks(args):
    try:
        names = entries(args.root)
    except OSError as error:
        return f"prompts 폴더를 읽을 수 없습니다: {error}"
    for name in names:
        try:
            data = read_task(args.root, name)
        except OSError:
            continue
        fields = dict(parse(data)[0])
        print(f"{fields.get('task', name[:-3])}\t{fields.get('title', '')}")


def source_error(args, fields, body):
    """원문 대조 결과. 노트 저장소가 없어 건너뛰면 False, 통과는 None, 실패는 문장."""
    source, rev = fields["source"], fields.get("source_rev", "")
    if source.startswith(NOTES_PREFIX):
        if args.notes_repo is None:
            return False
        repo, rel = args.notes_repo, source[len(NOTES_PREFIX):]
    elif source.startswith(ARCHIVE_PREFIX):
        repo, rel = args.root, source[len(ARCHIVE_PREFIX):]
    else:
        return f"알 수 없는 source 형식입니다: {source}"
    if not re.fullmatch(r"[0-9a-f]{7,40}", rev):
        return "source_rev가 없거나 커밋 해시가 아닙니다"
    shown = subprocess.run(["git", "-C", str(repo), "show", f"{rev}:{rel}"], capture_output=True)
    if shown.returncode != 0:
        return f"원문을 읽지 못했습니다: {rev}:{rel}"
    if body.strip() not in shown.stdout:
        return "본문이 원문에 없습니다"


def check(args):
    errors, seen, skipped = [], {}, 0
    try:
        names = entries(args.root)
    except OSError as error:
        return f"prompts 폴더를 읽을 수 없습니다: {error}"
    for name in names:
        try:
            data = read_task(args.root, name)
        except OSError:
            errors.append(f"{name}: 심볼릭 링크이거나 읽을 수 없는 파일입니다")
            continue
        try:
            pairs, body = parse(data)
        except ValueError as error:
            errors.append(f"{name}: {error}")
            continue
        fields, stem = dict(pairs), name[:-3]
        found = [f"비밀값 패턴: {name}" for name in secrets_in(data)]
        if not fields.get("title"):
            found.append("title이 없습니다")
        if fields.get("task") != stem or not TASK_RE.fullmatch(stem):
            found.append("task가 없거나 파일명과 다릅니다")
        if not body.strip():
            found.append("본문이 비어 있습니다")
        elif body.strip() in seen:
            found.append(f"본문이 {seen[body.strip()]}와 같습니다")
        else:
            seen[body.strip()] = name
        for key, value in pairs:
            if key != "image":
                continue
            rel, _, digest = value.rpartition(" sha256=")
            image = image_file(args.root, rel) if rel else None
            if image is None:
                found.append(f"이미지가 없습니다: {value}")
            elif sha256(image) != digest:
                found.append(f"이미지 sha256이 다릅니다: {rel}")
        if fields.get("source"):
            result = source_error(args, fields, body)
            if result is False:
                skipped += 1
            elif result:
                found.append(result)
        errors += [f"{name}: {message}" for message in found]
    for message in errors:
        print(message)
    print(f"점검 {len(names)}건, 오류 {len(errors)}건, 원문 점검 건너뜀 {skipped}건")
    return 1 if errors else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("add", help="프롬프트 저장")
    p.add_argument("--task", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--prompt-file", required=True)
    p.add_argument("--source")
    p.add_argument("--source-rev")
    p.add_argument("--image", action="append", default=[], help="루트 기준 경로")
    p.set_defaults(run=add)
    p = sub.add_parser("get", help="본문만 그대로 출력")
    p.add_argument("task")
    p.set_defaults(run=get)
    sub.add_parser("list", help="task와 제목 목록").set_defaults(run=list_tasks)
    p = sub.add_parser("check", help="형식·이미지·비밀값·원문 점검")
    p.add_argument("--notes-repo", type=Path)
    p.set_defaults(run=check)
    args = parser.parse_args(argv)
    return args.run(args) or 0


if __name__ == "__main__":
    result = main()
    if isinstance(result, str):
        print(result, file=sys.stderr)
        result = 1
    sys.exit(result)
