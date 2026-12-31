---
name: gemini-watermark-remover
description: Google Flow(나노바나나)와 Gemini 생성 이미지의 우하단 가시적 ✦ 워터마크를 역알파 블렌딩과 2px 경계 보간으로 자동 제거한다. 제미나이·Flow 이미지 워터마크 제거, 폴더 일괄 정리, 전후 1:1 비교 시트 생성을 요청할 때 사용한다. SynthID·C2PA 비가시 워터마크는 제거하지 않는다.
---

# Gemini Watermark Remover

Google Flow(Nano Banana) 및 Gemini 웹 생성 이미지의 **가시적 ✦ 워터마크**를 원본 질감 손실 없이 로컬에서 일괄 제거하는 스킬입니다.

## 적용 범위와 한계

- **지원 대상:** Google Flow(`flow`), 최신 Gemini 웹 소형 마크(`compact`), 중기 인셋 마크(`inset`), 구형 코너 마크(`classic`) 이미지(`PNG`, `JPG`, `WebP`).
- **보존 원칙:** 기본값은 원본을 덮어쓰지 않고 `<폴더>-cleaned/` 또는 `<파일명>-cleaned.<확장자>`에 저장합니다. 사용자가 명시적으로 덮어쓰기를 요청한 경우에만 `--in-place`를 씁니다.
- **제거되지 않는 것:** 구글의 비가시 워터마크 **SynthID**와 **C2PA 메타데이터**는 그대로 남습니다.
- **정확도 조건:** 제미나이·Flow에서 바로 저장한 원본 파일에서 가장 깔끔합니다. 메신저·SNS 재압축이나 크롭을 거친 이미지는 잔상이 남을 수 있어 `--x`, `--y`, `--size`, `--alpha` 수동 조정이 필요합니다.

## 프리셋 기준

| 프리셋 | 대상 | 2048×2048 기준 좌표·크기 | 기본 경계 보간 |
| --- | --- | --- | --- |
| `auto` (기본) | 자동 감지 | 4종 후보 중 NCC 최고점 자동 선택 (`< 0.35`면 건너뜀) | 선택 프리셋 따름 |
| `flow` | Google Flow / Nano Banana | `x=1638.4, y=1638.4, size=135.5, alpha=0.295, gamma=0.65` (단변 비례) | `2px` 링 |
| `compact` | 최신 Gemini 웹 작은 마크 | `size=short/32, margin=short/16, alpha=0.30` | `1px` 링 |
| `inset` | 중기 Gemini 인셋 마크 | `size=96/48, margin=64/32, offset=-128, alpha=0.30` | `0` |
| `classic` | 구형 Gemini 코너 마크 | `size=96/48, margin=64/32, alpha=0.502` | `0` |

## 실행 절차

스크립트 경로는 이 `SKILL.md`와 같은 폴더의 `scripts/remove_watermark.py`입니다. Pillow(`PIL`)와 NumPy가 필요합니다.

1. **단일 이미지 또는 폴더 일괄 제거 (비교 시트 동시 생성 권장):**

```bash
python3 <SKILL_DIR>/scripts/remove_watermark.py \
  /path/to/images \
  --out /path/to/images-cleaned \
  --compare /path/to/images-cleaned/_compare_before_after.png
```

2. **Flow 전용으로 강제 실행(배경 대비가 매우 낮아 `auto`에서 건너뛸 때):**

```bash
python3 <SKILL_DIR>/scripts/remove_watermark.py \
  /path/to/images \
  --preset flow \
  --out /path/to/images-cleaned
```

3. **자동화 파이프라인용 JSON 출력:**

```bash
python3 <SKILL_DIR>/scripts/remove_watermark.py /path/to/images --json
```

4. **완료 전 육안 검증:**
   - `--compare`로 생성된 1:1 확대 비교 시트를 열어 워터마크 위치가 맞는지, `1px` 외곽선이나 배경 뭉개짐이 없는지 직접 확인합니다.
   - 구글이 워터마크 위치·크기를 바꾼 경우 `--x`, `--y`, `--size`, `--alpha`, `--gamma`, `--seam-ring` 옵션으로 보정해 재검증합니다.
   - 결과를 보고할 때 처리 건수, 선택 프리셋, 출력 경로, 남은 한계(SynthID 유지 여부)를 함께 알립니다.

## 출처

역알파 블렌딩 수식과 기준 알파맵(`assets/bg_48.png`, `assets/bg_96.png`)은 MIT 공개 프로젝트 `allenk/GeminiWatermarkTool` 및 `dearabhin/gemini-watermark-remover`에서 차용했고, Flow 비례 좌표·감마 정렬·2px 경계 링 보간을 이 스킬에 맞게 보정했습니다(`NOTICE.txt` 참조).
