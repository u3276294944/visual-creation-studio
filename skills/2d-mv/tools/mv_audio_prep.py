#!/usr/bin/env python3
"""
MV Audio & Lyric Sync Preprocessor for ClaudeAnimationBase.

Capabilities:
1. Extracts exact audio duration via ffprobe and decodes mono PCM via ffmpeg.
2. Detects tempo (BPM), first downbeat offset (seconds), beat grid, and per-bar energy arc (pure numpy STFT onset flux).
3. Parses timed lyrics from .lrc or .srt files, or aligns plain .txt lyrics across vocal-active spans,
   or runs local ASR (mlx_whisper / faster_whisper / whisper) when --transcribe is requested and installed.
4. Outputs:
   - mv_audio_analysis.json (full structured data)
   - mv_lyrics.js           (browser-ready MV_META + MV_LYRICS constants)
   - STORYBOARD_DRAFT.md    (bar/beat-aligned storyboard table ready for visual choreography & user approval)
"""

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np


def run_ffprobe_duration(media_path: str) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        media_path,
    ]
    out = subprocess.check_output(cmd, text=True).strip()
    return float(out)


def decode_audio_pcm(media_path: str, sr: int = 22050) -> np.ndarray:
    cmd = [
        "ffmpeg", "-v", "error",
        "-i", media_path,
        "-vn", "-ac", "1", "-ar", str(sr),
        "-f", "f32le", "pipe:1",
    ]
    raw = subprocess.check_output(cmd)
    return np.frombuffer(raw, dtype=np.float32)


