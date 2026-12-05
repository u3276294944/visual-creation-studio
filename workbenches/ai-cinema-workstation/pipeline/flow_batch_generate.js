#!/usr/bin/env node
/**
 * Google Flow Browser-as-API Batch Generator (Chrome CDP :9333)
 * Generates consistent character anchors (refs/) and shot keyframes (keyframes/)
 * directly from a storyboard.json at full resolution (=s1600-rw).
 *
 * Usage:
 *   node pipeline/flow_batch_generate.js --project ./projects/my_short --cdp http://127.0.0.1:9333
 */
const fs = require("fs");
const path = require("path");
const { execSync } = require("child_process");

function loadPlaywright() {
  const candidates = [
    "playwright",
    path.resolve(__dirname, "..", "tools", "google-flow-mcp", "node_modules", "playwright"),
    path.join(process.env.HOME || "", ".local/share/ai-cinema-studio/google-flow-mcp/node_modules/playwright"),
    path.join(process.env.HOME || "", ".gemini/antigravity/scratch/google-flow-mcp/node_modules/playwright"),
    path.join(process.env.HOME || "", ".local/node/lib/node_modules/playwright"),
  ];
  for (const c of candidates) {
    try {
      return require(c);
    } catch (_) {}
  }
  throw new Error("Cannot locate playwright module. Run `install.sh` or `npm install playwright`.");
}

function parseArgs(argv) {
  const args = {
    project: "",
    cdp: "http://127.0.0.1:9333",
    timeoutSec: 90,
    minKb: 50,
    mode: "all",
    limit: 0,
    only: new Set(),
  };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === "--project" && argv[i + 1]) args.project = argv[++i];
    else if (argv[i] === "--cdp" && argv[i + 1]) args.cdp = argv[++i];
    else if (argv[i] === "--timeout" && argv[i + 1]) args.timeoutSec = Number(argv[++i]);
    else if (argv[i] === "--mode" && argv[i + 1]) args.mode = argv[++i];
    else if (argv[i] === "--limit" && argv[i + 1]) args.limit = Number(argv[++i]);
    else if (argv[i] === "--only" && argv[i + 1]) {
      for (const x of argv[++i].split(",")) {
        if (x.trim()) args.only.add(x.trim());
      }
    }
  }
  if (!args.project) {
    console.error("Usage: node flow_batch_generate.js --project <project_dir> [--mode all|refs|keyframes] [--limit N] [--only id1,id2] [--cdp http://127.0.0.1:9333]");
    process.exit(1);
  }
  args.project = path.resolve(args.project);
  return args;
}

function normShotKey(id) {
  const s = String(id);
  return /^shot_/i.test(s) ? s : `shot_${s.padStart(3, "0")}`;
}

function buildCharTasks(sb) {
  if (Array.isArray(sb.character_refs) && sb.character_refs.length > 0) {
    return sb.character_refs.map((ref) => ({
      id: String(ref.id),
      label: `Ref ${ref.id} (${ref.title})`,
      file: ref.file,
      prompt: ref.prompt,
    }));
  }
  const style = sb.global_style ? `${sb.global_style}. ` : "";
  return Object.entries(sb.characters || {}).map(([key, c]) => ({
    id: key,
    label: `Ref ${key} (${c.name || key})`,
    file: c.anchor || `anchors/${key}_anchor.png`,
    prompt: `${style}Character reference portrait sheet of ${c.name || key} (${c.age || ""} ${c.gender || ""}), clean studio character turnaround portrait, clear facial features, consistent outfit.`,
  }));
}

function normAsb(u) {
  return (u || "").replace(/=s\d+(-rw)?$/, "=s1600-rw");
}

function convertDownloadedImage(tmpWebp, outPath) {
  const isPng = outPath.toLowerCase().endsWith(".png");
  if (process.platform === "darwin") {
    try {
      if (isPng) {
        execSync(`sips -s format png "${tmpWebp}" --out "${outPath}" >/dev/null 2>&1`);
      } else {
        execSync(`sips -s format jpeg -s formatOptions 98 "${tmpWebp}" --out "${outPath}" >/dev/null 2>&1`);
      }
      return;
    } catch (_) {}
  }
  if (isPng) {
    execSync(`ffmpeg -y -loglevel error -i "${tmpWebp}" -frames:v 1 "${outPath}"`);
  } else {
    execSync(`ffmpeg -y -loglevel error -i "${tmpWebp}" -frames:v 1 -q:v 2 "${outPath}"`);
  }
}

async function getUniqueAsbUrls(page) {
  return await page.evaluate(() => {
    const urls = [];
    const seen = new Set();
    for (const img of document.querySelectorAll("img")) {
      const raw = img.src || "";
      if (!raw || raw.startsWith("data:") || raw.includes("googleusercontent.com/a/") || raw.includes("gstatic.com")) continue;
      if (raw.includes("flow.google.com/asb/") || (img.complete && img.naturalWidth >= 256)) {
        const s = raw.includes("flow.google.com/asb/") ? raw.replace(/=s\d+(-rw)?$/, "=s1600-rw") : raw;
        if (!seen.has(s)) {
          seen.add(s);
          urls.push(s);
        }
      }
    }
    return urls;
  });
}

