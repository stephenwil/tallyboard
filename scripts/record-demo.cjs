// Record the Tallyboard demo as a video (maintainer tool; the board itself has no JS deps).
//
//   ./examples/demo.sh --port 8798 --exit-after 10 &
//   PLAYWRIGHT_CORE=/path/to/node_modules/playwright-core CHROME=/path/to/chrome \
//     node scripts/record-demo.cjs 8798 /tmp/demo-video
//   ./scripts/make-demo-media.sh /tmp/demo-video   # -> assets/demo.mp4, assets/demo.gif
//
// Captions are overlaid on the page and driven by what the API reports, so they
// stay in sync with the simulation. Prints {"start": s, "end": s} offsets (seconds
// into the raw video) so the encoder can trim the idle lead-in.
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");

const port = process.argv[2] || "8798";
const outDir = process.argv[3] || "demo-video";
const base = `http://127.0.0.1:${port}/`;
const W = 1280, H = 900, ZOOM = 0.8;  // zoomed out so tiles and machines fit together
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function api(path) {
  const r = await fetch(base + path);
  return r.json();
}

(async () => {
  for (let i = 0; i < 100; i++) {
    try { await api("api/health"); break; } catch { await sleep(200); }
  }
  const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined });
  const ctx = await browser.newContext({
    viewport: { width: W, height: H }, colorScheme: "dark",
    recordVideo: { dir: outDir, size: { width: W, height: H } },
  });
  const t0 = Date.now();
  const at = () => (Date.now() - t0) / 1000;
  const page = await ctx.newPage();
  await page.goto(base);
  await page.addStyleTag({ content: `
    #cap { position: fixed; left: 668px; top: 86px; width: 465px; z-index: 99;
           background: rgba(10,12,16,.94); color: #f2f3f5; border: 1px solid #d97706;
           border-radius: 12px; padding: 14px 20px; font: 600 18px/1.4 ui-sans-serif, system-ui, sans-serif;
           box-shadow: 0 10px 40px rgba(0,0,0,.55); text-align: left;
           transition: opacity .35s; opacity: 0; }
    #cap code { font: 600 15px ui-monospace, Menlo, monospace; color: #fbbf24; }
    #endcard { position: fixed; inset: 0; z-index: 100; display: flex; flex-direction: column;
               align-items: center; justify-content: center; gap: 14px; background: rgba(9,11,15,.96);
               color: #f2f3f5; font: 600 22px ui-sans-serif, system-ui, sans-serif; opacity: 0; transition: opacity .5s; }
    #endcard h1 { font-size: 46px; margin: 0; letter-spacing: .3px; }
    #endcard .s { color: #9aa3b2; font-weight: 500; font-size: 20px; }
    #endcard code { font: 600 20px ui-monospace, Menlo, monospace; color: #fbbf24; background: #171a21;
                    border: 1px solid #2a2f3a; border-radius: 8px; padding: 8px 14px; }` });
  await page.evaluate((z) => {
    document.querySelector("main").style.zoom = z;
    const c = document.createElement("div"); c.id = "cap"; document.body.appendChild(c);
  }, ZOOM);
  const caption = async (html) => {
    await page.evaluate((h) => {
      const c = document.getElementById("cap");
      c.style.opacity = 0;
      setTimeout(() => { c.innerHTML = h; c.style.opacity = h ? 1 : 0; }, 350);
    }, html);
  };

  const marks = {};
  const shown = new Set();
  const once = async (key, html) => { if (!shown.has(key)) { shown.add(key); marks[key] = at(); await caption(html); } };
  let live = null, finishedAt = null;

  while (true) {
    await page.evaluate(() => typeof tick === "function" && tick()).catch(() => {});  // keep the page in step
    const d = await api("api/runs");
    const run = live ? d.runs.find((r) => r.id === live) : d.runs.find((r) => r.status === "running");
    if (run && !live) {
      live = run.id;
      marks.start = at() - 0.8;
      await page.evaluate((id) => { location.hash = id; }, live);
      await once("start", "An agent registers a repeatable job: <code>tally start --spec .tallyboard/turntables.json</code>");
    }
    if (run) {
      const det = await api("api/runs/" + live);
      const local = det.items.filter((i) => !i.host && i.status === "done").length;
      const h = (det.handoffs || [])[0];
      if (local >= 2 && at() - marks.start > 5)
        await once("files", "Blender stays silent. Each tile turns <b>done</b> when its PNG lands on disk.");
      if (h && h.status === "running" && shown.has("files") && at() - marks.files > 5)
        await once("handoff", "Handoff to <b>gpu-node</b>: it reports with <code>curl</code> / PowerShell over Tailscale and uploads its renders");
      if (shown.has("handoff") && at() - marks.handoff > 6)
        await once("machines", "The <b>Machines</b> strip shows what is running where, live");
      if (run.status !== "running" && !finishedAt) {
        finishedAt = at();
        await once("done", "Done. Attempt <b>#3</b> sits next to #1 and #2, so you can compare durations");
      }
    }
    if (finishedAt && at() - finishedAt > 5) break;
    if (at() > 120) throw new Error("demo did not finish in time");
    await sleep(900);
  }

  await caption("");
  await page.evaluate(() => {
    const e = document.createElement("div"); e.id = "endcard";
    e.innerHTML = `<h1>Tallyboard</h1>
      <div class="s">Live board for long-running agent jobs, file-watched builds &amp; cross-machine handoffs</div>
      <div class="s">Python stdlib only · no build step · one CLI, one server, one page</div>
      <code>git clone https://github.com/stephenwil/tallyboard &amp;&amp; cd tallyboard &amp;&amp; ./examples/demo.sh</code>`;
    document.body.appendChild(e);
    requestAnimationFrame(() => { e.style.opacity = 1; });
  });
  await sleep(3800);
  marks.end = at();
  const video = page.video();
  await ctx.close();
  await browser.close();
  console.log(JSON.stringify({ ...marks, video: await video.path() }));
})().catch((e) => { console.error(e); process.exit(1); });
