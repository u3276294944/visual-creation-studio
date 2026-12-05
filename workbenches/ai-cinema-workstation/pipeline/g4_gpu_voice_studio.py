#!/usr/bin/env python3
"""
100% Cloud G4 GPU Emotional Voice Seed & Line Synthesizer (MiniMax-H3 Audio Engine).
- Zero robotic edge-tts: runs fast 256x256 MiniMax-H3 passes on single or dual G4 GPUs
  and extracts high-clarity VAEDecodeAudio vocal tracks for every character seed & shot line.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import queue
import subprocess

from comfy_client import download_output_file, find_ffmpeg, free_vram, probe_duration, run_remote_wf, upload_file
from h3_workflow_builder import (
    build_gpu_voice_workflow,
    char_voice,
    compute_h3_frames,
    extract_shot_lines,
    norm_lang,
    shot_key,
    shot_num,
)


def extract_clean_wav(ff: str, mp4_path: str, wav_path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(wav_path)), exist_ok=True)
    subprocess.run(
        [
            ff, "-y", "-loglevel", "error", "-i", mp4_path,
            "-vn", "-af", "highpass=f=70,loudnorm=I=-16:TP=-1.5:LRA=9",
            "-ar", "48000", "-ac", "2", wav_path,
        ],
        check=True,
    )


def ensure_voice_seeds(proj: str, sb: dict, urls: list[str], ff: str) -> dict[str, str]:
    """Synthesize missing voice_<spk>.wav canonical actor voice seeds on G4 GPU."""
    chars = sb.get("characters", {})
    refs = {r["speaker"]: r["file"] for r in sb.get("character_refs", []) if "speaker" in r}
    fallback_kf = os.path.join(proj, "keyframes", "shot_001.jpg")
    seeds_dir = os.path.join(proj, "voice_seeds")
    os.makedirs(seeds_dir, exist_ok=True)

    missing = []
    for spk, cinfo in chars.items():
        v_wav = os.path.join(proj, f"voice_{spk}.wav")
        v_seed_wav = os.path.join(seeds_dir, f"{spk}.wav")
        if os.path.exists(v_seed_wav) and os.path.getsize(v_seed_wav) > 20_000 and not os.path.exists(v_wav):
            import shutil
            shutil.copy2(v_seed_wav, v_wav)
        if not (os.path.exists(v_wav) and os.path.getsize(v_wav) > 20_000):
            missing.append((spk, cinfo, v_wav, v_seed_wav))

    if missing:
        print(f"🎤 Synthesizing {len(missing)} canonical actor voice seeds on G4 GPU...", flush=True)
        for idx, (spk, cinfo, v_wav, v_seed_wav) in enumerate(missing):
            base_url = urls[idx % len(urls)].rstrip("/")
            cand_rel = cinfo.get("anchor") or refs.get(spk)
            cand_abs = os.path.join(proj, cand_rel) if cand_rel else ""
            anchor_local = cand_abs if (cand_abs and os.path.exists(cand_abs)) else fallback_kf
            remote_img = upload_file(base_url, anchor_local, f"voice_seed_ref_{spk}.jpg")
            seed_text = (
                cinfo.get("seed_line")
                or cinfo.get("voice_seed_text")
                or f"你好，我是{cinfo['name']}。今天天气不错，一切都会好起来的。"
            )
            frames = compute_h3_frames(max(5.5, len(seed_text) / 3.8 + 1.5), min_frames=129, max_frames=193)
            wf = build_gpu_voice_workflow(
                anchor_remote_img=remote_img,
                voice_desc=char_voice(cinfo),
                char_name=cinfo["name"],
                text=seed_text,
                delivery=cinfo.get("seed_delivery", "naturally with clear warm human breathing and expressiveness"),
                lang=norm_lang(cinfo.get("lang")),
                frames=frames,
                seed=770100 + idx,
                voice_seed_remote_wav=None,
            )
            _el, outs = run_remote_wf(base_url, wf, f"voice_seed:{spk}", max_wait=180)
            tmp_mp4 = f"/tmp/gpu_seed_{spk}.mp4"
            download_output_file(base_url, outs, tmp_mp4)
            extract_clean_wav(ff, tmp_mp4, v_wav)
            import shutil
            shutil.copy2(v_wav, v_seed_wav)
            try:
                os.remove(tmp_mp4)
            except OSError:
                pass
            print(f"  ✓ voice_{spk}.wav ({probe_duration(v_wav, ff):.2f}s)", flush=True)

    return {spk: f"voice_{spk}.wav" for spk in chars if os.path.exists(os.path.join(proj, f"voice_{spk}.wav"))}


def main() -> None:
    ap = argparse.ArgumentParser(description="Synthesize canonical character voice seeds and all script lines on Cloud G4 GPU.")
    ap.add_argument("--project", required=True, help="Project directory containing storyboard.json")
    ap.add_argument("--urls", "--comfy", dest="urls", nargs="+", required=True, help="One or more remote ComfyUI URLs")
    args = ap.parse_args()

    proj = os.path.abspath(args.project)
    sb = json.load(open(os.path.join(proj, "storyboard.json"), encoding="utf-8"))
    ff = find_ffmpeg()
    lines_dir = os.path.join(proj, "audio_lines_gpu")
    os.makedirs(lines_dir, exist_ok=True)

    seeds_map = ensure_voice_seeds(proj, sb, args.urls, ff)

    for u in args.urls:
        for spk, fname in seeds_map.items():
            upload_file(u, os.path.join(proj, fname), fname)

    tasks = queue.Queue()
    for shot in sb["shots"]:
        skey = shot_key(shot["id"])
        snum = shot_num(shot["id"])
        kf = os.path.join(proj, "keyframes", f"{skey}.jpg")
        for li, line in enumerate(extract_shot_lines(sb, shot)):
            spk = line["speaker"]
            mode = line.get("mode", "spoken")
            if mode == "monologue" and li == 0:
                wav_out = os.path.join(lines_dir, f"{skey}_mono.wav")
            else:
                wav_out = os.path.join(lines_dir, f"{skey}_l{li}_{spk}_{mode}.wav")
            if os.path.exists(wav_out) and os.path.getsize(wav_out) > 15_000:
                continue
            tasks.put((skey, snum, li, line, kf, wav_out))

    total = tasks.qsize()
    if total == 0:
        print("✅ All GPU voice lines already synthesized.", flush=True)
        return
    print(f"🎙️ Dispatching {total} monologue/dialogue lines across {len(args.urls)} Cloud G4 GPU worker(s)...", flush=True)

    def worker(w_idx: int, base_url: str) -> None:
        base_url = base_url.rstrip("/")
        chars = sb["characters"]
        while True:
            try:
                skey, snum, li, line, kf, wav_out = tasks.get_nowait()
            except queue.Empty:
                break
            spk = line["speaker"]
            text = line["text"]
            frames = compute_h3_frames(len(text) / 3.9 + 1.6, min_frames=97, max_frames=281)
            r_img = upload_file(base_url, kf, f"vline_{skey}.jpg")
            wf = build_gpu_voice_workflow(
                anchor_remote_img=r_img,
                voice_desc=char_voice(chars[spk]),
                char_name=chars[spk]["name"],
                text=text,
                delivery=line.get("delivery", "naturally and emotionally"),
                lang=norm_lang(line.get("lang")),
                frames=frames,
                seed=880000 + snum * 10 + li,
                voice_seed_remote_wav=seeds_map.get(spk),
            )
            try:
                el, outs = run_remote_wf(base_url, wf, f"G4-{w_idx}:{skey}_l{li}", max_wait=240)
            except RuntimeError as err:
                if "CUDA out of memory" in str(err):
                    free_vram(base_url)
                    el, outs = run_remote_wf(base_url, wf, f"G4-{w_idx}:{skey}_l{li}:retry", max_wait=240)
                else:
                    raise
            tmp_mp4 = f"/tmp/g4_line_{skey}_{li}_{w_idx}.mp4"
            download_output_file(base_url, outs, tmp_mp4)
            extract_clean_wav(ff, tmp_mp4, wav_out)
            try:
                os.remove(tmp_mp4)
            except OSError:
                pass
            print(f"🎙️ [G4-{w_idx}] {os.path.basename(wav_out)} ({probe_duration(wav_out, ff):.2f}s, {el:.1f}s)", flush=True)
            tasks.task_done()

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(args.urls)) as ex:
        futs = [ex.submit(worker, i + 1, u) for i, u in enumerate(args.urls)]
        for f in futs:
            f.result()

    print("🎉 All character voice lines synthesized cleanly on Cloud G4 GPU!", flush=True)


if __name__ == "__main__":
    main()
