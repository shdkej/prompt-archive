"""One-page A4 HTML digest of the weekly report. Code-only rendering (no LLM).

The full Markdown report stays the source of truth. This page keeps the few
things worth reading first: the week's judgement, the cross-week theme ranking,
demand signals a solo builder can act on, supply posts and competitor changes. Item counts are capped so the sheet
fits one A4 page; the inline script sets ``data-fit`` so a headless render can
verify it (``ok`` | ``overflow``).
"""

from __future__ import annotations

from html import escape

from .report import ROLE_KO, judgement, split_signals

SIGNAL_KO = {"pain_point": "불편·고통", "feature_gap": "기능 공백",
             "pricing_complaint": "가격 불만", "workaround": "임시방편"}
STATUS_TONE = {"OK": "ok", "DEGRADED": "warn"}

MAX_SIGNALS, MAX_CATS, MAX_SUPPLY, MAX_DIFFS, MAX_VIDEOS, MAX_GAPS = 5, 6, 4, 3, 3, 3


def _e(s) -> str:
    return escape(str(s if s is not None else ""), quote=True)


def _cut(s: str | None, n: int) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _href(url: str | None) -> str:
    u = (url or "").strip()
    return _e(u) if u.startswith(("https://", "http://")) else ""


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{x:.0%}"


def _signal(v: dict, cat_label: dict) -> str:
    href = _href(v.get("url"))
    src = _e(v["source"])
    link = f'<a href="{href}">{src}</a>' if href else src
    meta = [cat_label.get(v.get("theme_category"), "기타"),
            SIGNAL_KO.get(v["signal_type"], v["signal_type"]), f"WTP {v['wtp_level']}"]
    if v.get("target_persona"):
        meta.append("대상 " + _cut(v["target_persona"], 24) + (" (추정)" if v.get("persona_basis") == "inferred" else ""))
    return (f'<li><p class="sum">{_e(_cut(v["summary_ko"], 90))}</p>'
            f'<p class="quote">“{_e(_cut(v["exact_quote"], 110))}”</p>'
            f'<p class="meta">{_e(" · ".join(meta))} · {link}</p></li>')


