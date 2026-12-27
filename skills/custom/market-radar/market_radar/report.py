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


ROLE_KO = {"end_user": "실사용자", "builder": "만드는 사람", "vendor": "판매자", "unclear": "불명"}
DEMAND_ROLES = ("end_user", "unclear")


def is_demand(v: dict) -> bool:
    return v.get("author_role", "unclear") in DEMAND_ROLES


def split_signals(ver: list[dict]) -> tuple[list[dict], list[dict], list[dict]]:
    """(demand buildable by one person, demand not buildable, supply posts), strongest first."""
    rank = lambda x: (x["wtp_level"] == "explicit", x["signal_type"] == "workaround"
                      or bool(x.get("current_workaround")), x["wtp_level"] == "implicit")
    demand = sorted((x for x in ver if is_demand(x)), key=rank, reverse=True)
    fit = [x for x in demand if x.get("buildable_by_solo") == "yes"]
    unfit = [x for x in demand if x.get("buildable_by_solo") != "yes"]
    supply = [x for x in ver if not is_demand(x)]
    return fit, unfit, supply


def _item(v: dict, cat_label: dict) -> list[str]:
    src = v["source"].replace(" ", "_")
    persona = v.get("target_persona") or "-"
    if v.get("persona_basis") == "inferred" and v.get("target_persona"):
        persona += " (추정)"
    meta = [cat_label.get(v.get("theme_category"), "기타"),
            SIGNAL_KO.get(v["signal_type"], v["signal_type"]), f"WTP {v['wtp_level']}", f"대상 {persona}"]
    if v.get("current_workaround"):
        meta.append(f"현재 대응 {_md(v['current_workaround'])}")
    fit = [f"1인 {'가능' if v.get('buildable_by_solo') == 'yes' else '어려움'}: {_md(v.get('solo_reason_ko'))}",
           f"작성자 {ROLE_KO.get(v.get('author_role'), '불명')}"]
    tail = [f"[{v['source']}]({v['url']})"]
    if v.get("created_at"):
        tail.append(str(v["created_at"])[:10])
    if v.get("score") is not None:
        tail.append(f"점수 {v['score']}")
    if v.get("fidelity", "full") != "full":
        tail.append(f"원문 {v['fidelity']}")
    if v.get("sample") == "random":
        tail.append("무작위 표본")
    if v.get("flags"):
        tail.append("플래그 " + ",".join(v["flags"]))
    return [
        f"- [ ] keep — {_md(v['summary_ko'])} <!-- sid:{v['source_id']} src:{src} -->",
        f"  > {_md(v['exact_quote'])}",
        f"  - 문맥: {_md(v.get('quote_context'))}",
        f"  - {' · '.join(meta)}",
        f"  - {' · '.join(fit)}",
        f"  - {' · '.join(tail)}",
    ]


def judgement(c: dict) -> list[str]:
    """Three code-written lines on top of the report: what is strongest, what is new, what to drop."""
    rows = [r for r in c["categories"] if r["key"] != "other"]
    star = [r for r in rows if r["star"]]
    demand = [r for r in rows if r["demand_authors"]]
    out = []
    if star:
        r = star[0]
        out.append(f"가장 강한 테마: **{r['label_ko']}** — 실사용자 {r['demand_authors']}명, {r['weeks']}주, "
                   f"WTP 명시 {r['wtp_explicit']} → {r['next_action']}")
    elif demand:
        r = demand[0]
        out.append(f"아직 ★ 테마 없음. 가장 많은 수요: **{r['label_ko']}** (실사용자 {r['demand_authors']}명) → {r['next_action']}")
    else:
        out.append("분류된 수요 신호 없음. 표본 품질 절에서 소스별 관련 비율을 확인하세요.")
    new = [r["label_ko"] for r in rows if r["this_week"] and r["weeks"] == 1 and r["demand_authors"]]
    if new:
        out.append("이번 주 처음 나온 테마: " + ", ".join(new[:4]))
    roles = c["panel"]["roles"]
    total = sum(roles.values())
    supply = roles.get("builder", 0) + roles.get("vendor", 0)
    if total:
        out.append(f"에이전트가 본 {total}건 중 만드는 사람·판매자 글 {supply}건 ({supply / total:.0%}): 수요 집계에서 뺐습니다.")
    return out