def compute_stft_mag(y: np.ndarray, n_fft: int = 1024, hop: int = 256) -> np.ndarray:
    if len(y) < n_fft:
        y = np.pad(y, (0, n_fft - len(y)))
    n_frames = 1 + (len(y) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + np.arange(n_frames)[:, None] * hop
    frames = y[idx] * np.hanning(n_fft)[None, :]
    spec = np.abs(np.fft.rfft(frames, axis=1))
    return spec  # shape: (n_frames, n_fft//2 + 1)


def detect_bpm_and_offset(y: np.ndarray, sr: int = 22050, bpm_override: float = None):
    n_fft = 1024
    hop = 256
    fps_env = sr / hop  # 86.1328 Hz

    spec = compute_stft_mag(y, n_fft=n_fft, hop=hop)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / sr)

    # Log-compressed spectral flux across musical percussion/rhythm band (40Hz - 5000Hz)
    band = (freqs >= 40.0) & (freqs <= 5000.0)
    log_spec = np.log1p(10.0 * spec[:, band])
    diff = np.maximum(0.0, np.diff(log_spec, axis=0, prepend=log_spec[:1]))
    onset = diff.mean(axis=1)

    # Sub-band onset envelopes: low (kick/bass 40-220Hz) & mid (snare/chords 200-1500Hz)
    low_band = (freqs >= 40.0) & (freqs <= 220.0)
    low_log = np.log1p(10.0 * spec[:, low_band])
    low_onset = np.maximum(0.0, np.diff(low_log, axis=0, prepend=low_log[:1])).mean(axis=1)

    mid_band = (freqs >= 200.0) & (freqs <= 1500.0)
    mid_log = np.log1p(10.0 * spec[:, mid_band])
    mid_onset = np.maximum(0.0, np.diff(mid_log, axis=0, prepend=mid_log[:1])).mean(axis=1)

    # Subtract moving average to sharpen beat impulses
    win = max(5, int(round(0.25 * fps_env)))
    kernel = np.ones(win) / win
    onset_sharp = np.maximum(0.0, onset - np.convolve(onset, kernel, mode="same"))
    low_sharp = np.maximum(0.0, low_onset - np.convolve(low_onset, kernel, mode="same"))
    mid_sharp = np.maximum(0.0, mid_onset - np.convolve(mid_onset, kernel, mode="same"))

    # Normalize
    if onset_sharp.max() > 0:
        onset_sharp = onset_sharp / onset_sharp.max()
    if low_sharp.max() > 0:
        low_sharp = low_sharp / low_sharp.max()
    if mid_sharp.max() > 0:
        mid_sharp = mid_sharp / mid_sharp.max()

    # Multi-band normalized autocorrelation (resists triplet/hi-hat 4:3 aliases)
    n = len(onset_sharp)
    n_pad = 1 << (2 * n - 1).bit_length()
    def norm_ac(sig):
        F_s = np.fft.rfft(sig, n=n_pad)
        a = np.fft.irfft(F_s * np.conj(F_s), n=n_pad)[:n]
        return a / (a[0] + 1e-9)
    ac = 0.40 * norm_ac(low_sharp) + 0.35 * norm_ac(mid_sharp) + 0.25 * norm_ac(onset_sharp)

    min_bpm, max_bpm = 65.0, 185.0
    min_lag = max(1, int(math.floor(fps_env * 60.0 / max_bpm)))
    max_lag = min(n - 1, int(math.ceil(fps_env * 60.0 / min_bpm)))

    lags = np.arange(min_lag, max_lag + 1)
    bpms = 60.0 * fps_env / lags

    # Comb-score each lag with 4/4 power-of-two bar harmonics (1x, 2x, 4x, 8x) + broad musical prior centered ~102 BPM
    scores = np.zeros_like(bpms, dtype=np.float64)
    for i, lag in enumerate(lags):
        s = ac[lag]
        if 2 * lag < n:
            s += 0.60 * ac[2 * lag]
        if 4 * lag < n:
            s += 0.50 * ac[4 * lag]
        if 8 * lag < n:
            s += 0.25 * ac[8 * lag]
        # Broad log-normal prior centered around 102 BPM (prefers 75-150 BPM without forcing 90 -> 120)
        prior = math.exp(-0.5 * ((math.log2(bpms[i] / 102.0)) / 0.70) ** 2)
        scores[i] = max(0.0, s) * prior

    # Collect top distinct BPM candidates
    order = np.argsort(scores)[::-1]
    candidates = []
    for idx in order:
        cand_bpm = float(bpms[idx])
        if all(abs(cand_bpm - c["bpm"]) > 3.5 for c in candidates):
            candidates.append({
                "bpm": round(cand_bpm, 2),
                "score": round(float(scores[idx] / (scores.max() + 1e-9)), 3),
            })
        if len(candidates) >= 5:
            break

    # Refine top BPM using parabolic interpolation around best lag
    if bpm_override is not None:
        best_bpm = float(bpm_override)
    else:
        best_idx = int(np.argmax(scores))
        best_lag = float(lags[best_idx])
        if 0 < best_idx < len(scores) - 1:
            y0, y1, y2 = scores[best_idx - 1], scores[best_idx], scores[best_idx + 1]
            denom = (y0 - 2 * y1 + y2)
            if abs(denom) > 1e-9:
                delta = 0.5 * (y0 - y2) / denom
                best_lag += float(np.clip(delta, -0.5, 0.5))
        best_bpm = round(60.0 * fps_env / best_lag, 2)

    beat_sec = 60.0 / best_bpm
    beat_frames = beat_sec * fps_env

    # Search best beat phase offset in [0, beat_sec)
    n_phase = 120
    best_phase = 0.0
    best_phase_score = -1.0
    for p_i in range(n_phase):
        phase_f = (p_i / n_phase) * beat_frames
        grid = np.arange(phase_f, n, beat_frames)
        gi = np.round(grid).astype(int)
        gi = gi[(gi >= 0) & (gi < n)]
        # Small 3-frame window around each beat for slight human groove
        sc = 0.0
        for g in gi:
            lo = max(0, g - 1)
            hi = min(n, g + 2)
            sc += onset_sharp[lo:hi].max() + 0.6 * low_sharp[lo:hi].max()
        if sc > best_phase_score:
            best_phase_score = sc
            best_phase = phase_f / fps_env

    # Pick strongest downbeat phase among the 4 beats of a bar
    best_bar_shift = 0
    best_bar_score = -1.0
    for shift in range(4):
        start_t = best_phase + shift * beat_sec
        grid = np.arange(start_t * fps_env, n, 4.0 * beat_frames)
        gi = np.round(grid).astype(int)
        gi = gi[(gi >= 0) & (gi < n)]
        if len(gi) == 0:
            continue
        sc = sum(float(low_sharp[max(0, g - 2):min(n, g + 3)].max()) for g in gi) / len(gi)
        if sc > best_bar_score:
            best_bar_score = sc
            best_bar_shift = shift

    first_downbeat = round(best_phase + best_bar_shift * beat_sec, 3)
    # Keep offset within first bar if there's an immediate intro
    while first_downbeat >= 4.0 * beat_sec:
        first_downbeat = round(first_downbeat - 4.0 * beat_sec, 3)

    # Compute per-bar RMS energy and vocal-band energy (300-3400Hz)
    duration = len(y) / sr
    bar_sec = 4.0 * beat_sec
    n_bars = max(1, int(math.ceil((duration - first_downbeat) / bar_sec)))
    vocal_band = (freqs >= 300.0) & (freqs <= 3400.0)
    vocal_env = spec[:, vocal_band].mean(axis=1)

    bars = []
    rms_list = []
    for b in range(n_bars):
        t0 = max(0.0, first_downbeat + b * bar_sec)
        t1 = min(duration, first_downbeat + (b + 1) * bar_sec)
        s0, s1 = int(t0 * sr), int(t1 * sr)
        seg = y[s0:s1]
        rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) > 0 else 0.0
        f0, f1 = int(t0 * fps_env), min(len(vocal_env), int(t1 * fps_env))
        voc = float(vocal_env[f0:f1].mean()) if f1 > f0 else 0.0
        rms_list.append(rms)
        bars.append({
            "bar": b + 1,
            "start": round(t0, 3),
            "end": round(t1, 3),
            "rms": rms,
            "vocal": voc,
        })

    max_rms = max(rms_list) if rms_list else 1.0
    max_voc = max((b["vocal"] for b in bars), default=1.0) or 1.0
    for b in bars:
        en = round(b["rms"] / (max_rms + 1e-9), 3)
        vo = round(b["vocal"] / (max_voc + 1e-9), 3)
        b["energy"] = en
        b["vocal_level"] = vo
        if b["bar"] <= 2 and en < 0.55:
            b["section_hint"] = "前奏"
        elif b["bar"] >= n_bars - 1 and en < 0.55:
            b["section_hint"] = "尾声"
        elif en >= 0.72:
            b["section_hint"] = "副歌/高潮"
        elif en >= 0.42:
            b["section_hint"] = "主歌/推进"
        else:
            b["section_hint"] = "过渡/舒缓"
        del b["rms"]
        del b["vocal"]

    beats = []
    t_cur = first_downbeat
    while t_cur <= duration:
        beats.append(round(t_cur, 3))
        t_cur += beat_sec

    return {
        "bpm": best_bpm,
        "bpm_candidates": candidates,
        "offset": first_downbeat,
        "beat_sec": round(beat_sec, 4),
        "bar_sec": round(bar_sec, 4),
        "beats_count": len(beats),
        "bars": bars,
        "vocal_env": vocal_env,
        "fps_env": fps_env,
    }


