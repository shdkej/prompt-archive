"""Publish physical line counts at each KST change date on the main branch."""

import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("planner", "developer", "marketer", "operator")
PATHS = [f".agent/workflows/{role}.md" for role in ROLES]
DOCUMENTS = ("LLM.md", "BRAND.md")
KST = timezone(timedelta(hours=9))


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def measure(blob):
    content = git("cat-file", "blob", blob)
    lines = content.count(b"\n") + int(bool(content) and not content.endswith(b"\n"))
    return lines, len(content.decode())


def history(paths):
    """Return {KST date: {path: (lines, characters)}} and the last change to any of the paths."""
    changes = git("log", "--first-parent", "--reverse", "--format=%H %ct", "HEAD", "--", *paths)
    snapshots = {}
    sizes = {}
    for revision in changes.decode().splitlines():
        sha, timestamp = revision.split()
        when = datetime.fromtimestamp(int(timestamp), KST)
        files = {}
        for entry in git("ls-tree", "-z", sha, "--", *paths).split(b"\0"):
            if not entry:
                continue
            meta, path = entry.split(b"\t", 1)
            blob = meta.split()[2].decode()
            if blob not in sizes:
                sizes[blob] = measure(blob)
            files[path.decode()] = sizes[blob]
        snapshots[when.date().isoformat()] = files
    if not snapshots:
        raise RuntimeError(f"No file history found: {', '.join(paths)}")
    return sorted(snapshots.items()), (when, sha)


def build():
    if git("rev-parse", "--is-shallow-repository").strip() == b"true":
        raise RuntimeError("Full main branch history is required.")
    workflows, workflow_change = history(PATHS)
    documents, document_change = history(DOCUMENTS)
    when, sha = max(workflow_change, document_change)
    missing = (None, None)
    return {
        "version": 1,
        "roles": ROLES,
        "sourceCommit": sha,
        "updatedAt": when.isoformat(),
        "snapshots": [
            {"date": day, "counts": [files.get(path, missing)[0] for path in PATHS]} for day, files in workflows
        ],
        # Separate from roles and snapshots, whose shape the Status page checks strictly.
        "documents": DOCUMENTS,
        "documentSnapshots": [
            {
                "date": day,
                "counts": [files.get(path, missing)[0] for path in DOCUMENTS],
                "chars": [files.get(path, missing)[1] for path in DOCUMENTS],
            }
            for day, files in documents
        ],
    }


if __name__ == "__main__":
    out = ROOT / "data" / "workflow-line-counts.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n")
