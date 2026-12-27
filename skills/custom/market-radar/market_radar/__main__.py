"""CLI: python -m market_radar <collect|verify|report|status|phrases prepare|phrases verify> [options]

Run from the skill folder (or set PYTHONPATH to it). Runtime data goes to --home
(default $MARKET_RADAR_HOME or ~/workspace/market-radar-data), never into the skill repo.
Every command runs each cluster in the config in turn (or only --cluster NAME); each cluster
has its own data under <home>/clusters/<name>/.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
from pathlib import Path

import yaml

from . import phrases
from .common import Paths, iso_week, load_env_file, migrate_flat_layout
from .pipeline import batch_dir, collect, load_manifest, previous_week_report, report, verify


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="market_radar")
    ap.add_argument("command", choices=["collect", "verify", "report", "status", "phrases"])
    ap.add_argument("action", nargs="?", choices=["prepare", "verify"], help="for phrases only")
    ap.add_argument("--config", default=os.environ.get("MARKET_RADAR_CONFIG"),
                    help="targets.yaml (default: <home>/config/targets.yaml)")
    ap.add_argument("--home", default=os.environ.get("MARKET_RADAR_HOME", "~/workspace/market-radar-data"))
    ap.add_argument("--cluster", default="all", help="cluster name in the config, or all (default)")
    ap.add_argument("--week", default=None, help="ISO week like 2026-W51 (default: current UTC week)")
    ap.add_argument("--env-file", default=os.environ.get("MARKET_RADAR_ENV_FILE", "~/.env"))
    ap.add_argument("--force", action="store_true",
                    help="re-collect a week that already has a manifest (deletes its batch outputs)")
    a = ap.parse_args(argv)
    if (a.command == "phrases") != (a.action is not None):
        ap.error("phrases needs prepare|verify; other commands take no action")

    load_env_file(a.env_file)
    home = Path(a.home).expanduser().resolve()
    home.mkdir(parents=True, exist_ok=True)
    cfg_path = Path(a.config).expanduser() if a.config else home / "config" / "targets.yaml"
    if not cfg_path.exists():
        print(f"config not found: {cfg_path} (copy targets.example.yaml there)", file=sys.stderr)
        return 2
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    names = list(cfg.get("clusters", {}))
    if a.cluster != "all":
        if a.cluster not in names:
            print(f"cluster not in config: {a.cluster}", file=sys.stderr)
            return 2
        names = [a.cluster]

    # one run at a time per home: overlapping cron sessions must not interleave stages
    lock = open(home / ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"another market_radar run holds {home / '.lock'}", file=sys.stderr)
        return 4
    moved = migrate_flat_layout(home)
    if moved:
        print(f"moved the old single-cluster data under clusters/{moved}/", file=sys.stderr)
    week = a.week or iso_week()
    return _run(a, cfg, [Paths(home, week, n) for n in names])


def _run(a, cfg: dict, all_paths: list[Paths]) -> int:
    if a.command == "phrases":
        out, code = [], 0
        for paths in all_paths:
            if not paths.week_file("raw").exists():
                out.append({"cluster": paths.cluster, "skipped": "not collected"})
                code = code or phrases.EXIT_SHORT
                continue
            if a.action == "prepare":
                out.append({"cluster": paths.cluster, **phrases.prepare(paths)})
                continue
            result, rc = phrases.verify(paths)
            out.append({"cluster": paths.cluster, **result})
            code = code or rc
        print(json.dumps({"week": all_paths[0].week, "clusters": out}, ensure_ascii=False, indent=2))
        return code
    if a.command == "collect":
        out, todo, refused = [], [], 0
        for paths in all_paths:
            mp = batch_dir(paths) / "manifest.json"
            if mp.exists() and not a.force:
                stage = json.loads(mp.read_text())["stage"]
                hint = ("already reported" if stage == "reported" else
                        f"in progress (stage {stage}): run verify/report, or --force to discard agent outputs")
                print(f"{paths.cluster} {paths.week} {hint}", file=sys.stderr)
                out.append({"cluster": paths.cluster, "skipped": hint})
                refused += 1
                continue
            m = collect(cfg, paths, paths.cluster)
            bd = batch_dir(paths)
            tasks = [str(bd / f"{b}.input.json") for b in m["batches"]]
            if m["gap_task"]:
                tasks.append(str(bd / "yt_gaps.input.json"))
            todo += tasks
            out.append({"cluster": paths.cluster, "counts": m["counts"], "errors": m["errors"]})
        print(json.dumps({"week": all_paths[0].week, "clusters": out, "agent_tasks": todo},
                         ensure_ascii=False, indent=2))
        return 3 if refused == len(all_paths) else 0
    if a.command == "verify":
        out, todo = [], []
        for paths in all_paths:
            if not (batch_dir(paths) / "manifest.json").exists():
                out.append({"cluster": paths.cluster, "skipped": "not collected"})
                continue
            m = verify(cfg, paths)
            out.append({"cluster": paths.cluster, "stage": m["stage"], "verify": m["verify"]})
            if m["stage"] == "retry_pending":
                todo.append(str(batch_dir(paths) / "retry_01.input.json"))
        print(json.dumps({"week": all_paths[0].week, "clusters": out, "agent_tasks": todo},
                         ensure_ascii=False, indent=2))
        return 10 if todo else 0
    if a.command == "report":
        parts = []
        for paths in all_paths:
            if not (batch_dir(paths) / "manifest.json").exists():
                parts.append(f"[market-radar {paths.week} {paths.cluster}] not collected\n")
                continue
            r = report(cfg, paths, previous_week_report(paths))
            parts.append(r["summary"])
            tag = f"[market-radar {paths.cluster}]"
            if not r["png"]:  # stderr: the cron reply stays summary-only, the agent still sees why
                print(f"{tag} PNG not produced: {r['png_detail']}", file=sys.stderr)
            elif r["png_detail"] != "ok":
                print(f"{tag} PNG may be clipped (fit={r['png_detail']}); mention it when uploading",
                      file=sys.stderr)
            if not r["posts_pdf"]:
                print(f"{tag} posts PDF not produced: {r['posts_detail']}", file=sys.stderr)
        print("\n".join(parts), end="")
        return 0
    out = []
    for paths in all_paths:
        m = load_manifest(paths) if (batch_dir(paths) / "manifest.json").exists() else {}
        out.append({"cluster": paths.cluster,
                    **{k: m.get(k) for k in ("week", "stage", "status", "counts", "verify", "errors")}})
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