def parse_lrc(path: str, duration: float):
    text = Path(path).read_text(encoding="utf-8", errors="ignore")
    global_offset_ms = 0.0
    entries = []
    ts_re = re.compile(r"\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]")
    meta_offset_re = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.IGNORECASE)

    for line in text.splitlines():
        m_off = meta_offset_re.search(line)
        if m_off:
            global_offset_ms = float(m_off.group(1))
            continue
        matches = list(ts_re.finditer(line))
        if not matches:
            continue
        lyric_txt = ts_re.sub("", line).strip()
        if not lyric_txt:
            continue
        for m in matches:
            mins = int(m.group(1))
            secs = int(m.group(2))
            frac = m.group(3) or "0"
            if len(frac) == 1:
                ms = int(frac) * 100
            elif len(frac) == 2:
                ms = int(frac) * 10
            else:
                ms = int(frac[:3])
            t = max(0.0, mins * 60.0 + secs + ms / 1000.0 - global_offset_ms / 1000.0)
            entries.append({"start": round(t, 3), "text": lyric_txt})

    entries.sort(key=lambda x: x["start"])
    for i, e in enumerate(entries):
        nxt = entries[i + 1]["start"] if i + 1 < len(entries) else duration
        e["end"] = round(min(duration, max(e["start"] + 0.5, nxt)), 3)
    return entries, "lrc"