def render_report(c: dict) -> str:
    k, v = c["counts"], c["verify"]
    cat_label = {r["key"]: r["label_ko"] for r in c["categories"]}
    cat_label.update(c.get("category_labels", {}))
    L = [f"# Market Radar {c['week']} — {c['cluster']}", ""]
    L.append(f"상태 **{c['status']}**" + (" — 점검: " + "; ".join(c["reasons"]) if c["reasons"] else ""))
    L += ["", "## 이번 주 판단", ""] + [f"- {x}" for x in judgement(c)]

    weeks = c["category_weeks"]
    L += ["", f"## 1. 테마 순위 (최근 {len(weeks)}주 누적: {weeks[0]}~{weeks[-1]})", "",
          f"수요는 실사용자 글만 셉니다. ★ = 서로 다른 실사용자 {3}명 이상이면서 2주 이상 또는 소스 2종 이상.", "",
          "| 테마 | 실사용자 | 주 | 소스 | WTP 명시 | 1인 가능 | 공급 글 | 이번 주 | 다음 행동 |",
          "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for r in c["categories"]:
        L.append(f"| {'★ ' if r['star'] else ''}{_md(r['label_ko'])} | {r['demand_authors']} | {r['weeks']} | "
                 f"{r['source_types']} | {r['wtp_explicit']} | {r['solo_yes']} | {r['supply']} | {r['this_week']} | "
                 f"{_md(r['next_action'])} |")
    if not c["categories"]:
        L.append("| 없음 | | | | | | | | |")

    ver = c["verified"]
    fit, unfit, supply = split_signals(ver)
    L += ["", "> 인용(>)은 원문 그대로이며 코드가 원문 포함 여부를 확인했습니다(사실 여부나 중요도는 확인하지 않습니다). "
          "요약·대상·분류·1인 가능 여부는 AI 해석입니다.",
          "> 유용한 항목은 `[ ]`를 `[x]`로 바꾸면 다음 주 리포트에 소스별 keep 비율로 집계됩니다.", "",
          f"## 2. 수요 신호 — 1인 빌드 가능 ({len(fit)})", "",
          "지불 의사 명시 → 임시방편 → 암묵적 지불 의사 순입니다.", ""]
    for x in fit:
        L += _item(x, cat_label)
    L += ["", f"## 3. 수요 신호 — 1인 빌드 어려움 ({len(unfit)})", ""]
    if unfit:
        L += ["<details><summary>펼치기</summary>", ""]
        for x in unfit:
            L += _item(x, cat_label)
        L += ["", "</details>"]
    L += ["", f"## 4. 공급 동향 — 만드는 사람·판매자 글 ({len(supply)})", "",
          "남들이 무엇을 만들고 있는지입니다. 수요 근거로 세지 않습니다.", ""]
    for x in supply:
        L.append(f"- {_md(x['summary_ko'])} · {cat_label.get(x.get('theme_category'), '기타')} · "
                 f"[{x['source']}]({x['url']}) <!-- sid:{x['source_id']} -->")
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

    pn = c["panel"]
    L += ["## 8. 표본 품질", ""]
    if pn["n"]:
        L.append(f"무작위 표본 {pn['n']}건 중 관련 신호 {pn['relevant']}건 ({pn['relevant'] / pn['n']:.0%}). "
                 f"그중 규칙 정규식에 걸린 것은 {pn['regex_caught']}건입니다"
                 + (f" (정규식 재현율 추정 {pn['regex_caught'] / pn['relevant']:.0%})." if pn["relevant"] else "."))
        L.append("표본이 작아 소스별 비율은 여러 주를 모아 봐야 합니다.")
        L += ["", "| 소스 | 표본 | 관련 | 실사용자 수요 |", "| --- | ---: | ---: | ---: |"]
        for src, st in sorted(pn["by_source"].items()):
            L.append(f"| {src} | {st['n']} | {st['relevant']} | {st['demand']} |")
    else:
        L.append("무작위 표본 없음.")
    L.append("")

    L += ["## 9. 파이프라인 상태", "",
          "| 단계 | 건수 |", "| --- | ---: |",
          f"| 수집 | {k['raw']} |",
          f"| 과거 중복 제외 | {k['duplicate']} |",
          f"| 신규 | {k['fresh']} |",
          f"| 규칙 정규식 일치 | {k['filter'].get('pass', 0)} |",
          f"| 에이전트 투입 (무작위 {k['filter'].get('selected_random', 0)} · 포럼 몫 "
          f"{k['filter'].get('selected_reserved', 0)} · 우선순위 {k['filter'].get('selected_ranked', 0)}) | {k['agent_items']} |",
          f"| 이번 주 미투입 (다음 실행에서 다시 후보) | {k['filter'].get('not_selected', 0)} |",
          f"| 검증 통과 | {v['verified']} |",
          f"| 무관 판정 | {v['irrelevant']} |",
          f"| DLQ 격리 | {v['dlq']} |",
          f"| 검증 실패율 | {_pct(c['fail_rate'])} |", ""]
    drops = {x: k["filter"].get(x, 0) for x in ("short", "noise", "deleted")}
    L.append("규칙 제외: " + ", ".join(f"{a} {b}" for a, b in drops.items())
             + f" · 표본 층 {k['filter'].get('strata', 0)}개"
             + f" · YouTube 할당량 {c['youtube_quota_units']}유닛"
             + f" · 통과 신호 언어 비중 ko {c['lang_share']['ko']:.0%} / en {c['lang_share']['en']:.0%}")
    L += ["", "| 소스 | 수집 | 오류 |", "| --- | ---: | --- |"]
    for src in sorted(set(c["per_source_raw"]) | set(c["errors"])):
        errs = c["errors"].get(src, [])
        L.append(f"| {src} | {c['per_source_raw'].get(src, 0)} | {_md('; '.join(errs)[:300]) or '-'} |")
    if c["feedback"]:
        L += ["", "지난주 keep 피드백: " + ", ".join(
            f"{s} {f['keep']}/{f['shown']}" for s, f in sorted(c["feedback"].items()))]

    reasons = Counter(r for d in c["dlq"] if d.get("stage") != "gap" for r in (d.get("reasons") or []))
    L += ["", "DLQ 사유: " + (", ".join(f"{r} {n}" for r, n in reasons.most_common()) or "없음")]
    L += ["", f"_생성 {c['generated_at']} · market-radar_", ""]
    return "\n".join(L)


def render_summary(c: dict, report_path: Path) -> str:
    k, v = c["counts"], c["verify"]
    ver = c["verified"]
    fit, _unfit, supply = split_signals(ver)
    wtp = sum(1 for x in fit if x["wtp_level"] == "explicit")
    rep = sum(1 for r in c["categories"] if r["star"])
    lines = [
        f"[market-radar {c['week']} {c['cluster']}] {c['status']}",
        f"수집 {k['raw']} → 신규 {k['fresh']} → 에이전트 {k['agent_items']} → 검증 통과 {v['verified']}"
        f" (DLQ {v['dlq']}, 실패율 {_pct(c['fail_rate'])})",
        f"1인 가능 수요 {len(fit)} (WTP 명시 {wtp}) · 공급 글 {len(supply)} · ★ 테마 {rep}"
        f" · 경쟁사 변경 {len(c['page_diffs'])}"
        f" · 리포트 {report_path}",
    ]
    top = judgement(c)[0].replace("**", "")
    lines.insert(1, top[:200])
    if c["reasons"]:
        lines.append("점검: " + "; ".join(c["reasons"])[:300])
    return "\n".join(lines) + "\n"
