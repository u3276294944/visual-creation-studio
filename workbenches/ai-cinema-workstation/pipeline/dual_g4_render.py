#!/usr/bin/env python3
"""
Dual/Multi-G4 ComfyUI Parallel Renderer for 4x-UltraSharp 8K Gallery + MiniMax-H3 Video Shots.
Features:
- Thread-safe dynamic work queue (fast workers automatically steal remaining shots).
- Automatic ComfyUI /free VRAM purge and retry on CUDA OOM.
- SaveAnimatedWEBP 4x-UltraSharp 8K export (~2.5s per image over tunnel).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import queue
import time

from comfy_client import download_output_file, find_ffmpeg, free_vram, run_remote_wf, scale_image, upload_file
from h3_workflow_builder import build_i2v_shot_workflow, build_ultrasharp_8k_workflow, shot_key


def upscale_8k_asset(tag: str, base_url: str, src_local: str, out_8k_path: str, label: str, out_w: int, out_h: int, ff: str) -> None:
    if os.path.exists(out_8k_path) and os.path.getsize(out_8k_path) > 100_000:
        return
    in_name = upload_file(base_url, src_local, f"raw_{os.path.basename(src_local)}")
    wf = build_ultrasharp_8k_workflow(in_name, label)
    el, outs = run_remote_wf(base_url, wf, f"{tag}:4x-UltraSharp:{label}", max_wait=180)
    tmp_webp = f"/tmp/{tag}_{label}.webp"
    download_output_file(base_url, outs, tmp_webp)
    scale_image(tmp_webp, out_8k_path, out_w, out_h, ff=ff)
    try:
        os.remove(tmp_webp)
    except OSError:
        pass
    print(f"✨ [{tag}] 4x-UltraSharp 8K ({out_w}x{out_h}) complete: {os.path.basename(out_8k_path)} ({el:.1f}s)", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description="Render 4x-UltraSharp 8K stills and MiniMax-H3 video shots across 1 or more G4 GPUs.")
    ap.add_argument("--project", required=True, help="Project directory containing storyboard.json")
    ap.add_argument("--urls", "--comfy", dest="urls", nargs="+", required=True, help="Remote ComfyUI URLs (1 for single G4, 2+ for parallel G4s)")
    ap.add_argument("--skip-8k", action="store_true", help="Skip 4x-UltraSharp 8K gallery upscaling")
    ap.add_argument("--only", default="", help="Comma-separated shot IDs to render (default: all)")
    ap.add_argument("--force", action="store_true", help="Re-render even if segment already exists")
    args = ap.parse_args()

    proj = os.path.abspath(args.project)
    sb = json.load(open(os.path.join(proj, "storyboard.json"), encoding="utf-8"))
    ff = find_ffmpeg()
    only = {x.strip() for x in args.only.split(",") if x.strip()}

    w, h = sb["width"], sb["height"]
    is_vertical = h > w
    upscale_w, upscale_h = (4320, 7680) if is_vertical else (7680, 4320)

    kf8k_dir = os.path.join(proj, "gallery_8k")
    seg_dir = os.path.join(proj, "segments")
    os.makedirs(kf8k_dir, exist_ok=True)
    os.makedirs(seg_dir, exist_ok=True)

    # Pre-upload character voice seeds to every G4 worker
    seeds_maps: dict[str, dict[str, str]] = {}
    for u in args.urls:
        u_clean = u.rstrip("/")
        smap = {}
        for spk in sb.get("characters", {}):
            fname = f"voice_{spk}.wav"
            lp = os.path.join(proj, fname)
            if os.path.exists(lp):
                upload_file(u_clean, lp, fname)
                smap[spk] = fname
        seeds_maps[u_clean] = smap

    ref_q: queue.Queue[tuple[str, str, str]] = queue.Queue()
    if not args.skip_8k and not only:
        for ref in sb.get("character_refs", []):
            src_abs = os.path.join(proj, ref["file"])
            out_8k = os.path.join(kf8k_dir, f"00_Ref{ref['id']:02d}_{ref['title']}_8K.jpg")
            if os.path.exists(src_abs) and not (os.path.exists(out_8k) and os.path.getsize(out_8k) > 100_000):
                ref_q.put((src_abs, out_8k, f"ref_{ref['id']:02d}"))

    shot_q: queue.Queue[dict] = queue.Queue()
    for shot in sb["shots"]:
        skey = shot_key(shot["id"])
        if only and str(shot["id"]) not in only and skey not in only:
            continue
        shot_q.put(shot)

    t0 = time.time()

    def worker(idx: int, raw_url: str) -> None:
        base_url = raw_url.rstrip("/")
        tag = f"G4-Worker-{idx}"
        smap = seeds_maps[base_url]

        while True:
            try:
                src_abs, out_8k, label = ref_q.get_nowait()
            except queue.Empty:
                break
            upscale_8k_asset(tag, base_url, src_abs, out_8k, label, upscale_w, upscale_h, ff)
            ref_q.task_done()

        while True:
            try:
                shot = shot_q.get_nowait()
            except queue.Empty:
                break
            skey = shot_key(shot["id"])
            kf_local = os.path.join(proj, "keyframes", f"{skey}.jpg")
            if not args.skip_8k:
                out_8k_shot = os.path.join(kf8k_dir, f"{skey}_ultrasharp_8k.jpg")
                upscale_8k_asset(tag, base_url, kf_local, out_8k_shot, skey, upscale_w, upscale_h, ff)

            seg_path = os.path.join(seg_dir, f"{skey}.mp4")
            if os.path.exists(seg_path) and os.path.getsize(seg_path) > 80_000 and not args.force:
                print(f"⏭️ [{tag}] {skey} already exists, skipping", flush=True)
                shot_q.task_done()
                continue

            anchor_name = f"anchor_kf_{skey}.png"
            tmp_anchor = f"/tmp/{tag}_{anchor_name}"
            scale_image(kf_local, tmp_anchor, w, h, ff=ff)
            upload_file(base_url, tmp_anchor, anchor_name)

            raw_f = shot.get("frames", 124)
            print(f"🎬 [{tag}] Rendering {skey}/{len(sb['shots'])} ({shot.get('name_zh', skey)}, {raw_f}f={raw_f/24:.2f}s)...", flush=True)
            wf_v, _ = build_i2v_shot_workflow(sb, shot, anchor_name, smap, use_realism_loras=bool(sb.get("use_realism_loras", False)))
            try:
                el_v, outs_v = run_remote_wf(base_url, wf_v, f"{tag}:{skey}", max_wait=720)
            except RuntimeError as err:
                if "CUDA out of memory" in str(err):
                    print(f"⚠️ [{tag}] CUDA OOM on {skey} — calling /free and retrying...", flush=True)
                    free_vram(base_url)
                    el_v, outs_v = run_remote_wf(base_url, wf_v, f"{tag}:{skey}:retry", max_wait=720)
                else:
                    raise
            download_output_file(base_url, outs_v, seg_path)
            print(f"✅ [{tag}] {skey} complete! ({el_v:.1f}s, {os.path.getsize(seg_path)/1024:.0f} KB)", flush=True)
            shot_q.task_done()

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(args.urls)) as ex:
        futs = [ex.submit(worker, i + 1, u) for i, u in enumerate(args.urls)]
        for f in futs:
            f.result()

    print(f"🎉 All remote GPU renders complete in {time.time() - t0:.1f}s!", flush=True)


if __name__ == "__main__":
    main()