def parse_srt(path: str, duration: float):
    text = Path(path).read_text(encoding="utf-8", errors="ignore")
    blocks = re.split(r"\r?\n\s*\r?\n", text.strip())
    ts_re = re.compile(
        r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
    )
    entries = []
    for blk in blocks:
        lines = [l.strip() for l in blk.splitlines() if l.strip()]
        ts_idx = -1
        m = None
        for idx, l in enumerate(lines):
            m = ts_re.search(l)
            if m:
                ts_idx = idx
                break
        if ts_idx < 0 or m is None:
            continue
        t0 = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000.0
        t1 = int(m.group(5)) * 3600 + int(m.group(6)) * 60 + int(m.group(7)) + int(m.group(8)) / 1000.0
        body = " ".join(lines[ts_idx + 1:]).strip()
        if body:
            entries.append({"start": round(t0, 3), "end": round(min(duration, t1), 3), "text": body})
    entries.sort(key=lambda x: x["start"])
    return entries, "srt"


def parse_plain_txt_estimated(path: str, duration: float, offset: float, vocal_env: np.ndarray, fps_env: float):
    lines = [l.strip() for l in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines() if l.strip()]
    if not lines:
        return [], "txt_empty"
    # Find vocal active span (start and end where vocal_env > 15% of peak)
    peak = float(vocal_env.max()) if len(vocal_env) else 1.0
    active = np.where(vocal_env >= 0.15 * peak)[0]
    t_start = max(offset, float(active[0]) / fps_env) if len(active) else offset
    t_end = min(duration, float(active[-1]) / fps_env) if len(active) else duration
    if t_end <= t_start + 1.0:
        t_start, t_end = offset, duration

    weights = [max(2, len(l)) for l in lines]
    total_w = sum(weights)
    span = t_end - t_start
    entries = []
    cur = t_start
    for l, w in zip(lines, weights):
        dt = span * (w / total_w)
        entries.append({
            "start": round(cur, 3),
            "end": round(min(duration, cur + dt), 3),
            "text": l,
            "estimated": True,
        })
        cur += dt
    return entries, "estimated_from_txt"


def try_local_asr(media_path: str, lang: str = "zh"):
    """Try available local ASR engines without forcing installs."""
    # 1. mlx_whisper (Apple Silicon native)
    if shutil.which("mlx_whisper"):
        tmp_dir = Path("/tmp/mv_asr_out")
        tmp_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["mlx_whisper", media_path, "--language", lang, "--output-format", "srt", "--output-dir", str(tmp_dir)],
            check=True,
        )
        srt_path = tmp_dir / (Path(media_path).stem + ".srt")
        if srt_path.exists():
            return str(srt_path), "mlx_whisper"
    # 2. openai-whisper CLI
    if shutil.which("whisper"):
        tmp_dir = Path("/tmp/mv_asr_out")
        tmp_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["whisper", media_path, "--language", lang, "--output-format", "srt", "--output-dir", str(tmp_dir)],
            check=True,
        )
        srt_path = tmp_dir / (Path(media_path).stem + ".srt")
        if srt_path.exists():
            return str(srt_path), "whisper"
    return None, "no_local_asr_installed"


def attach_musical_coords(lyrics, beat_sec: float, offset: float, bars: list):
    bar_sec = 4.0 * beat_sec
    for item in lyrics:
        t0 = item["start"]
        rel = t0 - offset
        beat_idx = round(rel / beat_sec, 2)
        bar_num = max(1, int(math.floor(rel / bar_sec)) + 1)
        item["beat"] = beat_idx
        item["bar"] = bar_num
        # Look up matching bar energy/section
        b_info = next((b for b in bars if b["bar"] == bar_num), bars[-1] if bars else None)
        if b_info:
            item["energy"] = b_info["energy"]
            item["section_hint"] = b_info["section_hint"]
    return lyrics


