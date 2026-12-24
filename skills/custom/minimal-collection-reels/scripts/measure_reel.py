#!/usr/bin/env python3
"""릴스 완성본에서 영상 체크리스트의 수치를 잰다.

사용: measure_reel.py <영상.mp4> <cuts.json>
cuts.json: [{"sec": 2.5, "text": "제목·방백·자막"}, ...]  엔딩 컷에는 "end": true
ffmpeg는 환경 변수 FFMPEG, PATH, ~/.hermes/tools 순서로 찾는다.
"""
import array, glob, json, os, re, shutil, subprocess, sys

W, H, FPS = 108, 192, 10


def ffmpeg():
    found = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    found = found or next(iter(glob.glob(os.path.expanduser("~/.hermes/tools/ffmpeg*/bin/ffmpeg"))), None)
    return found or sys.exit("ffmpeg를 찾지 못했습니다. FFMPEG 환경 변수로 경로를 지정하세요.")


def raw(args):
    return subprocess.run([ffmpeg(), "-v", "error", *args], check=True, capture_output=True).stdout


def main(video, cuts_path):
    cuts = json.load(open(cuts_path, encoding="utf-8"))
    data = raw(["-i", video, "-vf", f"fps={FPS},scale={W}:{H},format=gray", "-f", "rawvideo", "-"])
    size = W * H
    frames = [data[i:i + size] for i in range(0, len(data) - size + 1, size)]
    # 제목·자막 틀을 뺀 가운데 그림 영역만 본다
    lo, hi = int(H * .30) * W, int(H * .66) * W
    mid = [f[lo:hi] for f in frames]
    motion = [0] + [sum(abs(a - b) for a, b in zip(p, q)) / len(q) for p, q in zip(mid, mid[1:])]
    # 이웃 픽셀과 밝기가 크게 다른 비율 = 화면 밀도
    dense = [100 * sum(abs(a - b) > 24 for a, b in zip(f, f[1:])) / len(f) for f in mid]
    try:
        pcm = array.array("h", raw(["-i", video, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"]))
    except subprocess.CalledProcessError:
        pcm = array.array("h")
    quiet = []
    for i in range(0, len(pcm), 800):
        quiet.append(max(map(abs, pcm[i:i + 800])) < 184)  # -45dB, 0.1초 단위

    rows, t = [], 0.0
    for c in cuts:
        a, b = round(t * FPS), round((t + c["sec"]) * FPS)
        # 컷이 바뀌는 순간의 차이는 움직임으로 세지 않는다
        m, d, q = motion[a + 2:b - 1] or [0], dense[a + 2:b - 1] or [0], quiet[a:b]
        chars = len(re.sub(r"\s", "", c["text"]))
        rows.append(dict(sec=c["sec"], chars=chars, cps=chars / c["sec"], motion=sum(m) / len(m),
                         dense=sum(d) / len(d), quiet=len(q) and 100 * sum(q) / len(q), end=c.get("end")))
        t += c["sec"]
    print("컷  초    글자  글자/초  움직임  밀도%  무음%")
    for i, r in enumerate(rows, 1):
        print(f"{i:<3} {r['sec']:<5.1f} {r['chars']:<5} {r['cps']:<7.1f} {r['motion']:<7.2f} {r['dense']:<6.1f} {r['quiet']:.0f}{'  (엔딩)' if r['end'] else ''}")
    body = [r for r in rows if not r["end"]]
    ratio = lambda k: max(r[k] for r in body) / max(min(r[k] for r in body), .01)
    print(f"\n영상 길이 {len(frames) / FPS:.1f}초, 컷 합계 {t:.1f}초")
    print(f"컷 길이 최대/최소 {ratio('sec'):.2f}배 · 움직임 최대/최소 {ratio('motion'):.1f}배 · 밀도 최대/최소 {ratio('dense'):.1f}배")
    print(f"본문 글자/초 최대 {max(r['cps'] for r in body):.1f} · 컷당 글자 최대 {max(r['chars'] for r in body)}")
    run = best = 0
    for q in quiet:
        run = run + 1 if q else 0
        best = max(best, run)
    print(f"가장 긴 무음 {best / 10:.1f}초" if quiet else "오디오 없음")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
