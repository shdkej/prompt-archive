"""Markdown report + short messenger summary. Code-only rendering (no LLM)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

SIGNAL_KO = {"pain_point": "불편·고통", "feature_gap": "기능 공백",
             "pricing_complaint": "가격 불만", "workaround": "임시방편"}


def _md(s: str | None) -> str:
    return (s or "").replace("\n", " ").replace("|", "\\|").strip()


def _pct(x: float | None) -> str:
    return "-" if x is None else f"{x:.0%}"


def _item(v: dict) -> list[str]:
    src = v["source"].replace(" ", "_")
    persona = v.get("target_persona") or "-"
    if v.get("persona_basis") == "inferred" and v.get("target_persona"):
        persona += " (추정)"
    meta = [SIGNAL_KO.get(v["signal_type"], v["signal_type"]), f"WTP {v['wtp_level']}",
            f"대상 {persona}"]
    if v.get("current_workaround"):
        meta.append(f"현재 대응 {_md(v['current_workaround'])}")
    tail = [f"[{v['source']}]({v['url']})"]
    if v.get("created_at"):
        tail.append(str(v["created_at"])[:10])
    if v.get("score") is not None:
        tail.append(f"점수 {v['score']}")
    if v.get("fidelity") != "full":
        tail.append(f"원문 {v['fidelity']}")
    if v.get("audit_sample"):
        tail.append("감사 샘플(필터 미통과)")
    if v.get("flags"):
        tail.append("플래그 " + ",".join(v["flags"]))
    return [
        f"- [ ] keep — {_md(v['summary_ko'])} <!-- sid:{v['source_id']} src:{src} -->",
        f"  > {_md(v['exact_quote'])}",
        f"  - 문맥: {_md(v.get('quote_context'))}",
        f"  - {' · '.join(meta)}",
        f"  - {' · '.join(tail)}",
    ]


def render_report(c: dict) -> str:
    k, v = c["counts"], c["verify"]
    L = [f"# Market Radar {c['week']} — {c['cluster']}", ""]
    L.append(f"**상태: {c['status']}**" + (" — " + "; ".join(c["reasons"]) if c["reasons"] else ""))
    L += ["", "## 파이프라인 상태", "",
          "| 단계 | 건수 |", "| --- | ---: |",
          f"| 수집 | {k['raw']} |",
          f"| 과거 중복 제외 | {k['duplicate']} |",
          f"| 신규 | {k['fresh']} |",
          f"| 규칙 필터 통과 | {k['filter'].get('pass', 0)} |",
          f"| 에이전트 추출 투입 (감사 샘플 {k['filter'].get('audit_sample', 0)} 포함) | {k['agent_items']} |",
          f"| 검증 통과 | {v['verified']} |",
          f"| 무관 판정 | {v['irrelevant']} |",
          f"| DLQ 격리 | {v['dlq']} |",
          f"| 검증 실패율 | {_pct(c['fail_rate'])} |", ""]
    drops = {x: k["filter"].get(x, 0) for x in ("short", "noise", "no_signal", "deleted", "over_cap")}
    L.append("필터 탈락: " + ", ".join(f"{a} {b}" for a, b in drops.items())
             + f" · 수집 상한 초과 {k.get('over_raw_cap', 0)}"
             + f" · YouTube 할당량 {c['youtube_quota_units']}유닛"
             + f" · 통과 신호 언어 비중 ko {c['lang_share']['ko']:.0%} / en {c['lang_share']['en']:.0%}")
    L += ["", "| 소스 | 수집 | 오류 |", "| --- | ---: | --- |"]
    for src in sorted(set(c["per_source_raw"]) | set(c["errors"])):
        errs = c["errors"].get(src, [])
        L.append(f"| {src} | {c['per_source_raw'].get(src, 0)} | {_md('; '.join(errs)[:300]) or '-'} |")
    if c["feedback"]:
        L += ["", "지난주 keep 피드백: " + ", ".join(
            f"{s} {f['keep']}/{f['shown']}" for s, f in sorted(c["feedback"].items()))]

    ver = c["verified"]
    L += ["", "> 인용(>)은 원문 그대로이며 코드가 원문 포함 여부를 확인했습니다. 요약·대상·현재 대응은 AI 해석입니다.",
          "> 유용한 항목은 `[ ]`를 `[x]`로 바꾸면 다음 주 리포트에 소스별 keep 비율로 집계됩니다.", ""]
    sections = [
        ("1. 지불 의사 명시 (WTP explicit)", [x for x in ver if x["wtp_level"] == "explicit"]),
        ("2. 임시방편으로 버티는 신호", [x for x in ver if x["wtp_level"] != "explicit"
                                    and (x["signal_type"] == "workaround" or x.get("current_workaround"))]),
    ]
    used = {x["source_id"] for _, xs in sections for x in xs}
    rest = [x for x in ver if x["source_id"] not in used]
    for name, xs in sections:
        L += [f"## {name} ({len(xs)})", ""]
        for x in xs:
            L += _item(x)
        L.append("")
    L += [f"## 3. 기타 신호 ({len(rest)})", ""]
    for st in SIGNAL_KO:
        xs = [x for x in rest if x["signal_type"] == st]
        if xs:
            L += [f"### {SIGNAL_KO[st]} ({len(xs)})", ""]
            for x in xs:
                L += _item(x)
            L.append("")

    L += ["## 4. 테마 (이번 주 등장)", "",
          "근거 강도는 언급 수가 아니라 서로 다른 작성자 수·소스 종류·등장 주 수로 봅니다. ★ = 2주 이상 또는 작성자 3명 이상.", "",
          "| 테마 | 등장 주 | 작성자 | 소스 종류 | 언급 |", "| --- | ---: | ---: | ---: | ---: |"]
    for t in c["themes"]:
        star = "★ " if t["weeks"] >= 2 or t["authors"] >= 3 else ""
        L.append(f"| {star}{_md(t['label_ko'])} `{t['theme_key']}` | {t['weeks']} | {t['authors']} | "
                 f"{t['source_types']} | {t['mentions']} |")
    L.append("")

    L += [f"## 5. 경쟁사 페이지 변경 ({len(c['page_diffs'])})", "",
          "원문 diff를 코드가 그대로 옮겼습니다. 첫 수집 주는 기준선만 저장합니다.", ""]
    for d in c["page_diffs"]:
        L += [f"### {d['url']}", "", "추가:", ""]
        L += [f"- {_md(x)}" for x in d["meta"]["added"][:15]] or ["- 없음"]
        L += ["", "삭제:", ""]
        L += [f"- {_md(x)}" for x in d["meta"]["removed"][:15]] or ["- 없음"]
        L.append("")

    vids = c["videos"]
    if vids:
        min_views = c.get("hook_min_views", 10000)
        pool = [x for x in vids if x["views"] >= min_views]
        top = sorted(pool, key=lambda x: (x["outlier_ratio"] or 0, x["views"]), reverse=True)[:5]
        L += ["## 6. YouTube 후킹 레퍼런스 (조회수/구독자 상위 5)", "",
              f"조회 {min_views:,}회 이상 영상 {len(pool)}/{len(vids)}개 중 순위입니다. 제목과 초반 자막은 원문 그대로입니다.", ""]
        for x in top:
            head = x["transcript_head"] or f"(자막 미확보: {x['transcript_error']}) 설명: {_md(x['description'][:200])}"
            L += [f"- [{_md(x['title'])}]({x['url']}) — {x['channel']} · 조회 {x['views']:,} · "
                  f"구독 {x['subscribers']:,} · 비율 {x['outlier_ratio']} · 검색어 `{x['query']}`",
                  f"  > {_md(head)[:600]}"]
        g = c["gaps"]
        L += ["", f"## 7. YouTube 내용 공백 (검증 {len(g['verified'])} · 자막 없어 미판정 {len(g['unverifiable'])})", "",
              "댓글 2개 이상이 묻는 키워드가 해당 검색어 영상의 자막·제목·설명에 0회 등장할 때만 통과합니다.", ""]
        for gp in g["verified"] + g["unverifiable"]:
            tag = "" if gp in g["verified"] else " (미판정: 자막 없음)"
            L.append(f"- **{_md(gp['topic_keyword'])}**{tag} — {_md(gp.get('note_ko'))} · 검색어 `{gp['query']}` · "
                     f"자막 {gp['transcript_coverage']}")
            for cm in gp["comments"][:3]:
                L.append(f"  > {_md(cm['text'])[:200]} ([댓글]({cm['url']}), 좋아요 {cm['likes']})")
        rejected = Counter(r for gp in g["failed"] for r in gp.get("reasons") or [])
        if rejected:
            L.append("기각: " + ", ".join(f"{r} {n}" for r, n in rejected.most_common()))
        L.append("")

    a = c["audit"]
    L += ["## 8. 필터 누락 추정", ""]
    if a["sampled"]:
        L.append(f"규칙 필터 탈락분에서 무작위 {a['sampled']}건을 추출에 넣었고 {a['relevant']}건이 관련 신호로 검증됐습니다"
                 f" ({a['relevant'] / a['sampled']:.0%}). 높으면 `include_signal_regex`에 표현을 추가할 때입니다.")
    else:
        L.append("감사 샘플 없음.")
    L.append("")

    reasons = Counter(r for d in c["dlq"] if d.get("stage") != "gap" for r in (d.get("reasons") or []))
    L += ["## 9. DLQ 사유", ""]
    L += [f"- {r}: {n}" for r, n in reasons.most_common()] or ["- 없음"]
    L += ["", f"_생성 {c['generated_at']} · market-radar_", ""]
    return "\n".join(L)


def render_summary(c: dict, report_path: Path) -> str:
    k, v = c["counts"], c["verify"]
    ver = c["verified"]
    wtp = sum(1 for x in ver if x["wtp_level"] == "explicit")
    wk = sum(1 for x in ver if x["signal_type"] == "workaround" or x.get("current_workaround"))
    rep = sum(1 for t in c["themes"] if t["weeks"] >= 2 or t["authors"] >= 3)
    lines = [
        f"[market-radar {c['week']} {c['cluster']}] {c['status']}",
        f"수집 {k['raw']} → 신규 {k['fresh']} → 필터 {k['filter'].get('pass', 0)} → 검증 통과 {v['verified']}"
        f" (DLQ {v['dlq']}, 실패율 {_pct(c['fail_rate'])})",
        f"WTP 명시 {wtp} · 임시방편 {wk} · 반복 테마 {rep} · 경쟁사 변경 {len(c['page_diffs'])}"
        f" · 리포트 {report_path}",
    ]
    if c["reasons"]:
        lines.append("점검: " + "; ".join(c["reasons"])[:300])
    return "\n".join(lines) + "\n"
