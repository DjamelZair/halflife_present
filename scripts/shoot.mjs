// screenshots of the app straight to files I control, via CDP on the local Chrome.
// node 24 ships a global WebSocket, so this needs no packages at all.
// node shoot.mjs <url> <out.png> <dark|light> [width] [height]
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [url, out, theme = "dark", W = "390", H = "844"] = process.argv.slice(2);
const port = 9222 + Math.floor(Math.random() * 500);
const profile = mkdtempSync(join(tmpdir(), "shoot-"));

const chrome = spawn("/usr/bin/google-chrome", [
  "--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
  "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
  "--force-device-scale-factor=2", "about:blank",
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
await S("Runtime.enable");
await S("Emulation.setDeviceMetricsOverride",
  { width: +W, height: +H, deviceScaleFactor: 2, mobile: true });
// the theme is read out of localStorage by an inline script in index.html, before any
// of our js runs, so it has to be in place before the document exists
await S("Page.addScriptToEvaluateOnNewDocument", {
  source: `try { localStorage.setItem("halflife-theme", ${JSON.stringify(theme)}); } catch (e) {}`,
});

await S("Page.navigate", { url });
await sleep(5200);   // three.js builds its scene and the organ card draws itself

const { data } = await S("Page.captureScreenshot",
  { format: "png", captureBeyondViewport: true });
writeFileSync(out, Buffer.from(data, "base64"));
console.log(`${out}  ${theme}  ${(Buffer.from(data, "base64").length / 1024).toFixed(0)} KB`);

await send("Target.closeTarget", { targetId });
ws.close();
chrome.kill();
process.exit(0);
