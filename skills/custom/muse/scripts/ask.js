// ask.sh가 A = { mode, q, wait }를 앞에 붙여 ego-browser에서 실행한다.
const NAME = "muse ask";
const BOX = 'textarea[placeholder="메시지 보내기"]';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const exists = (await listTaskSpaces()).some((s) => s.name === NAME);
if (A.mode === "close") {
  if (exists) await (await useTaskSpace(NAME)).finish({ keep: [] });
  console.log("MUSE_STATUS=closed");
} else {
  const task = exists ? await useTaskSpace(NAME) : await createTaskSpace(NAME);
  const page = task.page("p1");
  const read = () => page.evaluate((q) => {
    const log = document.querySelector("[role=log]");
    const text = log?.innerText || "";
    const at = text.replace(/\s+/g, " ").lastIndexOf(q);
    const flat = text.replace(/\s+/g, " ");
    const busy = [...document.querySelectorAll("button")].map((b) => b.getAttribute("aria-label") || "").filter((l) => /중지|중단|stop/i.test(l));
    // 줄바꿈을 살린 답: 질문 뒤 글자 수를 공백을 뺀 기준으로 맞춘다.
    let answer = "";
    if (at >= 0) {
      let left = flat.slice(0, at + q.length).replace(/ /g, "").length, i = 0;
      while (left > 0 && i < text.length) { if (!/\s/.test(text[i])) left--; i++; }
      answer = text.slice(i).trim();
    }
    const links = [...(log?.querySelectorAll("a[href]") || [])].map((a) => `${a.innerText.trim().slice(0, 80)} ${a.href}`);
    return { sent: at >= 0, answer, busy, links };
  }, A.q);
  if (!exists || !/muse\.ai/.test(await page.evaluate(() => location.href))) await page.goto("https://muse.ai/");
  let ready = false;
  for (let i = 0; i < 15 && !ready; i++) { ready = await page.evaluate((s) => !!document.querySelector(s), BOX); if (!ready) await sleep(1000); }
  if (!ready) {
    console.log("입력창이 없습니다. 로그인이 풀렸거나 화면이 바뀌었습니다.");
    console.log((await page.snapshot()).slice(0, 1500));
    console.log("MUSE_STATUS=login");
  } else {
    if (A.mode === "ask") {
      await page.fill(BOX, A.q);
      await page.press(BOX, "Enter");
    }
    let last = "", still = 0, r = await read();
    const end = Date.now() + A.wait * 1000;
    while (Date.now() < end) {
      await sleep(2000);
      r = await read();
      still = r.answer && r.answer === last && !r.busy.length ? still + 1 : 0;
      last = r.answer;
      if (still >= 6) break;
    }
    console.log(r.answer || "(아직 답 없음)");
    const shown = r.links.filter((l) => r.answer.includes(l.split(" http")[0]));
    if (shown.length) console.log("\n링크\n" + [...new Set(shown)].join("\n"));
    console.log(`busy=${JSON.stringify(r.busy)}`);
    console.log("MUSE_STATUS=" + (!r.sent ? "unsent" : still >= 6 ? "done" : "pending"));
  }
}
