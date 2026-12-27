// SVG to PNG through the local Chrome, because ImageMagick cannot do it.
// ImageMagick's svg delegate is rsvg-convert, which is not installed here, so it silently falls
// back to its own MSVG renderer. That renderer ignores <mask> completely: the app mark rendered
// as a solid cross with no bowl in it and no error of any kind, which is the worst way for a
// build step to fail. Chrome renders the same SVG the browser will.
//
//   echo '[{"svg":"/abs/in.svg","out":"/abs/out.png","size":192}]' | node scripts/rasterise.mjs
//
// One Chrome for the whole list, because launching it is most of the cost.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const jobs = JSON.parse(readFileSync(0, "utf8"));
const port = 9222 + Math.floor(Math.random() * 500);
const profile = mkdtempSync(join(tmpdir(), "rasterise-"));

const chrome = spawn("/usr/bin/google-chrome", [
  "--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "about:blank",
], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function wsUrl() {
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${port}/json/version`);
      return (await r.json()).webSocketDebuggerUrl;
    } catch { await sleep(250); }
  }
  throw new Error("chrome never came up");
}

const ws = new WebSocket(await wsUrl());
await new Promise((r) => ws.addEventListener("open", r, { once: true }));

let id = 0;
const waiting = new Map();
ws.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m.result); waiting.delete(m.id); }
});
const send = (method, params = {}, sessionId) => new Promise((res) => {
  const n = ++id; waiting.set(n, res);
  ws.send(JSON.stringify({ id: n, method, params, ...(sessionId ? { sessionId } : {}) }));
});

const { targetId } = await send("Target.createTarget", { url: "about:blank" });
const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
const S = (m, p) => send(m, p, sessionId);
await S("Page.enable");

for (const { svg, out, size } of jobs) {
  // the svg goes in at exactly the pixel size we want, so Chrome rasterises the vector at that
  // size rather than drawing it once and resampling, which is what kept the thin snake crisp
  const page = `<!DOCTYPE html><html><head><meta charset="utf-8">`
    + `<style>html,body{margin:0;padding:0;background:transparent}`
    + `svg{display:block;width:${size}px;height:${size}px}</style></head><body>`
    + readFileSync(svg, "utf8") + `</body></html>`;
  await S("Emulation.setDeviceMetricsOverride",
    { width: size, height: size, deviceScaleFactor: 1, mobile: false });
  await S("Page.navigate",
    { url: "data:text/html;base64," + Buffer.from(page, "utf8").toString("base64") });
  await sleep(220);
  const { data } = await S("Page.captureScreenshot",
    { format: "png", clip: { x: 0, y: 0, width: size, height: size, scale: 1 },
      captureBeyondViewport: true });
  writeFileSync(out, Buffer.from(data, "base64"));
  console.log(`  ${out.split("/").pop().padEnd(26)} ${String(size).padStart(4)}px`);
}

await send("Target.closeTarget", { targetId });
ws.close();
chrome.kill();
process.exit(0);
