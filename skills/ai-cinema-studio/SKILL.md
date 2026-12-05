---
name: ai-cinema-studio
description: End-to-end 3D animation & live-action short-film production pipeline using Google Flow (CDP :9333 / MCP) + Google Colab G4 (96GB RTX PRO 6000) + ComfyUI + MiniMax-H3 + 4x-UltraSharp + 1.0x 24fps AV-locked post-production. Trigger whenever a user asks to deploy the studio, turn a story/script/article/screenshots into an animated or cinematic short film, generate multi-shot synchronized dialogue/monologue videos, or run the 7-stage GPU rendering workflow.
---

# AI Cinema Studio Skill

Reproduce the complete production workflow that builds broadcast-quality `9:16` vertical or `16:9` widescreen 3D animated & cinematic short films with strict AV lip-sync, zero stutter, closed-mouth inner monologues, and 100% GPU-synthesized emotional voice acting.

## When to Deploy vs. Produce

1. **If the user asks to deploy/install this repo** (e.g., *"Deploy this GitHub repo like Stark's workflow"*):
   - Clone or inspect the repo root.
   - Run `bash install.sh` (non-destructive; preserves existing MCP servers and installs `uv`, `colab-mcp`, `google-colab-cli`, `colab-dfs-ext`, `google-flow-mcp`, `ffmpeg`, and this skill).
   - Run `python3 pipeline/doctor.py` to verify all tools and print any interactive OAuth login commands for the user (`colab auth login --force-oauth` and `npm run launch` in `google-flow-mcp`).
   - Do **not** fake or bypass OAuth/browser logins; pause and guide the user through login if Chrome CDP `:9333` or `colab status` is unauthenticated.

2. **If the user asks to turn a story/prompt into a video**:
   Execute the **7-Stage Production SOP** in `references/pipeline_sop.md` strictly in order.

## Non-Negotiable Production Laws

1. **Aspect Ratio & Framing First**: Respect user requested ratio (`9:16` -> `768x1344` video / `8K` portrait gallery, `16:9` -> `1024x576` video / `8K` widescreen gallery). Every width/height must be divisible by `16`.
2. **Spoken vs. Monologue Separation (Lips Law)**:
   - `mode: "spoken"` shots use `<d N>` tags (`N` = 1-based index of `LoadAudio` node) in `MiniMax-H3` prompts so characters physically move their lips and generate native co-synchronized audio (`Stream #0:1`).
   - `mode: "monologue"` shots must **NEVER** connect `LoadAudio` or `<d N>` in the I2V workflow. Prompt explicitly *"lips remain softly closed and completely still, inner thoughts are unspoken"* so characters never look like they are dubbing voiceover!
3. **100% G4 GPU Emotional Voice**: Do not use robotic local macOS `say` / generic flat TTS for emotional drama. Synthesize all character voice seeds & monologue tracks on the Colab G4 GPU using `pipeline/g4_gpu_voice_studio.py` (`MiniMax-H3` `256x256` `VAEDecodeAudio`).
4. **MiniMax-H3 Zero-Waste Frame Formula**: All shot frame counts MUST satisfy $F = 17k + 5$ (for integer $k \ge 1$), e.g., `73` (`3.0s`), `90` (`3.7s`), `107` (`4.4s`), `124` (`5.1s`), `141` (`5.8s`).
5. **1.0x 24fps Native Editing (Zero Stutter)**: Never slow-mo stretch (`setpts`) or frame-blend (`minterpolate`) generated video in FFmpeg. If a monologue audio exceeds its video clip duration, split the clip into `full` + `closeup` `1.0x` cuts or compact whisper silences in `pipeline/cinema_post_1x.py`.
6. **CDN Full-Res Normalization & Fast 8K Export**:
   - In Google Flow batch image generation (`pipeline/flow_batch_generate.js`), rewrite ASB URLs to `=s1600-rw` instead of thumbnails.
   - In `4x-UltraSharp` upscaling, always output `SaveAnimatedWEBP (quality=95)` (~2.5s/frame vs ~95s for PNG).
7. **Zero Idle CCU Waste**: Read `references/hardware_matrix.md`. Use `cloud/colab_meter.py` to track CCU, run two `scheme_a` G4 instances in parallel via `pipeline/dual_g4_render.py` when speed matters, and immediately release runtimes right after Stage 5 completes!

## Quick Reference Files

- `pipeline/doctor.py` — Verify local + cloud toolchain
- `pipeline/story_project.py` — Scaffold project & validate `storyboard.json`
- `pipeline/flow_batch_generate.js` — Batch generate character anchors & keyframes via Google Flow (`:9333`)
- `cloud/launch_g4_comfyui_fast.py` — Provision Colab G4 (96GB) ComfyUI (`scheme_a` tri-parallel NVMe `42.33 GB` + Cloudflare tunnel)
- `pipeline/g4_gpu_voice_studio.py` — Render character voice seeds & monologue WAVs on G4 GPU
- `pipeline/dual_g4_render.py` — Multi-G4 parallel `4x-UltraSharp` + `MiniMax-H3` I2V renderer
- `pipeline/cinema_post_1x.py` — Strict `1.0x 24fps` AV-locked compilation + ASS subtitles + BGM mix
- `cloud/colab_meter.py` — CCU metering & safe runtime release

Read `references/pipeline_sop.md` before running your first end-to-end production.
