#!/usr/bin/env python3
"""
Strict 1.0x (24fps) zero-stutter, lip-synced, AV-locked post-production compiler.

Guarantees exact frame-for-frame 1.00x playback (zero setpts stretching, zero
minterpolate frame blending) while supporting:
  - Explicit `cuts[]` timeline OR automatic fallback from `shots[]`
  - Automatic visual cut splitting (full frame + close-up pan) when a monologue
    audio clip exceeds its video segment's native 1.0x duration
  - Exact Stream #0:1 native co-generated lip-sync extraction for `mode: "spoken"`
  - Strict closed-mouth inner voiceover mixing for `mode: "monologue"`
  - Whisper-pause compacting via ffmpeg silencedetect + fallback tempo adjustment
  - Clean + burned-in ASS subtitle masters + 48kHz master WAV
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from comfy_client import find_ffmpeg, probe_duration  # noqa: E402

AUDIO_EXTS = (".wav", ".flac", ".mp3", ".m4a", ".ogg")


def find_media(directory: str, prefix: str, exts: tuple[str, ...]) -> str | None:
    for ext in exts:
        candidate = os.path.join(directory, prefix + ext)
        if os.path.exists(candidate):
            return candidate
    for path in sorted(glob.glob(os.path.join(directory, prefix + "*"))):
        if os.path.splitext(path)[1].lower() in exts:
            return path
    return None


def find_video(seg_dir: str, shot_id: str) -> str | None:
    return find_media(seg_dir, shot_id, (".mp4", ".mov", ".mkv", ".webm"))


def run_ff(cmd: list[str], label: str) -> None:
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"{label} failed (rc={res.returncode}):\n{res.stderr[-1200:]}")


def measure_silence_intervals(
    ff: str,
    src_audio: str,
    noise_db: int = -36,
    min_silence_d: float = 0.25,
) -> list[tuple[float, float]]:
    res = subprocess.run(
        [
            ff,
            "-y",
            "-i",
            src_audio,
            "-af",
            f"silencedetect=n={noise_db}dB:d={min_silence_d}",
            "-f",
            "null",
            "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    intervals: list[tuple[float, float]] = []
    start: float | None = None
    for line in res.stderr.splitlines():
        m_s = re.search(r"silence_start:\s*([0-9.]+)", line)
        m_e = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m_s:
            start = float(m_s.group(1))
        if m_e and start is not None:
            intervals.append((start, float(m_e.group(1))))
            start = None
    return intervals


def find_split_point(ff: str, src_wav: str, target_ratio: float = 0.5) -> float:
    dur = probe_duration(src_wav, ff)
    target = dur * target_ratio
    intervals = measure_silence_intervals(ff, src_wav, noise_db=-34, min_silence_d=0.22)
    best: float | None = None
    best_dist = 999.0
    for s, e in intervals:
        mid = (s + e) / 2.0
        if dur * 0.28 <= mid <= dur * 0.72:
            dist = abs(mid - target)
            if dist < best_dist:
                best_dist = dist
                best = mid
    if best is not None:
        return round(best, 3)
    return round(target, 3)


def trim_silence_and_fit(
    ff: str,
    src_audio: str,
    out_wav: str,
    max_dur: float,
    fade_ms: int = 35,
) -> float:
    """Trim leading/trailing silence and lightly compact if longer than max_dur."""
    dur = probe_duration(src_audio, ff)
    intervals = measure_silence_intervals(ff, src_audio, noise_db=-38, min_silence_d=0.25)

    start_cut = 0.0
    end_cut = dur
    if intervals:
        if intervals[0][0] < 0.08:
            start_cut = max(0.0, intervals[0][1] - 0.04)
        if intervals[-1][1] > dur - 0.12:
            end_cut = min(dur, intervals[-1][0] + 0.06)

    clean_dur = max(0.3, end_cut - start_cut)
    tempo = 1.0
    if clean_dur > max_dur:
        tempo = min(1.38, max(1.0, (clean_dur + 0.02) / max_dur))

    af_parts = [
        f"atrim=start={start_cut:.3f}:end={end_cut:.3f}",
        "asetpts=PTS-STARTPTS",
        "aresample=48000",
        "highpass=f=75",
        "loudnorm=I=-16:TP=-1.5:LRA=9",
    ]
    if tempo > 1.01:
        af_parts.append(f"atempo={tempo:.4f}")
    af_parts.append(f"apad=whole_dur={max_dur:.3f}")
    af_parts.append(f"atrim=0:{max_dur:.3f}")
    fade_s = max(0.02, fade_ms / 1000.0)
    af_parts.append(f"afade=t=in:st=0:d={fade_s:.3f}")
    af_parts.append(f"afade=t=out:st={max(0.0, max_dur - fade_s):.3f}:d={fade_s:.3f}")

    run_ff(
        [
            ff,
            "-y",
            "-i",
            src_audio,
            "-af",
            ",".join(af_parts),
            "-ac",
            "2",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s16le",
            out_wav,
        ],
        f"trim_fit({os.path.basename(out_wav)})",
    )
    return probe_duration(out_wav, ff)


def extract_native_audio_slice(
    ff: str,
    src_video: str,
    ss: float,
    dur: float,
    out_wav: str,
) -> float:
    """Extract lip-synced Stream #0:1 audio cleanly from a co-generated segment."""
    probe = subprocess.run(
        [
            ff,
            "-hide_banner",
            "-i",
            src_video,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    has_audio = "Audio:" in probe.stderr
    if not has_audio:
        run_ff(
            [
                ff,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo",
                "-t",
                f"{dur:.3f}",
                "-c:a",
                "pcm_s16le",
                out_wav,
            ],
            f"silence_fallback({os.path.basename(out_wav)})",
        )
        return dur

    fade_st = max(0.0, dur - 0.04)
    af = (
        "aresample=48000,highpass=f=75,"
        "loudnorm=I=-16:TP=-1.5:LRA=9,"
        f"apad=whole_dur={dur:.3f},atrim=0:{dur:.3f},"
        f"afade=t=in:st=0:d=0.03,afade=t=out:st={fade_st:.3f}:d=0.04"
    )
    run_ff(
        [
            ff,
            "-y",
            "-ss",
            f"{ss:.3f}",
            "-t",
            f"{dur:.3f}",
            "-i",
            src_video,
            "-vn",
            "-af",
            af,
            "-ac",
            "2",
            "-ar",
            "48000",
            "-c:a",
            "pcm_s16le",
            out_wav,
        ],
        f"native_audio({os.path.basename(out_wav)})",
    )
    return probe_duration(out_wav, ff)


def build_1x_video_clip(
    ff: str,
    src_video: str,
    ss: float,
    dur: float,
    out_mp4: str,
    w: int,
    h: int,
    fps: int = 24,
    crop_mode: str = "full",
) -> None:
    """
    Cut strictly at 1.0x speed (24fps native). Zero setpts stretching or minterpolate.
    Optional 'closeup' smoothly crops ~82% center so monologue part-2 feels like an editorial punch-in.
    """
    if crop_mode == "closeup":
        cw = int(w * 0.84) & ~1
        ch = int(h * 0.84) & ~1
        cx = (w - cw) // 2
        cy = max(0, int((h - ch) * 0.35))
        vf = f"scale={w}:{h}:flags=lanczos,crop={cw}:{ch}:{cx}:{cy},scale={w}:{h}:flags=lanczos,fps={fps},format=yuv420p"
    else:
        vf = f"scale={w}:{h}:flags=lanczos,fps={fps},format=yuv420p"

    run_ff(
        [
            ff,
            "-y",
            "-ss",
            f"{ss:.3f}",
            "-t",
            f"{dur:.3f}",
            "-i",
            src_video,
            "-vf",
            vf,
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "16",
            "-r",
            str(fps),
            out_mp4,
        ],
        f"clip_1x({os.path.basename(out_mp4)})",
    )


def wrap_subtitle(text: str, max_chars: int = 21) -> list[str]:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= max_chars:
        return [clean] if clean else []

    lines: list[str] = []
    cur = ""
    breaks = set("，。！？、；：…,.!?;: ")
    for ch in clean:
        cur += ch
        if len(cur) >= max_chars - 2 and ch in breaks:
            lines.append(cur.strip())
            cur = ""
        elif len(cur) >= max_chars:
            # Look backward briefly for punctuation before hard break
            split_idx = -1
            for i in range(len(cur) - 1, max(0, len(cur) - 7), -1):
                if cur[i] in breaks:
                    split_idx = i + 1
                    break
            if split_idx > 0:
                lines.append(cur[:split_idx].strip())
                cur = cur[split_idx:].strip()
            else:
                lines.append(cur.strip())
                cur = ""
    if cur.strip():
        lines.append(cur.strip())
    return lines


def split_cue_temporally(
    text: str,
    st: float,
    et: float,
    max_chars_per_line: int = 20,
    max_lines_per_screen: int = 2,
) -> list[tuple[float, float, list[str]]]:
    all_lines = wrap_subtitle(text, max_chars=max_chars_per_line)
    if not all_lines:
        return []
    screens: list[list[str]] = [
        all_lines[i : i + max_lines_per_screen]
        for i in range(0, len(all_lines), max_lines_per_screen)
    ]
    if len(screens) == 1:
        return [(st, et, screens[0])]

    weights = [max(1, sum(len(line) for line in scr)) for scr in screens]
    total_w = float(sum(weights))
    total_d = max(0.2, et - st)
    cues: list[tuple[float, float, list[str]]] = []
    cur_t = st
    for idx, (scr, w_val) in enumerate(zip(screens, weights)):
        seg_d = total_d * (w_val / total_w)
        next_t = et if idx == len(screens) - 1 else cur_t + seg_d
        cues.append((cur_t, next_t, scr))
        cur_t = next_t
    return cues


def ass_ts(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_ass_file(
    cues: list[tuple[float, float, str, str]],
    out_ass: str,
    w: int,
    h: int,
) -> None:
    is_vertical = h > w
    font_size = max(34, int(w * (0.048 if is_vertical else 0.036)))
    margin_v = int(h * (0.075 if is_vertical else 0.055))
    margin_lr = int(w * 0.055)
    max_chars_line = 18 if is_vertical else 30

    header = f"""[Script Info]
Title: AI Cinema Studio 1x Subtitles
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,PingFang SC,{font_size},&H00FFFFFF,&H000000FF,&H00181820,&H70000000,1,0,0,0,100,100,1,0,1,3.2,1.2,2,{margin_lr},{margin_lr},{margin_v},1
Style: Monologue,PingFang SC,{int(font_size * 0.96)},&H00E8F2FF,&H000000FF,&H001E1B16,&H70000000,0,1,0,0,100,100,1,0,1,3.0,1.2,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    for st, et, text, mode in cues:
        if not text.strip() or et - st < 0.08:
            continue
        style = "Monologue" if mode == "monologue" else "Default"
        for c_st, c_et, lines in split_cue_temporally(
            text, st, et, max_chars_per_line=max_chars_line
        ):
            escaped = "\\N".join(
                ln.replace("{", "(").replace("}", ")") for ln in lines
            )
            events.append(
                f"Dialogue: 0,{ass_ts(c_st)},{ass_ts(c_et)},{style},,0,0,0,,{escaped}"
            )

    with open(out_ass, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")


def synthesize_auto_cuts(
    ff: str,
    sb: dict,
    seg_dir: str,
    audio_dir: str,
    work_dir: str,
) -> list[dict]:
    """Build exact 1.0x cuts when storyboard.json does not explicitly specify `cuts[]`."""
    cuts: list[dict] = []
    for shot in sb["shots"]:
        sid = shot["id"]
        vid = find_video(seg_dir, sid)
        if not vid:
            print(f"[WARN] missing video for {sid}, skipping")
            continue
        vid_dur = probe_duration(vid, ff)
        mode = shot.get("mode", "spoken").lower()

        if mode == "spoken":
            lines = shot.get("spoken_lines") or []
            sub_text = " ".join(ln.get("text", "") for ln in lines).strip() or shot.get("subtitle", "")
            cuts.append(
                {
                    "shot_id": sid,
                    "mode": "spoken",
                    "ss": 0.0,
                    "dur": round(vid_dur, 3),
                    "crop": "full",
                    "subtitle": sub_text,
                }
            )
            continue

        # Monologue shot: locate matching G4 GPU audio file if present
        mono_text = shot.get("monologue_text") or shot.get("subtitle") or ""
        audio_path = find_media(audio_dir, f"{sid}_mono", AUDIO_EXTS) or find_media(
            audio_dir, sid, AUDIO_EXTS
        )
        if not audio_path:
            cuts.append(
                {
                    "shot_id": sid,
                    "mode": "monologue",
                    "ss": 0.0,
                    "dur": round(vid_dur, 3),
                    "crop": "full",
                    "subtitle": mono_text,
                }
            )
            continue

        raw_dur = probe_duration(audio_path, ff)
        intervals = measure_silence_intervals(ff, audio_path, noise_db=-36, min_silence_d=0.25)
        start_cut = 0.0
        end_cut = raw_dur
        if intervals:
            if intervals[0][0] < 0.08:
                start_cut = max(0.0, intervals[0][1] - 0.05)
            if intervals[-1][1] > raw_dur - 0.12:
                end_cut = min(raw_dur, intervals[-1][0] + 0.08)
        if end_cut - start_cut >= 0.3 and (start_cut > 0.15 or raw_dur - end_cut > 0.15):
            trimmed_wav = os.path.join(work_dir, f"{sid}_mono_trimmed.wav")
            run_ff(
                [
                    ff,
                    "-y",
                    "-i",
                    audio_path,
                    "-af",
                    f"atrim=start={start_cut:.3f}:end={end_cut:.3f},asetpts=PTS-STARTPTS",
                    "-ac",
                    "2",
                    "-ar",
                    "48000",
                    "-c:a",
                    "pcm_s16le",
                    trimmed_wav,
                ],
                f"pretrim_mono({sid})",
            )
            audio_path = trimmed_wav

        aud_dur = probe_duration(audio_path, ff)
        if aud_dur <= vid_dur + 0.15 or vid_dur < 3.6:
            cuts.append(
                {
                    "shot_id": sid,
                    "mode": "monologue",
                    "ss": 0.0,
                    "dur": round(vid_dur, 3),
                    "crop": "full",
                    "audio_file": audio_path,
                    "subtitle": mono_text,
                }
            )
        else:
            # Split long monologue evenly across full + close-up 1.0x visual slices (max 2x vid_dur)
            split_at = find_split_point(ff, audio_path, 0.5)
            half_a = os.path.join(work_dir, f"{sid}_partA_raw.wav")
            half_b = os.path.join(work_dir, f"{sid}_partB_raw.wav")
            run_ff(
                [ff, "-y", "-i", audio_path, "-t", f"{split_at:.3f}", "-c:a", "pcm_s16le", half_a],
                f"splitA({sid})",
            )
            run_ff(
                [ff, "-y", "-ss", f"{split_at:.3f}", "-i", audio_path, "-c:a", "pcm_s16le", half_b],
                f"splitB({sid})",
            )
            # Break text roughly around middle punctuation
            mid_c = len(mono_text) // 2
            split_c = mid_c
            for offset in range(0, min(14, len(mono_text) // 2)):
                if mid_c + offset < len(mono_text) and mono_text[mid_c + offset] in "，。！？；":
                    split_c = mid_c + offset + 1
                    break
                if mid_c - offset > 0 and mono_text[mid_c - offset] in "，。！？；":
                    split_c = mid_c - offset + 1
                    break

            d1 = round(min(vid_dur, max(2.2, probe_duration(half_a, ff))), 3)
            d2 = round(min(vid_dur, max(2.2, probe_duration(half_b, ff))), 3)
            tail_ss = max(0.0, round(vid_dur - d2, 3))
            cuts.append(
                {
                    "shot_id": sid,
                    "mode": "monologue",
                    "ss": 0.0,
                    "dur": d1,
                    "crop": "full",
                    "audio_file": half_a,
                    "subtitle": mono_text[:split_c].strip(),
                }
            )
            cuts.append(
                {
                    "shot_id": sid,
                    "mode": "monologue",
                    "ss": tail_ss,
                    "dur": d2,
                    "crop": "closeup",
                    "audio_file": half_b,
                    "subtitle": mono_text[split_c:].strip(),
                }
            )
    return cuts


def compile_project(
    project_dir: str,
    bgm_path: str | None = None,
    bgm_volume: float = 0.16,
    xfade_dur: float = 0.28,
    exports_dir: str | None = None,
) -> dict[str, str]:
    ff = find_ffmpeg()
    sb_path = os.path.join(project_dir, "storyboard.json")
    with open(sb_path, encoding="utf-8") as f:
        sb = json.load(f)

    title_slug = sb.get("slug") or os.path.basename(os.path.abspath(project_dir))
    w = int(sb.get("width", 768))
    h = int(sb.get("height", 1344))
    fps = int(sb.get("fps", 24))

    seg_dir = os.path.join(project_dir, "segments")
    audio_dir = os.path.join(project_dir, "audio_lines_gpu")
    work_dir = os.path.join(project_dir, "_post_work")
    out_dir = exports_dir or os.path.join(project_dir, "exports")
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(out_dir, exist_ok=True)

    cuts = sb.get("cuts")
    if not cuts:
        cuts = synthesize_auto_cuts(ff, sb, seg_dir, audio_dir, work_dir)
    if not cuts:
        raise RuntimeError("No valid video cuts found in segments/.")

    clip_paths: list[str] = []
    wav_paths: list[str] = []
    cut_durations: list[float] = []
    subtitle_cues: list[tuple[float, float, str, str]] = []

    timeline_t = 0.0
    for idx, cut in enumerate(cuts):
        sid = cut["shot_id"]
        vid = find_video(seg_dir, sid)
        if not vid:
            raise FileNotFoundError(f"Missing segment video for {sid} in {seg_dir}")

        vid_dur = probe_duration(vid, ff)
        ss = max(0.0, float(cut.get("ss", 0.0)))
        dur = min(vid_dur - ss, float(cut.get("dur", vid_dur)))
        if dur < 0.25:
            ss = 0.0
            dur = vid_dur

        crop_mode = cut.get("crop", "full")
        mode = cut.get("mode", "spoken").lower()

        clip_mp4 = os.path.join(work_dir, f"cut_{idx:03d}_{sid}.mp4")
        clip_wav = os.path.join(work_dir, f"cut_{idx:03d}_{sid}.wav")

        build_1x_video_clip(ff, vid, ss, dur, clip_mp4, w, h, fps=fps, crop_mode=crop_mode)
        if mode == "spoken":
            extract_native_audio_slice(ff, vid, ss, dur, clip_wav)
        else:
            src_aud = cut.get("audio_file")
            if not src_aud and cut.get("audio_prefix"):
                src_aud = find_media(audio_dir, cut["audio_prefix"], AUDIO_EXTS)
            if not src_aud:
                src_aud = find_media(audio_dir, f"{sid}_mono", AUDIO_EXTS) or find_media(
                    audio_dir, sid, AUDIO_EXTS
                )
            if src_aud and os.path.exists(src_aud):
                trim_silence_and_fit(ff, src_aud, clip_wav, max_dur=dur)
            else:
                run_ff(
                    [
                        ff,
                        "-y",
                        "-f",
                        "lavfi",
                        "-i",
                        "anullsrc=r=48000:cl=stereo",
                        "-t",
                        f"{dur:.3f}",
                        "-c:a",
                        "pcm_s16le",
                        clip_wav,
                    ],
                    f"mono_silence({sid})",
                )

        clip_paths.append(clip_mp4)
        wav_paths.append(clip_wav)
        cut_durations.append(dur)

        overlap = xfade_dur if idx > 0 else 0.0
        cue_st = max(0.0, timeline_t - overlap * 0.5)
        cue_et = timeline_t - overlap + dur
        subtitle_cues.append((cue_st, cue_et, cut.get("subtitle", ""), mode))
        timeline_t = cue_et

    # Concatenate video with smooth crossfades + audio with matching acrossfade
    video_master = os.path.join(work_dir, f"{title_slug}_video_1x.mp4")
    audio_voice = os.path.join(work_dir, f"{title_slug}_voice_48k.wav")

    if len(clip_paths) == 1:
        shutil.copy2(clip_paths[0], video_master)
        shutil.copy2(wav_paths[0], audio_voice)
    else:
        v_inputs: list[str] = []
        a_inputs: list[str] = []
        for c_path, w_path in zip(clip_paths, wav_paths):
            v_inputs.extend(["-i", c_path])
            a_inputs.extend(["-i", w_path])

        v_filters: list[str] = []
        a_filters: list[str] = []
        prev_v = "0:v"
        prev_a = "0:a"
        offset = cut_durations[0] - xfade_dur
        for i in range(1, len(clip_paths)):
            out_v = f"v{i}"
            out_a = f"a{i}"
            safe_d = min(xfade_dur, cut_durations[i] * 0.35, cut_durations[i - 1] * 0.35)
            v_filters.append(
                f"[{prev_v}][{i}:v]xfade=transition=fade:duration={safe_d:.3f}:offset={max(0.0, offset):.3f}[{out_v}]"
            )
            a_filters.append(
                f"[{prev_a}][{i}:a]acrossfade=d={safe_d:.3f}:c1=tri:c2=tri[{out_a}]"
            )
            prev_v = out_v
            prev_a = out_a
            offset += cut_durations[i] - safe_d

        run_ff(
            [ff, "-y", *v_inputs, "-filter_complex", ";".join(v_filters), "-map", f"[{prev_v}]"]
            + ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-r", str(fps), "-pix_fmt", "yuv420p", video_master],
            "xfade_video_master",
        )
        run_ff(
            [ff, "-y", *a_inputs, "-filter_complex", ";".join(a_filters), "-map", f"[{prev_a}]"]
            + ["-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", audio_voice],
            "acrossfade_voice_master",
        )

    total_dur = probe_duration(video_master, ff)
    audio_master = os.path.join(out_dir, f"{title_slug}_master_48k.wav")
    if bgm_path and os.path.exists(bgm_path):
        run_ff(
            [
                ff,
                "-y",
                "-i",
                audio_voice,
                "-stream_loop",
                "-1",
                "-i",
                bgm_path,
                "-filter_complex",
                (
                    f"[1:a]aresample=48000,atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,"
                    f"volume={bgm_volume:.3f},afade=t=in:st=0:d=1.2,"
                    f"afade=t=out:st={max(0.0, total_dur - 1.8):.3f}:d=1.8[bgm];"
                    f"[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=0,"
                    f"alimiter=limit=0.95[mix]"
                ),
                "-map",
                "[mix]",
                "-ac",
                "2",
                "-ar",
                "48000",
                "-c:a",
                "pcm_s16le",
                audio_master,
            ],
            "mix_bgm",
        )
    else:
        shutil.copy2(audio_voice, audio_master)

    clean_mp4 = os.path.join(out_dir, f"{title_slug}_{w}x{h}_clean.mp4")
    sub_mp4 = os.path.join(out_dir, f"{title_slug}_{w}x{h}_subtitled.mp4")
    ass_path = os.path.join(work_dir, f"{title_slug}.ass")

    run_ff(
        [
            ff,
            "-y",
            "-i",
            video_master,
            "-i",
            audio_master,
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-movflags",
            "+faststart",
            "-shortest",
            clean_mp4,
        ],
        "mux_clean_master",
    )

    build_ass_file(subtitle_cues, ass_path, w, h)
    escaped_ass = ass_path.replace("\\", "/").replace(":", "\\:")
    has_ass_filter = " ass " in subprocess.run(
        [ff, "-hide_banner", "-filters"], capture_output=True, text=True
    ).stdout
    if has_ass_filter:
        run_ff(
            [
                ff,
                "-y",
                "-i",
                clean_mp4,
                "-vf",
                f"ass={escaped_ass}",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "16",
                "-c:a",
                "copy",
                "-movflags",
                "+faststart",
                sub_mp4,
            ],
            "burn_subtitles",
        )
    else:
        # Fallback when ffmpeg lacks libass: parse ASS Events and composite Pillow RGBA subtitle PNGs via ffmpeg overlay
        from PIL import Image, ImageDraw, ImageFont

        font_path = next(
            (
                p
                for p in (
                    "/System/Library/Fonts/STHeiti Medium.ttc",
                    "/System/Library/Fonts/Hiragino Sans GB.ttc",
                    "/Library/Fonts/Arial Unicode.ttf",
                    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
                )
                if os.path.exists(p)
            ),
            None,
        )
        font_sz = max(24, int(round(36 * min(w, h) / 768.0)))
        font = ImageFont.truetype(font_path, font_sz) if font_path else ImageFont.load_default()

        def _parse_ass_t(ts: str) -> float:
            hh, mm, ss = ts.strip().split(":")
            return int(hh) * 3600 + int(mm) * 60 + float(ss)

        sub_events: list[tuple[float, float, str, str]] = []
        with open(ass_path, encoding="utf-8") as af:
            for raw_ln in af:
                if not raw_ln.startswith("Dialogue:"):
                    continue
                parts = raw_ln.split(",", 9)
                if len(parts) < 10:
                    continue
                st_s = _parse_ass_t(parts[1])
                et_s = _parse_ass_t(parts[2])
                sty = parts[3].strip()
                txt = parts[9].strip().replace("\\N", "\n")
                if txt and et_s > st_s:
                    sub_events.append((st_s, et_s, sty, txt))

        if not sub_events:
            shutil.copy2(clean_mp4, sub_mp4)
        else:
            inputs = ["-i", clean_mp4]
            filter_parts: list[str] = []
            prev_v = "0:v"
            for si, (st_s, et_s, sty, txt) in enumerate(sub_events, start=1):
                png_path = os.path.join(work_dir, f"sub_{si:03d}.png")
                img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                draw = ImageDraw.Draw(img)
                fill = (255, 242, 232, 255) if sty == "Monologue" else (255, 255, 255, 255)
                if sty == "Monologue":
                    fill = (232, 242, 255, 255)
                bbox = draw.multiline_textbbox((0, 0), txt, font=font, spacing=8, align="center", stroke_width=3)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
                tx = (w - tw) // 2 - bbox[0]
                ty = h - int(round(100 * h / 1344.0)) - th - bbox[1]
                draw.multiline_text(
                    (tx, ty),
                    txt,
                    font=font,
                    fill=fill,
                    spacing=8,
                    align="center",
                    stroke_width=3,
                    stroke_fill=(20, 20, 28, 240),
                )
                img.save(png_path)
                inputs.extend(["-i", png_path])
                out_v = f"sv{si}"
                filter_parts.append(
                    f"[{prev_v}][{si}:v]overlay=0:0:enable='between(t,{st_s:.3f},{et_s:.3f})'[{out_v}]"
                )
                prev_v = out_v

            run_ff(
                [
                    ff,
                    "-y",
                    *inputs,
                    "-filter_complex",
                    ";".join(filter_parts),
                    "-map",
                    f"[{prev_v}]",
                    "-map",
                    "0:a",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "16",
                    "-c:a",
                    "copy",
                    "-movflags",
                    "+faststart",
                    sub_mp4,
                ],
                "burn_subtitles_pillow",
            )

    gallery_src = os.path.join(project_dir, "gallery_8k")
    gallery_dst = os.path.join(out_dir, f"{title_slug}_gallery_8k")
    if os.path.isdir(gallery_src) and glob.glob(os.path.join(gallery_src, "*")):
        shutil.copytree(gallery_src, gallery_dst, dirs_exist_ok=True)

    return {
        "duration_s": f"{total_dur:.2f}",
        "clean_mp4": clean_mp4,
        "subtitled_mp4": sub_mp4,
        "master_wav": audio_master,
        "ass_file": ass_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compile 1.0x 24fps zero-stutter AV-locked short film.")
    parser.add_argument("--project", required=True, help="Project directory containing storyboard.json")
    parser.add_argument("--bgm", default=None, help="Optional background music audio file")
    parser.add_argument("--bgm-volume", type=float, default=0.16, help="BGM linear volume (default: 0.16)")
    parser.add_argument("--xfade", type=float, default=0.28, help="Crossfade seconds between cuts (default: 0.28)")
    parser.add_argument("--exports-dir", default=None, help="Override export directory")
    args = parser.parse_args()

    out = compile_project(
        project_dir=os.path.abspath(args.project),
        bgm_path=args.bgm,
        bgm_volume=args.bgm_volume,
        xfade_dur=args.xfade,
        exports_dir=args.exports_dir,
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
