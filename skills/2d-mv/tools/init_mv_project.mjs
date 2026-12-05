#!/usr/bin/env node
// Initialize an isolated 2D watercolor MV project directory under $VISUAL_STUDIO_ROOT/projects/YYYYMMDD_project_name/
// with 4 standard subdirectories (素材/ 源码/ 预览/ 成片/), copying the ClaudeAnimationBase scaffold into 源码/
// and optionally analyzing audio BPM / beat offset / lyrics timeline.
import { mkdirSync, cpSync, symlinkSync, existsSync, copyFileSync } from 'node:fs';
import { resolve, basename, join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

const TOOLS_DIR = dirname(fileURLToPath(import.meta.url));
const STUDIO_ROOT = resolve(process.env.VISUAL_STUDIO_ROOT || join(TOOLS_DIR, '..', '..', '..'));
const BASE_DIR = resolve(process.env.CLAUDE_ANIMATION_BASE || join(STUDIO_ROOT, 'upstream', 'claude-animation-base'));
const PROJECTS_ROOT = resolve(process.env.MV_PROJECTS_ROOT || join(STUDIO_ROOT, 'projects'));

const args = Object.fromEntries(
  process.argv.slice(2).map(a => {
    const [k, ...rest] = a.replace(/^--/, '').split('=');
    return [k, rest.length ? rest.join('=') : true];
  })
);

if (!args.name) {
  console.error('Usage: node init_mv_project.mjs --name=YYYYMMDD_project_name [--audio=/path/to/song.mp3] [--lyrics=/path/to/song.lrc] [--bpm=120]');
  process.exit(1);
}

if (!existsSync(BASE_DIR)) {
  console.error(`ClaudeAnimationBase not found at: ${BASE_DIR}`);
  console.error('Run: bash scripts/bootstrap-upstream.sh --2d-mv');
  process.exit(1);
}

const projDir = join(PROJECTS_ROOT, args.name);
for (const d of ['素材', '源码', '预览', '成片']) {
  mkdirSync(join(projDir, d), { recursive: true });
}

const srcDir = join(projDir, '源码');
for (const item of ['package.json', 'render.mjs', 'studio.html', 'gpu_probe.mjs', 'ANIMATION_GUIDE.md', 'src', 'docs']) {
  const from = join(BASE_DIR, item);
  const to = join(srcDir, item);
  if (existsSync(from) && !existsSync(to)) cpSync(from, to, { recursive: true });
}

const baseModules = join(BASE_DIR, 'node_modules');
const nmLink = join(srcDir, 'node_modules');
if (existsSync(baseModules) && !existsSync(nmLink)) {
  symlinkSync(baseModules, nmLink, 'dir');
}

copyFileSync(join(TOOLS_DIR, 'mv_helpers.js'), join(srcDir, 'src', 'mv_helpers.js'));

let localAudio = null;
if (args.audio && existsSync(args.audio)) {
  localAudio = join(projDir, '素材', basename(args.audio));
  if (!existsSync(localAudio)) copyFileSync(args.audio, localAudio);
}

let localLyrics = null;
if (args.lyrics && existsSync(args.lyrics)) {
  localLyrics = join(projDir, '素材', basename(args.lyrics));
  if (!existsSync(localLyrics)) copyFileSync(args.lyrics, localLyrics);
}

if (localAudio) {
  const pyArgs = [
    join(TOOLS_DIR, 'mv_audio_prep.py'),
    localAudio,
    '--title', args.title || args.name,
    '--out-dir', join(projDir, '预览'),
  ];
  if (localLyrics) pyArgs.push('--lyrics', localLyrics);
  if (args.bpm) pyArgs.push('--bpm', String(args.bpm));
  const res = spawnSync('python3', pyArgs, { stdio: 'inherit' });
  if (res.status !== 0) process.exit(res.status || 1);
  const genJs = join(projDir, '预览', 'mv_lyrics.js');
  if (existsSync(genJs)) copyFileSync(genJs, join(srcDir, 'src', 'mv_lyrics.js'));
}

console.log(`Initialized MV project at: ${projDir}`);