def build_storyboard_draft(title: str, media_path: str, duration: float, analysis: dict, lyrics: list, lyric_source: str) -> str:
    bpm = analysis["bpm"]
    offset = analysis["offset"]
    bar_sec = analysis["bar_sec"]
    bars = analysis["bars"]

    lines = [
        f"# 分镜表草稿：{title}",
        "",
        "> **审片门禁**：本分镜表由音频自动分析生成。请先补全「画面事件 / 角色情绪 / 色彩与转场」并与用户确认拍板，再编写 `src/scenes/` 动画代码。",
        "",
        "## 1. 音乐与工程基线（写入 `src/config.js`）",
        "",
        f"- **音频源**：`{media_path}`",
        f"- **总时长**：`{duration:.3f}s`（24fps 约 `{int(round(duration * 24))}` 帧）",
        f"- **实测 BPM**：`{bpm}`（候选：{', '.join(str(c['bpm']) for c in analysis['bpm_candidates'])}）",
        f"- **首拍偏移（offset）**：`{offset:.3f}s`（单拍 `{analysis['beat_sec']:.4f}s`，一小节 4 拍 `{bar_sec:.3f}s`）",
        f"- **歌词时间轴来源**：`{lyric_source}`",
        "- **字幕策略**：`[ ] 纯演绎无字幕` / `[x] 底部中文歌词轨` / `[x] 高潮句手绘弹幕大字`（按需勾选）",
        "",
        "```js",
        f"const PROJECT = {{ duration: {round(duration, 2)}, bpm: {round(bpm, 1)}, offset: {round(offset, 3)}, audio: '../素材/{Path(media_path).name}' }};",
        "```",
        "",
        "## 2. 世界观与色彩情绪弧线（确认后锁定）",
        "",
        "- **Logline（一句话故事）**：主角想 ___，但 ___，于是 ___。",
        "- **角色设定**：主角（默认 Clawd 换装 / 新角色）、配角、核心道具清单（开拍前须先出静态定妆图确认）。",
        "- **色彩弧线**：前奏（暖亮日间） → 主歌推进（明快田野/日常） → 过渡转折（日落暖金 / 月夜冷蓝） → 副歌高潮（高反差情绪色 + 弹幕大字） → 尾声（冷灰雨云 + 虹膜收黑首尾呼应）。",
        "",
        "## 3. 音乐能量分段总览（按 4 拍小节）",
        "",
        "| 小节 | 起止时间 | 能量(0–1) | 人声活跃度 | 建议乐段 |",
        "| :--- | :--- | :---: | :---: | :--- |",
    ]
    for b in bars:
        lines.append(
            f"| Bar {b['bar']:02d} | {b['start']:.2f}s–{b['end']:.2f}s | {b['energy']:.2f} | {b['vocal_level']:.2f} | {b['section_hint']} |"
        )

    lines += [
        "",
        "## 4. 逐乐句/逐镜头分镜表（待补齐演出后提交用户拍板）",
        "",
    ]

    if lyrics:
        lines += [
            "| 镜号 | 起止时间 | 小节/拍 | 歌词原句 | 乐段/能量 | 发生什么事件（画面怎么演） | 主角情绪 & 道具 | 色彩 & 入出转场 |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for idx, item in enumerate(lyrics, 1):
            est_mark = " *(估)*" if item.get("estimated") else ""
            lines.append(
                f"| S{idx:02d} | {item['start']:.2f}s–{item['end']:.2f}s | Bar {item.get('bar', '-')} / B{item.get('beat', '-')} | "
                f"{item['text']}{est_mark} | {item.get('section_hint', '')} ({item.get('energy', 0):.2f}) | "
                f"待填写具体动作事件 | 待定 | 待定 |"
            )
    else:
        lines += [
            "> 未提供 LRC/SRT 歌词文件且未运行本地语音转写：请提供 `.lrc`/`.srt` 歌词文件，或由助手直听音频后补全下方逐小节歌词与镜头事件。",
            "",
            "| 镜号 | 起止时间 | 小节范围 | 乐段/能量 | 歌词原句 | 发生什么事件（画面怎么演） | 主角情绪 & 道具 | 色彩 & 入出转场 |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        # Group every 2 bars as a default shot slot
        shot_idx = 1
        for i in range(0, len(bars), 2):
            grp = bars[i:i + 2]
            t0, t1 = grp[0]["start"], grp[-1]["end"]
            avg_e = sum(g["energy"] for g in grp) / len(grp)
            sec = grp[0]["section_hint"]
            b_range = f"Bar {grp[0]['bar']}–{grp[-1]['bar']}"
            lines.append(
                f"| S{shot_idx:02d} | {t0:.2f}s–{t1:.2f}s | {b_range} | {sec} ({avg_e:.2f}) | （听歌补录） | 待填写具体动作事件 | 待定 | 待定 |"
            )
            shot_idx += 1

    lines += [
        "",
        "## 5. 开工前自查清单",
        "- [ ] 每个镜头都有明确可见的「事件」与「因果反应」，没有站桩水时长？",
        "- [ ] 关键动作、切镜与情绪爆点是否卡在 BPM 节拍/小节线上？",
        "- [ ] 每个镜头衔接处是否都安排了转场（`brushWipe` / `iris` / 动作剪辑 / 推拉镜头）？",
        "- [ ] 结尾是否与开场形成地点、姿势或道具的「首尾呼应」？",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Analyze MV audio (BPM, downbeat, energy bars) and align lyrics for ClaudeAnimationBase.")
    parser.add_argument("media", help="Path to audio or video file (mp3/wav/m4a/mp4)")
    parser.add_argument("--lyrics", help="Optional path to .lrc, .srt, or plain .txt lyrics file")
    parser.add_argument("--transcribe", action="store_true", help="Attempt local ASR transcription if --lyrics is not given")
    parser.add_argument("--lang", default="zh", help="Language code for ASR (default: zh)")
    parser.add_argument("--bpm", type=float, default=None, help="Manual BPM override if desired")
    parser.add_argument("--title", default=None, help="Song / MV title for storyboard header")
    parser.add_argument("--out-dir", default=".", help="Directory to write analysis JSON, mv_lyrics.js, and STORYBOARD_DRAFT.md")
    args = parser.parse_args()

    media_path = os.path.abspath(args.media)
    if not os.path.exists(media_path):
        print(f"ERROR: media file not found: {media_path}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    title = args.title or Path(media_path).stem

    duration = run_ffprobe_duration(media_path)
    y = decode_audio_pcm(media_path, sr=22050)
    analysis = detect_bpm_and_offset(y, sr=22050, bpm_override=args.bpm)

    lyrics = []
    lyric_source = "none"
    if args.lyrics:
        lp = os.path.abspath(args.lyrics)
        ext = Path(lp).suffix.lower()
        if ext == ".lrc":
            lyrics, lyric_source = parse_lrc(lp, duration)
        elif ext == ".srt":
            lyrics, lyric_source = parse_srt(lp, duration)
        else:
            lyrics, lyric_source = parse_plain_txt_estimated(
                lp, duration, analysis["offset"], analysis["vocal_env"], analysis["fps_env"]
            )
    elif args.transcribe:
        srt_out, asr_status = try_local_asr(media_path, lang=args.lang)
        if srt_out:
            lyrics, lyric_source = parse_srt(srt_out, duration)
            lyric_source = f"asr:{asr_status}"
        else:
            lyric_source = asr_status

    lyrics = attach_musical_coords(lyrics, analysis["beat_sec"], analysis["offset"], analysis["bars"])

    # Strip heavy arrays before JSON dump
    export_analysis = {
        "title": title,
        "media_path": media_path,
        "duration": round(duration, 3),
        "bpm": analysis["bpm"],
        "bpm_candidates": analysis["bpm_candidates"],
        "offset": analysis["offset"],
        "beat_sec": analysis["beat_sec"],
        "bar_sec": analysis["bar_sec"],
        "beats_count": analysis["beats_count"],
        "lyric_source": lyric_source,
        "lyrics_count": len(lyrics),
        "bars": analysis["bars"],
        "lyrics": lyrics,
    }

    json_path = out_dir / "mv_audio_analysis.json"
    json_path.write_text(json.dumps(export_analysis, ensure_ascii=False, indent=2), encoding="utf-8")

    # Browser-ready JS data module
    js_content = (
        "// Auto-generated by tools/mv_audio_prep.py\n"
        f"const MV_META = {json.dumps({k: export_analysis[k] for k in ['title', 'duration', 'bpm', 'offset', 'beat_sec', 'bar_sec']}, ensure_ascii=False)};\n"
        f"const MV_LYRICS = {json.dumps(lyrics, ensure_ascii=False, indent=2)};\n"
    )
    js_path = out_dir / "mv_lyrics.js"
    js_path.write_text(js_content, encoding="utf-8")

    sb_md = build_storyboard_draft(title, media_path, duration, analysis, lyrics, lyric_source)
    sb_path = out_dir / "STORYBOARD_DRAFT.md"
    sb_path.write_text(sb_md, encoding="utf-8")

    print(json.dumps({
        "duration": export_analysis["duration"],
        "bpm": export_analysis["bpm"],
        "bpm_candidates": export_analysis["bpm_candidates"],
        "offset": export_analysis["offset"],
        "bars_count": len(analysis["bars"]),
        "lyric_source": lyric_source,
        "lyrics_count": len(lyrics),
        "outputs": {
            "json": str(json_path),
            "js": str(js_path),
            "storyboard": str(sb_path),
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