async function downloadUrlToImage(page, url, outPath) {
  const fullUrl = normAsb(url);
  const b64 = await page.evaluate(async (u) => {
    const r = await fetch(u, { credentials: "include" });
    const buf = await r.arrayBuffer();
    let binary = "";
    const bytes = new Uint8Array(buf);
    for (let i = 0; i < bytes.byteLength; i++) binary += String.fromCharCode(bytes[i]);
    return btoa(binary);
  }, fullUrl);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  const tmpWebp = `/tmp/flow_dl_${Date.now()}_${Math.random().toString(36).slice(2)}.webp`;
  fs.writeFileSync(tmpWebp, Buffer.from(b64, "base64"));
  convertDownloadedImage(tmpWebp, outPath);
  try {
    fs.unlinkSync(tmpWebp);
  } catch (_) {}
}

async function ensureAspectRatioSetting(page, isVertical) {
  const targetText = isVertical ? "9:16" : "16:9";
  try {
    // Handle new Google Flow Agent settings panel (`tune` / `智能体设置`)
    const saveBtn = page.locator("button.settings-save-button, button").filter({ hasText: /^\s*保存\s*$/ }).first();
    if ((await saveBtn.count()) === 0 || !(await saveBtn.isVisible())) {
      const tuneBtn = page.locator('button[aria-label="设置"]').last();
      if ((await tuneBtn.count()) > 0 && (await tuneBtn.isVisible())) {
        await tuneBtn.click();
        await page.waitForTimeout(400);
      }
    }
    if ((await saveBtn.count()) > 0 && (await saveBtn.isVisible())) {
      const ratioToggle = page.locator("button.mat-button-toggle-button").filter({ hasText: targetText }).first();
      if ((await ratioToggle.count()) > 0 && (await ratioToggle.getAttribute("aria-checked")) !== "true") {
        await ratioToggle.click();
        await page.waitForTimeout(200);
      }
      const x1Toggle = page.locator("button.mat-button-toggle-button").filter({ hasText: /^\s*x1\s*$/ }).first();
      if ((await x1Toggle.count()) > 0 && (await x1Toggle.getAttribute("aria-checked")) !== "true") {
        await x1Toggle.click();
        await page.waitForTimeout(200);
      }
      await saveBtn.click();
      await page.waitForTimeout(500);
      const backBtn = page.locator('button[aria-label="返回"]').first();
      if ((await backBtn.count()) > 0 && (await backBtn.isVisible())) {
        await backBtn.click();
        await page.waitForTimeout(300);
      }
      console.log(`📐 Configured Google Flow Agent settings: ${targetText}, x1`);
      return;
    }

    // Legacy Flow UI fallback
    const ratioBtn = page.locator("button").filter({ hasText: /16:9|9:16/ }).first();
    if ((await ratioBtn.count()) > 0) {
      const cur = (await ratioBtn.innerText()).trim();
      if (!cur.includes(targetText)) {
        await ratioBtn.click();
        await page.waitForTimeout(300);
        const opt = page.locator('[role="menuitem"], [role="option"], button').filter({ hasText: targetText }).first();
        if ((await opt.count()) > 0) {
          await opt.click();
          await page.waitForTimeout(300);
          console.log(`📐 Switched Google Flow aspect ratio to ${targetText}`);
        }
      }
    }
  } catch (_) {}
}

