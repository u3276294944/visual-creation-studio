# 7-Stage Production SOP (Exact Workflow)

Follow these 7 stages in strict order to reproduce the exact pipeline from story to final MP4 + 8K gallery.

---

## Stage 1 — Project Scaffold & Storyboard Authoring

Scaffold a workspace and create a starter storyboard.

```bash
python3 $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/pipeline/story_project.py --init $VISUAL_STUDIO_ROOT/projects/cinema/my_film
```

Fill in `storyboard.json` before validation. The storyboard needs at least one shot.
- Set `aspect`, `width`, `height`, `fps` (default `24`).
- Define `characters` with `anchor`, `gender`, `age`, `voice_desc`, and `voice_seed_text`.
- Author every shot in `shots[]` with:
  - `mode`: `"spoken"` (on-camera dialogue) OR `"monologue"` (silent lips, inner voiceover) OR silent reaction.
  - `frames`: obey $F = 17k + 5$ (`90`, `107`, `124`, `141`).
  - `spoken_lines`: list of `{"char": "<key>", "text": "...", "delivery": "..."}` (ONLY when `mode == "spoken"`).
  - `monologue_text`: voiceover text (ONLY when `mode == "monologue"`).

Validate before spending any GPU compute:

```bash
python3 $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/pipeline/story_project.py --validate $VISUAL_STUDIO_ROOT/projects/cinema/my_film
```

---

## Stage 2 — Character Anchors & Scene Keyframes (Google Flow :9333)

Make sure Google Flow Chrome is launched and signed in (`cd $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/tools/google-flow-mcp && npm run launch`).

Batch-generate consistent character anchors and per-shot starting keyframes:

```bash
node $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/pipeline/flow_batch_generate.js \
  --project $VISUAL_STUDIO_ROOT/projects/cinema/my_film \
  --mode all
```

- Uses DOM prompts + ASB `=s1600-rw` high-res image download.
- Saves `anchors/<char>_anchor.png` and `keyframes/shot_XXX.png`.

---

## Stage 3 — Provision Dual Colab G4 (96GB Blackwell) ComfyUI Runtimes

Open 1 or 2 Colab G4 runtimes (`nvidia-pro-6000` / `g4`) using `colab-mcp` or `colab`, get their runtime tokens/URLs, or let your Agent provision them via `colab-mcp`. Then run `launch_g4_comfyui_fast.py` (`scheme_a` = Tri-Parallel NVMe `42.33 GB` + Cloudflare `*.trycloudflare.com` tunnel):

- Keep track of each active GPU with `python3 $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/scripts/colab_meter.py start ...`.
- Tip: Passing `--hf-token` if needed is optional for public weights, and using `scheme_a` takes ~6-8 minutes from cold boot to ready ComfyUI URL.

---

## Stage 4 — 100% G4 GPU Emotional Voice Synthesis

Synthesize all character `voice_seeds/<char>.wav` and `audio_lines_gpu/<shot>_mono.wav` on G4 GPU before rendering I2V shots:

```bash
python3 $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/pipeline/g4_gpu_voice_studio.py \
  --project $VISUAL_STUDIO_ROOT/projects/cinema/my_film \
  --comfy https://YOUR_G4_A.trycloudflare.com
```

Verify the generated `.wav` files have clean speech (not clipped/silent) and fit comfortably inside 1x-2x of each shot's target video length.

---

## Stage 5 — Multi-G4 Parallel Render: 8K Stills + MiniMax-H3 I2V Videos

Feed both G4 ComfyUI URLs into the dynamic work-queue renderer:

```bash
python3 $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/pipeline/dual_g4_render.py \
  --project $VISUAL_STUDIO_ROOT/projects/cinema/my_film \
  --comfy https://YOUR_G4_A.trycloudflare.com https://YOUR_G4_B.trycloudflare.com
```

What this stage guarantees:
1. Phase 1 upscales every keyframe via `4x-UltraSharp` into `gallery_8k/*.webp` (~2.5s per frame).
2. Phase 2 scales keyframes cleanly to `width x height` and uploads character `voice_seeds/<char>.wav` (`LoadAudio` `<d 1>`, `<d 2>` for `spoken` shots; zero audio nodes for `monologue` shots).
3. Automatic `/free` VRAM reset and retry on transient OOM/queue glitches.

---

## Stage 6 — Immediate GPU Teardown (Zero CCU Waste)

The moment `segments/shot_*.mp4` and `gallery_8k/*.webp` are all verified on local disk:

```bash
python3 $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/scripts/colab_meter.py finish --id <SESSION_ID> --actual-ccu <USED>
# Release all Colab runtimes via colab-mcp or colab runtime release
```

Never pay G4 CCU rates while doing local FFmpeg editing.

---

## Stage 7 — Strict 1.0x 24fps AV-Locked Post-Production

Compile final clean master, burned-in ASS subtitled master, 48kHz master WAV, and copy 8K stills to `exports/`:

```bash
python3 $VISUAL_STUDIO_ROOT/workbenches/ai-cinema-workstation/pipeline/cinema_post_1x.py \
  --project $VISUAL_STUDIO_ROOT/projects/cinema/my_film \
  --bgm /path/to/optional_piano_or_score.mp3
```

Delivers:
- `exports/<slug>_<W>x<H>_subtitled.mp4`
- `exports/<slug>_<W>x<H>_clean.mp4`
- `exports/<slug>_master_48k.wav`
- `exports/<slug>_gallery_8k/`
