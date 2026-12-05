import {randomUUID} from 'node:crypto';
import {rename, rm} from 'node:fs/promises';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {chromium} from 'playwright-core';
import {createServer} from 'vite';

const root = fileURLToPath(new URL('.', import.meta.url));
process.chdir(root);
const output = join(root, 'out', 'smoke_motion_canvas.mp4');
const name = 'render-' + randomUUID();
const temporaryVideo = join(root, 'out', name + '.mp4');
const executablePath = process.env.CHROME_EXECUTABLE ??
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
let server;
let browser;

try {
  server = await createServer({
    root,
    configFile: join(root, 'vite.config.ts'),
    server: {host: '127.0.0.1', port: 0},
  });
  await server.listen();
  const {port} = server.httpServer.address();
  browser = await chromium.launch({executablePath, headless: true});
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('http://127.0.0.1:' + port + '/render.html');

  try {
    await page.waitForFunction(() => typeof window.exportMotionCanvas === 'function', null, {
      timeout: 20000,
    });
    const render = page.evaluate((filename) => window.exportMotionCanvas(filename), name);
    const renderTimeout = setTimeout(() => void page.close().catch(() => {}), 90000);
    try {
      await render;
    } finally {
      clearTimeout(renderTimeout);
    }
  } catch (error) {
    throw new Error([error.message, ...errors].join('\n'), {cause: error});
  }

  await rename(temporaryVideo, output);
  console.log(output);
} finally {
  await Promise.allSettled([browser?.close(), server?.close()]);
  await rm(temporaryVideo, {force: true});
}