def render_html(c: dict, report_path: str = "") -> str:
    k, v = c["counts"], c["verify"]
    cat_label = {r["key"]: r["label_ko"] for r in c["categories"]}
    fit, _unfit, supply = split_signals(c["verified"])
    tone = STATUS_TONE.get(c["status"], "warn")
    reasons = _cut("; ".join(c["reasons"]), 150)

    funnel = [("수집", k["raw"]), ("신규", k["fresh"]), ("에이전트 판정", k["agent_items"]),
              ("검증 통과", v["verified"]), ("1인 가능 수요", len(fit))]
    funnel_html = "".join(f'<div><b>{n}</b><span>{_e(t)}</span></div>' for t, n in funnel)
    judge = "".join(f"<li>{_e(_cut(x.replace('**', ''), 140))}</li>" for x in judgement(c))

    def block(title: str, items: list[str], empty: str, cls: str = "") -> str:
        body = f'<ul class="{cls}">{"".join(items)}</ul>' if items else f'<p class="empty">{_e(empty)}</p>'
        return f'<section><h2>{_e(title)}</h2>{body}</section>'

    s_fit = block(f"수요 신호 · 1인 빌드 가능 ({len(fit)})", [_signal(x, cat_label) for x in fit[:MAX_SIGNALS]],
                  "이번 주 해당 없음")
    s_sup = block(f"공급 동향 · 만드는 사람 글 ({len(supply)})",
                  [f'<li>{_e(_cut(x["summary_ko"], 60))} <span class="meta">{_e(ROLE_KO.get(x.get("author_role"), ""))}'
                   f' · {_e(x["source"])}</span></li>' for x in supply[:MAX_SUPPLY]], "이번 주 해당 없음", "plain")

    weeks = c["category_weeks"]
    rows = c["categories"][:MAX_CATS]
    th_rows = "".join(
        f'<tr><td>{"★ " if r["star"] else ""}{_e(_cut(r["label_ko"], 20))}</td><td>{r["demand_authors"]}</td>'
        f'<td>{r["weeks"]}</td><td>{r["wtp_explicit"]}</td><td>{r["solo_yes"]}</td><td>{r["supply"]}</td>'
        f'<td class="act">{_e(_cut(r["next_action"], 44))}</td></tr>' for r in rows)
    s_th = (f'<section><h2>테마 순위 · 최근 {len(weeks)}주 누적 ({_e(weeks[0])}~{_e(weeks[-1])})</h2>'
            + (f'<table><thead><tr><th>테마</th><th>실사용자</th><th>주</th><th>WTP</th><th>1인</th><th>공급</th>'
               f'<th>다음 행동</th></tr></thead><tbody>{th_rows}</tbody></table>'
               if th_rows else '<p class="empty">아직 테마 없음</p>')
            + '<p class="meta note">★ = 실사용자 3명 이상이면서 2주 이상 또는 소스 2종 이상. 만드는 사람·판매자 글은 공급으로 따로 셉니다.</p>'
            + '</section>')

    diffs = c["page_diffs"]
    d_items = "".join(
        f'<li>{_e(_cut(d["url"], 52))} <span class="meta">+{len(d["meta"]["added"])} / −{len(d["meta"]["removed"])}</span></li>'
        for d in diffs[:MAX_DIFFS])
    more = f'<p class="meta">외 {len(diffs) - MAX_DIFFS}건</p>' if len(diffs) > MAX_DIFFS else ""
    s_diff = (f'<section><h2>경쟁사 페이지 변경 ({len(diffs)})</h2>'
              + (f'<ul class="plain">{d_items}</ul>{more}' if diffs else '<p class="empty">변경 없음 (첫 주는 기준선만 저장)</p>')
              + '</section>')

    g = c["gaps"]
    if g["verified"]:
        gl = "".join(f'<li><b>{_e(_cut(gp["topic_keyword"], 24))}</b> '
                     f'<span class="meta">{_e(_cut(gp.get("note_ko"), 60))}</span></li>'
                     for gp in g["verified"][:MAX_GAPS])
        yt = f'<section><h2>YouTube 내용 공백 ({len(g["verified"])})</h2><ul class="plain">{gl}</ul></section>'
    else:
        yt = ""  # hooks and unverified gaps stay in the Markdown report

    errs = sorted(c["errors"])
    err_line = (f'소스 오류: {_e(", ".join(errs[:6]))}' if errs else "소스 오류 없음")
    footer = (f'{err_line} · 검증 실패율 {_pct(c["fail_rate"])} · 전체 리포트 {_e(report_path or "reports/" + c["week"] + ".md")}'
              f' · 인용은 원문 그대로, 요약·대상은 AI 해석 · 생성 {_e(c["generated_at"])}')

    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Market Radar {_e(c["week"])} — {_e(c["cluster"])}</title>
