import {execFile} from 'node:child_process';
import {mkdtemp, mkdir, rename, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {basename, dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {promisify} from 'node:util';
import {chromium} from 'playwright-core';
import {createServer} from 'vite';

const root = fileURLToPath(new URL('.', import.meta.url));
const output = resolve(root, process.argv[2] ?? 'out/smoke_threejs.mp4');
const fps = Number(process.argv[3] ?? 24);
const seconds = Number(process.argv[4] ?? 2);
const frames = fps * seconds;
if (!Number.isSafeInteger(fps) || fps <= 0 || !Number.isSafeInteger(frames) || frames <= 0) {
  throw new Error('Usage: node render_mp4.mjs [output.mp4] [fps] [seconds]');
}

const chrome = process.env.CHROME_EXECUTABLE ??
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const run = promisify(execFile);
const work = await mkdtemp(join(tmpdir(), 'threejs-render-'));
const temporaryVideo = join(dirname(output), '.' + basename(work) + '.mp4');
let server;
let browser;

try {
  await mkdir(dirname(output), {recursive: true});
  server = await createServer({
    root,
    configFile: false,
    server: {host: '127.0.0.1', port: 0},
  });
  await server.listen();
  const address = server.httpServer.address();

  browser = await chromium.launch({executablePath: chrome, headless: true});
  const page = await browser.newPage({viewport: {width: 1280, height: 720}});
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('http://127.0.0.1:' + address.port + '/?export');
  try {
    await page.waitForFunction(() => typeof window.renderFrame === 'function');
  } catch (error) {
    throw new Error('Three.js scene failed to load. ' + errors.join('\n'), {cause: error});
  }

  for (let frame = 0; frame < frames; frame += 1) {
    const png = await page.evaluate((time) => window.renderFrame(time), frame / fps);
    if (!png) throw new Error('Canvas returned an empty frame at ' + frame);
    const file = join(work, 'frame-' + String(frame).padStart(6, '0') + '.png');
    await writeFile(file, Buffer.from(png, 'base64'));
  }

  await run('ffmpeg', [
    '-hide_banner', '-loglevel', 'error', '-y', '-framerate', String(fps),
    '-i', join(work, 'frame-%06d.png'), '-c:v', 'libx264', '-crf', '18',
    '-pix_fmt', 'yuv420p', '-movflags', '+faststart', temporaryVideo,
  ]);
  await rename(temporaryVideo, output);
  console.log(output);
} finally {
  await Promise.allSettled([browser?.close(), server?.close()]);
  await Promise.allSettled([
    rm(work, {recursive: true, force: true}),
    rm(temporaryVideo, {force: true}),
  ]);
}
