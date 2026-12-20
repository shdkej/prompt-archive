"""CLI: python -m market_radar <collect|verify|report|status> [options]

Run from the skill folder (or set PYTHONPATH to it). Runtime data goes to --home
(default $MARKET_RADAR_HOME or ~/workspace/market-radar-data), never into the skill repo.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
from pathlib import Path

import yaml

from .common import Paths, iso_week, load_env_file
from .pipeline import batch_dir, collect, load_manifest, previous_week_report, report, verify


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="market_radar")
    ap.add_argument("command", choices=["collect", "verify", "report", "status"])
    ap.add_argument("--config", default=os.environ.get("MARKET_RADAR_CONFIG"),
                    help="targets.yaml (default: <home>/config/targets.yaml)")
    ap.add_argument("--home", default=os.environ.get("MARKET_RADAR_HOME", "~/workspace/market-radar-data"))
    ap.add_argument("--cluster", default="solo_agent")
    ap.add_argument("--week", default=None, help="ISO week like 2026-W51 (default: current UTC week)")
    ap.add_argument("--env-file", default=os.environ.get("MARKET_RADAR_ENV_FILE", "~/.env"))
    ap.add_argument("--force", action="store_true",
                    help="re-collect a week that already has a manifest (deletes its batch outputs)")
    a = ap.parse_args(argv)

    load_env_file(a.env_file)
    paths = Paths(a.home, a.week or iso_week())
    cfg_path = Path(a.config).expanduser() if a.config else paths.home / "config" / "targets.yaml"
    if not cfg_path.exists():
        print(f"config not found: {cfg_path} (copy targets.example.yaml there)", file=sys.stderr)
        return 2
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    # one run at a time per home: overlapping cron sessions must not interleave stages
    lock = open(paths.home / ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print(f"another market_radar run holds {paths.home / '.lock'}", file=sys.stderr)
        return 4
    return _run(a, cfg, paths)


def _run(a, cfg: dict, paths: Paths) -> int:
    if a.command == "collect":
        mp = batch_dir(paths) / "manifest.json"
        if mp.exists() and not a.force:
            stage = json.loads(mp.read_text())["stage"]
            hint = ("already reported" if stage == "reported" else
                    f"in progress (stage {stage}): run verify/report, or --force to discard agent outputs")
            print(f"{paths.week} {hint}", file=sys.stderr)
            return 3
        if a.cluster not in cfg.get("clusters", {}):
            print(f"cluster not in config: {a.cluster}", file=sys.stderr)
            return 2
        m = collect(cfg, paths, a.cluster)
        bd = batch_dir(paths)
        todo = [str(bd / f"{b}.input.json") for b in m["batches"]]
        if m["gap_task"]:
            todo.append(str(bd / "yt_gaps.input.json"))
        print(json.dumps({"week": paths.week, "counts": m["counts"], "errors": m["errors"],
                          "agent_tasks": todo}, ensure_ascii=False, indent=2))
        return 0
    if a.command == "verify":
        m = verify(cfg, paths)
        out = {"week": paths.week, "stage": m["stage"], "verify": m["verify"]}
        if m["stage"] == "retry_pending":
            out["agent_tasks"] = [str(batch_dir(paths) / "retry_01.input.json")]
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 10 if m["stage"] == "retry_pending" else 0
    if a.command == "report":
        r = report(cfg, paths, previous_week_report(paths))
        print(r["summary"], end="")
        if not r["png"]:  # stderr: the cron reply stays summary-only, the agent still sees why
            print(f"[market-radar] PNG not produced: {r['png_detail']}", file=sys.stderr)
        elif r["png_detail"] != "ok":
            print(f"[market-radar] PNG may be clipped (fit={r['png_detail']}); mention it when uploading",
                  file=sys.stderr)
        return 0
    m = load_manifest(paths)
    print(json.dumps({k: m.get(k) for k in ("week", "stage", "status", "counts", "verify", "errors")},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
