"""Every post the agent judged, with its verdict as a label. Nothing is left out.

The one-page digest keeps only the strongest signals; this list lets the user read all
judged posts and decide. Verdicts sort and label the rows, they never filter them.
Code-only rendering (no LLM); a post without a valid verdict is shown as undecided.
"""

from __future__ import annotations

from .common import Paths, read_json, read_jsonl
from .report import ROLE_KO, is_demand
from .report_html import SIGNAL_KO, _cut, _e, _href

EXCERPT, EXCERPT_OFF = 300, 160  # posts judged irrelevant get a shorter excerpt, never dropped
WTP_KO = {"none": "없음", "implicit": "암시", "explicit": "명시"}
# (key, label, tone) in reading order
VERDICTS = [("solo", "관련 · 1인 가능", "go"), ("hard", "관련 · 1인 어려움", "hard"),
            ("supply", "관련 · 공급 글", "hard"), ("failed", "판정 실패", "warn"),
            ("irrelevant", "관련 없음", "off")]


def judged_posts(paths: Paths, batches: list[str]) -> list[dict]:
    """One row per post handed to the agent: {verdict, raw, signal, answer}."""
    raw = {x["source_id"]: x for x in read_jsonl(paths.week_file("filtered"))}
    signals = {x["source_id"]: x for x in read_jsonl(paths.week_file("verified"))}
    answers = {x["source_id"]: x for x in read_jsonl(paths.week_file("extracted"))}
    folder = paths.data / "batches" / paths.week
    ids = dict.fromkeys(x["source_id"] for b in batches
                        for x in read_json(folder / f"{b}.input.json", {}).get("items", []))
    rows = []
    for sid in ids:
        signal, answer = signals.get(sid), answers.get(sid)
        if signal:
            verdict = ("supply" if not is_demand(signal)
                       else "solo" if signal.get("buildable_by_solo") == "yes" else "hard")
        else:
            verdict = "irrelevant" if answer else "failed"
        rows.append({"verdict": verdict, "raw": raw.get(sid) or {"source_id": sid},
                     "signal": signal or {}, "answer": answer or {}})
    order = [key for key, _, _ in VERDICTS]
    return sorted(rows, key=lambda r: order.index(r["verdict"]))


def verdict_line(rows: list[dict]) -> str:
    counts = [(label, sum(r["verdict"] == key for r in rows)) for key, label, _ in VERDICTS]
    return " / ".join(f"{label} {n}" for label, n in counts if n)


def _post(n: int, r: dict) -> str:
    label, tone = next((lb, t) for key, lb, t in VERDICTS if key == r["verdict"])
    raw, s, a = r["raw"], r["signal"], r["answer"]
    href = _href(raw.get("url"))
    source = _e(raw.get("source", "출처 미상"))
    meta = [f'<a href="{href}">{source} 원문</a>' if href else source]
    if raw.get("created_at"):
        meta.append(_e(str(raw["created_at"])[:10]))
    role = s.get("author_role") or a.get("author_role")
    if role:
        meta.append(_e(ROLE_KO.get(role, "불명")))
    title = " ".join(str(raw.get("title") or "").split())
    text = " ".join(str(raw.get("text") or "").split())
    why = ""
    if s:
        bits = [s["summary_ko"], SIGNAL_KO.get(s["signal_type"], s["signal_type"]), f"지불 의사 {WTP_KO.get(s['wtp_level'], '-')}",
                f"1인 빌드: {s.get('solo_reason_ko') or '-'}"]
        why = " · ".join(bits)
    elif a.get("note_ko"):
        why = a["note_ko"]
    elif r["verdict"] == "failed":
        why = "에이전트 답이 없거나 검증을 통과하지 못했습니다. 원문을 직접 확인하세요."
    return (f'<article><p class="top"><b>{n}</b><span class="tag {tone}">{_e(label)}</span>'
            f'<span class="meta">{" · ".join(meta)}</span></p>'
            + (f'<h2>{_e(_cut(title, 140))}</h2>' if title else "")
            + (f'<p class="text">{_e(_cut(text, EXCERPT_OFF if r['verdict'] == 'irrelevant' else EXCERPT))}</p>' if text and text != title else "")
            + (f'<p class="why">AI 판정: {_e(why)}</p>' if why else "") + "</article>")


def render_posts(week: str, cluster: str, rows: list[dict]) -> str:
    body = "".join(_post(n, r) for n, r in enumerate(rows, 1)) or "<p>이번 주 판정한 글이 없습니다.</p>"
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>Market Radar {_e(week)} {_e(cluster)} 전체 글</title>
<style>
@page {{ size:A4 portrait; margin:9mm 9mm 8mm; }}
* {{ box-sizing:border-box; margin:0; padding:0; }}
body {{ font-family:'Pretendard Variable','Pretendard','Noto Sans KR','Noto Sans CJK KR',sans-serif; color:#000;
  line-height:1.38; font-size:7.8pt; overflow-wrap:anywhere; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
h1 {{ font-size:14pt; line-height:1.2; }}
.lead {{ color:#4a4a4a; margin:.8mm 0 2.5mm; }}
.list {{ columns:2; column-gap:6mm; column-rule:1px solid #e6e6e6; }}
article {{ border-top:1px solid #d9d9d9; padding:1.5mm 0 1.6mm; break-inside:avoid; }}
.top {{ display:flex; align-items:center; gap:1.4mm; }}
.tag {{ font-size:6.6pt; font-weight:700; line-height:1.3; padding:.1mm 1.4mm; border-radius:99px; border:1px solid currentColor; white-space:nowrap; }}
.go {{ color:#2d5a27; }} .hard {{ color:#000; }} .warn {{ color:#c44536; }} .off {{ color:#707070; }}
.meta {{ font-size:6.8pt; color:#707070; }}
h2 {{ font-size:8.4pt; line-height:1.35; margin-top:.5mm; }}
.text {{ margin-top:.2mm; }}
.why {{ font-size:7.3pt; color:#4a4a4a; margin-top:.5mm; padding-left:1.5mm; border-left:2px solid #d9d9d9; }}
a {{ color:inherit; }}
</style></head><body>
<h1>{_e(cluster)} · 판정한 글 전체 {len(rows)}건</h1>
<p class="lead">{_e(week)} · {_e(verdict_line(rows))}<br>판정은 표시일 뿐이며 뺀 글은 없습니다. 원문은 앞부분만 실었고, 출처를 누르면 전체 글이 열립니다.</p>
<div class="list">{body}</div>
</body></html>
"""