<style>
@page {{ size: A4 portrait; margin: 0; }}
:root {{ --canvas:#fff; --shade:#f2f2f2; --ink:#000; --ink2:#4a4a4a; --muted:#707070;
  --ok:#2d5a27; --warn:#c44536; --line:#d9d9d9; }}
* {{ box-sizing:border-box; margin:0; padding:0; }}
html,body {{ background:#e6e6e6; }}
body {{ font-family:'Pretendard Variable','Pretendard',-apple-system,BlinkMacSystemFont,system-ui,'Noto Sans KR',sans-serif;
  color:var(--ink); -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
.sheet {{ width:210mm; height:297mm; margin:0 auto; background:var(--canvas); padding:11mm 12mm 8mm;
  overflow:hidden; display:flex; flex-direction:column; gap:3.2mm; }}
@media print {{ html,body {{ background:#fff; }} .sheet {{ margin:0; }} }}
header {{ display:flex; justify-content:space-between; align-items:flex-end; gap:6mm; }}
header .kicker {{ font-size:9pt; color:var(--muted); letter-spacing:.04em; }}
header h1 {{ font-size:22pt; line-height:1.1; font-weight:800; letter-spacing:-.02em; }}
.status {{ font-size:9pt; font-weight:700; padding:1.2mm 3mm; border-radius:99px; border:1px solid currentColor; white-space:nowrap; }}
.status.ok {{ color:var(--ok); }} .status.warn {{ color:var(--warn); }}
.reason {{ font-size:8.5pt; color:var(--warn); margin-top:-1.5mm; }}
.funnel {{ display:grid; grid-template-columns:repeat(5,1fr); background:var(--shade); border-radius:3mm; padding:3mm 2mm; }}
.funnel div {{ text-align:center; }} .funnel b {{ display:block; font-size:16pt; font-weight:800; }}
.funnel span {{ font-size:8pt; color:var(--ink2); }}
.cols {{ display:grid; grid-template-columns:1.25fr 1fr; gap:5mm; flex:1; min-height:0; }}
.col {{ display:flex; flex-direction:column; gap:3.4mm; min-height:0; overflow:hidden; }}
h2 {{ font-size:10pt; font-weight:800; border-bottom:1.5px solid var(--ink); padding-bottom:.8mm; margin-bottom:1.6mm; }}
h2.sub {{ margin-top:2.4mm; border-bottom-color:var(--line); }}
ul {{ list-style:none; display:flex; flex-direction:column; gap:2mm; }}
ul.plain {{ gap:1.2mm; font-size:8.5pt; }}
li .sum {{ font-size:9.5pt; font-weight:700; line-height:1.3; }}
li .quote {{ font-size:8.5pt; color:var(--ink2); line-height:1.35; margin-top:.6mm; padding-left:2.2mm; border-left:2px solid var(--line); }}
.meta {{ font-size:7.8pt; color:var(--muted); }} li .meta {{ margin-top:.5mm; display:block; }}
ul.plain li .meta {{ display:inline; }}
.empty {{ font-size:8.5pt; color:var(--muted); }}
a {{ color:inherit; text-decoration:underline; text-decoration-color:var(--line); text-underline-offset:2px; }}
table {{ width:100%; border-collapse:collapse; font-size:8.5pt; }}
th {{ text-align:right; font-weight:600; color:var(--muted); font-size:7.8pt; padding-bottom:.8mm; }}
th:first-child,td:first-child {{ text-align:left; }}
td {{ text-align:right; padding:.9mm 0; border-top:1px solid var(--line); }}
.judge {{ font-size:9pt; line-height:1.4; gap:.8mm; padding-left:3mm; border-left:3px solid var(--ink); }}
td.act {{ text-align:left; padding-left:3mm; color:var(--ink2); }}
th:last-child {{ text-align:left; padding-left:3mm; }}
.note {{ margin-top:1mm; }}
footer {{ font-size:7.2pt; color:var(--muted); line-height:1.4; border-top:1px solid var(--line); padding-top:1.6mm; }}
</style></head>
<body><main class="sheet" id="sheet">
<header><div><div class="kicker">MARKET RADAR · 주간 시장 신호</div><h1>{_e(c["week"])} · {_e(c["cluster"])}</h1></div>
<div class="status {tone}">{_e(c["status"])}</div></header>
{f'<p class="reason">점검: {_e(reasons)}</p>' if reasons else ''}
<div class="funnel">{funnel_html}</div>
<ul class="judge">{judge}</ul>
{s_th}
<div class="cols">
<div class="col">{s_fit}</div>
<div class="col">{s_sup}{s_diff}{yt}</div>
</div>
<footer>{footer}</footer>
</main>
<script>
(function () {{
  var s = document.getElementById('sheet'), fit = 'ok';
  if (s.scrollHeight > s.clientHeight + 1) fit = 'overflow';
  document.querySelectorAll('.col').forEach(function (el) {{
    if (el.scrollHeight > el.clientHeight + 1) fit = 'overflow';
  }});
  document.documentElement.setAttribute('data-fit', fit);
}})();
</script></body></html>
"""
