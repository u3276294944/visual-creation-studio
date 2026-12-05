import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {defineConfig} from 'vite';

const require = createRequire(import.meta.url);
const motionCanvas = require('@motion-canvas/vite-plugin').default;
const ffmpeg = require('@motion-canvas/ffmpeg').default;

export default defineConfig({
  plugins: [
    motionCanvas({
      project: './src/project.ts',
      output: fileURLToPath(new URL('./out', import.meta.url)),
    }),
    ffmpeg(),
  ],
  optimizeDeps: {
    include: ['@motion-canvas/2d', '@motion-canvas/2d/lib/jsx-dev-runtime', '@motion-canvas/ffmpeg/lib/client'],
  },
  server: {host: '127.0.0.1', cors: false},
});