async function generateOneImage(page, label, promptText, outPath, knownUrls, networkAsbUrls, timeoutSec, minBytes, aspectPrefix) {
  if (fs.existsSync(outPath) && fs.statSync(outPath).size > minBytes) {
    console.log(`⏭️ ${label} already exists (${(fs.statSync(outPath).size / 1024).toFixed(1)} KB), skipping`);
    return true;
  }

  for (let attempt = 1; attempt <= 2; attempt++) {
    const t0 = Date.now();
    console.log(`🎨 [${label}] (Attempt ${attempt}) Generating on Google Flow...`);
    const pm = page.locator('.ProseMirror[contenteditable="true"]').first();
    await pm.click();
    const fullPrompt = `${aspectPrefix}: ${promptText}`;
    await page.evaluate((text) => {
      const el = document.querySelector('.ProseMirror[contenteditable="true"]');
      if (el) {
        el.focus();
        document.execCommand("selectAll", false, null);
        document.execCommand("insertText", false, text);
      }
    }, fullPrompt);
    await page.waitForTimeout(350);

    const sendBtn = page.locator('button[aria-label="开始生成"], button[aria-label="Generate"], button[aria-label="Create"]').first();
    if ((await sendBtn.count()) > 0 && (await sendBtn.isEnabled())) {
      await sendBtn.click();
    } else {
      await page.keyboard.press("Enter");
    }

    let newUrl = null;
    let confirmClicked = false;
    const deadline = Date.now() + timeoutSec * 1000;
    while (Date.now() < deadline) {
      await page.waitForTimeout(1200);
      // If Flow Agent asks for confirmation ("确认" / "Confirm" / "立即生成"), click it once
      if (!confirmClicked) {
        const confirmBtn = page.locator("button").filter({ hasText: /^(确认|确认生成|继续|Confirm|Generate)$/ }).last();
        if ((await confirmBtn.count()) > 0 && (await confirmBtn.isVisible()) && (await confirmBtn.isEnabled())) {
          console.log(`🤝 [${label}] Clicking Flow Agent confirmation button...`);
          await confirmBtn.click();
          confirmClicked = true;
          await page.waitForTimeout(800);
        }
      }
      const domUrls = await getUniqueAsbUrls(page);
      const allSeenNow = [...domUrls, ...Array.from(networkAsbUrls)];
      const fresh = allSeenNow.filter((u) => !knownUrls.has(u));
      if (fresh.length > 0) {
        newUrl = fresh[fresh.length - 1];
        for (const u of fresh) knownUrls.add(u);
        break;
      }
    }

    if (newUrl) {
      await downloadUrlToImage(page, newUrl, outPath);
      const sz = fs.statSync(outPath).size;
      console.log(`✅ [${label}] Saved ${path.basename(outPath)} (${(sz / 1024).toFixed(1)} KB, ${((Date.now() - t0) / 1000).toFixed(1)}s)`);
      return true;
    }
    console.warn(`⚠️ [${label}] Attempt ${attempt} timed out after ${timeoutSec}s, retrying...`);
  }
  throw new Error(`Failed to generate ${label} after 2 attempts`);
}

(async () => {
  const args = parseArgs(process.argv);
  const { chromium } = loadPlaywright();
  const sbPath = path.join(args.project, "storyboard.json");
  if (!fs.existsSync(sbPath)) throw new Error(`Missing storyboard.json at ${sbPath}`);
  const sb = JSON.parse(fs.readFileSync(sbPath, "utf-8"));

  const isVertical = (sb.height || 1344) > (sb.width || 768);
  const aspectPrefix = isVertical
    ? "Generate 1 single 9:16 vertical portrait full-bleed film frame only"
    : "Generate 1 single 16:9 widescreen cinematic film frame only";

  const browser = await chromium.connectOverCDP(args.cdp);
  const pages = browser.contexts()[0].pages();
  const page = pages.find((p) => p.url().includes("flow.google.com/project")) || pages.find((p) => p.url().includes("labs.google/fx"));
  if (!page) {
    throw new Error("Google Flow project page not found in Chrome. Open Chrome :9333 and navigate to your Google Flow project first.");
  }

  await ensureAspectRatioSetting(page, isVertical);

  const networkAsbUrls = new Set();
  page.on("response", (resp) => {
    const raw = resp.url();
    if (raw.includes("flow.google.com/asb/") && resp.status() === 200) {
      networkAsbUrls.add(normAsb(raw));
    }
  });

  const knownUrls = new Set(await getUniqueAsbUrls(page));
  for (const u of knownUrls) networkAsbUrls.add(u);
  console.log(`Initial normalized asset URLs on canvas: ${knownUrls.size}`);

  let generatedCount = 0;
  const hitLimit = () => args.limit > 0 && generatedCount >= args.limit;

  if (args.mode === "all" || args.mode === "refs") {
    for (const ref of buildCharTasks(sb)) {
      if (hitLimit()) break;
      if (args.only.size > 0 && !args.only.has(ref.id)) continue;
      const outPath = path.join(args.project, ref.file);
      await generateOneImage(page, ref.label, ref.prompt, outPath, knownUrls, networkAsbUrls, args.timeoutSec, args.minKb * 1024, aspectPrefix);
      generatedCount++;
    }
  }

  if (!hitLimit() && (args.mode === "all" || args.mode === "keyframes")) {
    const kfDir = path.join(args.project, "keyframes");
    fs.mkdirSync(kfDir, { recursive: true });
    for (const shot of sb.shots || []) {
      if (hitLimit()) break;
      const shotKey = normShotKey(shot.id);
      if (args.only.size > 0 && !args.only.has(String(shot.id)) && !args.only.has(shotKey)) continue;
      const prompt = shot.flow_prompt || shot.visual_prompt;
      if (!prompt) {
        console.warn(`⚠️ Skipping ${shotKey}: missing flow_prompt / visual_prompt`);
        continue;
      }
      const outPath = path.join(kfDir, `${shotKey}.jpg`);
      await generateOneImage(
        page,
        `Shot ${shotKey}/${sb.shots.length}`,
        prompt,
        outPath,
        knownUrls,
        networkAsbUrls,
        args.timeoutSec,
        args.minKb * 1024,
        aspectPrefix
      );
      generatedCount++;
    }
  }

  console.log(`🎉 Done! Processed ${generatedCount} image(s) on Google Flow.`);
  await browser.close();
})().catch((err) => {
  console.error("FATAL:", err);
  process.exit(1);
});
