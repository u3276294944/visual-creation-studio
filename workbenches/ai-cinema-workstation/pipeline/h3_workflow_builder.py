#!/usr/bin/env python3
"""ComfyUI workflow builders for MiniMax-H3 (I2V, GPU Voice Synthesis, and 4x-UltraSharp 8K)."""

from __future__ import annotations

import math


def ts_fmt(sec: float) -> str:
    m, s = divmod(max(0.0, sec), 60)
    return f"{int(m):02d}:{s:06.3f}"


def shot_key(sid) -> str:
    s = str(sid)
    return s if s.startswith("shot_") else f"shot_{int(s):03d}"


def shot_num(sid, default: int = 1) -> int:
    s = str(sid).replace("shot_", "")
    return int(s) if s.isdigit() else default


def norm_lang(lang: str | None) -> str:
    m = {"zh": "Mandarin", "en": "English", "ja": "Japanese"}
    return m.get((lang or "").lower(), lang or "Mandarin")


def char_voice(cinfo: dict) -> str:
    return cinfo.get("voice") or cinfo.get("voice_desc") or "natural expressive voice"


def char_desc(cinfo: dict) -> str:
    if cinfo.get("desc"):
        return cinfo["desc"]
    parts = [cinfo.get("name", "Character")]
    meta = " ".join(x for x in (str(cinfo.get("age", "")).strip(), str(cinfo.get("gender", "")).strip()) if x)
    if meta:
        parts.append(f"({meta})")
    return " ".join(parts)


def extract_shot_lines(sb: dict, shot: dict) -> list[dict]:
    if shot.get("lines"):
        return shot["lines"]
    shot_mode = shot.get("mode", "spoken")
    lang = norm_lang(shot.get("lang"))
    if shot_mode == "spoken":
        out = []
        for ln in shot.get("spoken_lines") or []:
            out.append({
                "speaker": ln.get("char") or ln.get("speaker"),
                "mode": "spoken",
                "text": ln.get("text", ""),
                "delivery": ln.get("delivery", "naturally"),
                "lang": norm_lang(ln.get("lang") or shot.get("lang")),
            })
        return out
    if shot_mode == "monologue" and shot.get("monologue_text"):
        chars = list((sb.get("characters") or {}).keys())
        default_spk = shot.get("speaker") or (chars[0] if chars else "narrator")
        return [{
            "speaker": default_spk,
            "mode": "monologue",
            "text": shot["monologue_text"],
            "delivery": "soft, reflective inner monologue",
            "lang": lang,
        }]
    return []


def compute_h3_frames(est_sec: float, min_frames: int = 97, max_frames: int = 241) -> int:
    """Snap target seconds onto valid MiniMax-H3 frame grid (8k + 1 or 17k + 5)."""
    target = max(min_frames, min(max_frames, int(math.ceil(est_sec * 24))))
    k = max(11, int(math.ceil((target - 1) / 8.0)))
    return 8 * k + 1


def build_prompt_i2v(sb: dict, shot: dict, audio_map: dict[str, int]) -> str:
    """
    Build MiniMax-H3 cinematic prompt with STRICT monologue vs spoken lip-sync isolation:
    - Lines with mode == "spoken" emit <d>[Lang]...</d> tags and attach character <Audio N>.
    - Lines with mode == "monologue" NEVER emit <d> tags or <Audio N>, keeping characters' mouths closed on screen.
    """
    chars = sb["characters"]
    all_lines = extract_shot_lines(sb, shot)
    spoken_lines = [l for l in all_lines if l.get("mode", "spoken") == "spoken"]
    subjects = list(shot.get("subjects") or [])
    if not subjects:
        for l in spoken_lines:
            spk = l.get("speaker")
            if spk and spk in chars and spk not in subjects:
                subjects.append(spk)
    sidx = {k: i + 1 for i, k in enumerate(subjects)}
    fps = sb.get("fps", 24)
    raw_frames = shot.get("frames", 124)
    dur = raw_frames / fps
    action_text = shot.get("action") or shot.get("visual_prompt") or ""
    cam_move = shot.get("camera_move", "subtle dolly push-in")
    aspect_desc = "9:16 vertical portrait" if sb.get("height", 1344) > sb.get("width", 768) else "16:9 widescreen"

    defs = []
    for k in subjects:
        defs.append(
            f"<Subject {sidx[k]}> is {char_desc(chars[k])} in {aspect_desc} cinematography exactly as depicted in <Picture 1>."
        )
    for k, aidx in audio_map.items():
        who = f"<Subject {sidx[k]}>" if k in sidx else chars[k]["name"]
        defs.append(
            f"<Audio {aidx}> is the character voice reference for {who} ({char_voice(chars[k])}), "
            f"guiding natural lip-sync and emotional facial expressions."
        )

    tag = "[reference generation + audio reference]" if audio_map else "[reference generation]"
    summary = f"{tag} [{cam_move}] {action_text}"

    retention = []
    for k in subjects:
        retention.append(
            f"<Subject {sidx[k]}> (appears in [Shot 1]): fully_preserved - exact character proportions, skin texture, "
            f"expressive eyes, clothing/props, and lighting contrast from <Picture 1> without jump cuts or scene drift."
        )
    for _k, aidx in audio_map.items():
        retention.append(
            f"<Audio {aidx}>: reference - its vocal timbre guides spoken lip-sync and micro-expressions cleanly."
        )

    desc = [
        f"{sb['global_style']}. Single continuous unbroken {aspect_desc} shot starting seamlessly from <Picture 1> "
        f"using smooth [{cam_move}] camera movement, zero internal scene cuts.",
        f"[Shot 1] {action_text}",
    ]
    if spoken_lines:
        n_spoken = len(spoken_lines)
        for idx_l, l in enumerate(spoken_lines):
            k = l["speaker"]
            lang = norm_lang(l.get("lang"))
            seg_len = max(0.8, (dur - 0.3) / n_spoken)
            default_st = 0.15 + idx_l * seg_len
            default_et = min(dur - 0.12, default_st + seg_len - 0.08)
            l_start = max(0.0, min(dur - 1.0, float(l.get("start", default_st))))
            l_end = min(dur - 0.12, max(l_start + 0.7, float(l.get("end", default_et))))
            voice = char_voice(chars[k])
            if k in audio_map:
                voice += f" referenced from <Audio {audio_map[k]}>"
            who = f"<Subject {sidx[k]}>" if k in sidx else chars[k]["name"]
            desc.append(
                f"During {ts_fmt(l_start)}–{ts_fmt(l_end)}, {who} speaks out loud in {voice}, {l.get('delivery', '')}: "
                f"<d>[{lang}]{l['text']}</d> Expressive facial animation, natural lip-sync, and emotional body language match "
                f"the spoken dialogue; outside this spoken window, non-speaking characters keep their mouths closed."
            )
        desc.append("No subtitles, no burned-in text, no UI text overlays, no watermarks anywhere on screen.")
    else:
        desc.append(
            "IMPORTANT: Silent inner-monologue scene — no speech, no spoken dialogue on screen. "
            "All characters keep their mouths and lips completely closed throughout the shot (zero lip-sync, zero talking movement). "
            "Expressive eye, brow, and subtle breathing/body animation only. No subtitles, no burned-in text, no watermarks."
        )

    return (
        "subject_definitions:\n" + ("\n".join(defs) if defs else "N/A") + "\n\n"
        "summary:\n" + summary + "\n\n"
        "retention_analysis:\n" + ("\n".join(retention) if retention else "N/A") + "\n\n"
        "detailed_description:\n" + " ".join(desc) + "\n\n"
        "overall_soundscape:\n" + shot.get("soundscape", "Natural quiet room tone.") + "\n\n"
        "non_diegetic_music:\nN/A"
    )


def build_i2v_shot_workflow(
    sb: dict,
    shot: dict,
    anchor_remote_name: str,
    seeds_remote_map: dict[str, str],
    use_realism_loras: bool = False,
) -> tuple[dict, str]:
    """Build ComfyUI API graph for a single MiniMax-H3 audio-video shot."""
    sid_str = shot_key(shot["id"])
    sid_int = shot_num(shot["id"])
    w, h, fps = sb["width"], sb["height"], sb.get("fps", 24)
    raw_frames = shot.get("frames", 124)
    spoken_lines = [l for l in extract_shot_lines(sb, shot) if l.get("mode", "spoken") == "spoken"]
    has_lines = bool(spoken_lines)
    chars = sb["characters"]

    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8.safetensors", "weight_dtype": "default"}},
        "6": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_32b_heretic_minimax_h3_nvfp4.safetensors", "type": "minimax", "device": "default"}},
        "7": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_fp16.safetensors"}},
        "8": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
        "10": {"class_type": "LoadImage", "inputs": {"image": anchor_remote_name}},
        "22": {"class_type": "BasicScheduler", "inputs": {"model": ["5", 0], "scheduler": "simple", "steps": sb.get("steps", 8), "denoise": 1.0}},
        "23": {"class_type": "MiniMaxH3SigmasTail", "inputs": {"sigmas": ["22", 0], "tail_steps": 2, "strength": 0.5}},
        "24": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
    }
    if use_realism_loras:
        wf["2"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "h3-realism-people-t2v-i2v-r2v.safetensors", "strength_model": 0.75}}
        wf["3"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "lora_name": "minimax-h3-facial-realism-closeup-cp2000.safetensors", "strength_model": 0.50}}
        wf["4"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["3", 0], "lora_name": "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors", "strength_model": 0.75}}
    else:
        wf["4"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors", "strength_model": 0.75}}
    wf["5"] = {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["4", 0], "shift_video": 12.0, "shift_audio": 3.0}}

    speakers: list[str] = []
    for l in spoken_lines:
        if l["speaker"] not in speakers:
            speakers.append(l["speaker"])

    audio_map: dict[str, int] = {}
    r2v_inputs = {
        "clip": ["6", 0],
        "vae": ["7", 0],
        "audio_vae": ["8", 0],
        "width": w,
        "height": h,
        "length": raw_frames,
        "ref_image_size": "max",
        "ref_images.ref_image_0": ["10", 0],
    }

    a_slot = 0
    for spk in speakers:
        vkey = chars[spk].get("voice_key", spk)
        if vkey in seeds_remote_map:
            anid = str(12 + a_slot)
            wf[anid] = {"class_type": "LoadAudio", "inputs": {"audio": seeds_remote_map[vkey]}}
            r2v_inputs[f"ref_audios.ref_audio_{a_slot}"] = [anid, 0]
            a_slot += 1
            audio_map[spk] = a_slot

    r2v_inputs["prompt"] = build_prompt_i2v(sb, shot, audio_map)
    wf["20"] = {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": r2v_inputs}
    wf["21"] = {
        "class_type": "BunnyH3ConditioningBridge",
        "inputs": {
            "conditioning": ["20", 0],
            "adapter": "BUNNY_H3_ActionLogic_Bridge_V2.safetensors",
            "alpha": 0.12 if has_lines else 0.15,
            "magnitude_match": "per_token",
            "enabled": True,
        },
    }
    wf["60"] = {
        "class_type": "MiniMaxH3AddGuide",
        "inputs": {
            "positive": ["21", 0],
            "vae": ["7", 0],
            "latent": ["20", 1],
            "image": ["10", 0],
            "frame_idx": 0,
        },
    }
    seed = int(shot.get("seed", 608000 + sid_int))
    wf["25"] = {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}}
    wf["26"] = {"class_type": "BasicGuider", "inputs": {"model": ["5", 0], "conditioning": ["60", 0]}}
    wf["27"] = {
        "class_type": "SamplerCustomAdvanced",
        "inputs": {
            "noise": ["25", 0],
            "guider": ["26", 0],
            "sampler": ["24", 0],
            "sigmas": ["23", 0],
            "latent_image": ["20", 1],
        },
    }
    wf["30"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["27", 0]}}
    wf["31"] = {"class_type": "VAEDecode", "inputs": {"samples": ["30", 0], "vae": ["7", 0]}}
    wf["32"] = {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["30", 1], "vae": ["8", 0]}}
    wf["34"] = {"class_type": "CreateVideo", "inputs": {"images": ["31", 0], "audio": ["32", 0], "fps": float(fps)}}
    prefix = f"AICinema_{sid_str}_s{seed}"
    wf["35"] = {"class_type": "SaveVideo", "inputs": {"video": ["34", 0], "filename_prefix": prefix, "format": "mp4", "codec": "h264"}}
    return wf, prefix


def build_gpu_voice_workflow(
    anchor_remote_img: str,
    voice_desc: str,
    char_name: str,
    text: str,
    delivery: str,
    lang: str,
    frames: int,
    seed: int,
    voice_seed_remote_wav: str | None = None,
) -> dict:
    """
    Fast 256x256 MiniMax-H3 audio synthesis pass (~12-18s on G4 GPU):
    Synthesizes expressive human voice acting via VAEDecodeAudio (no robotic edge-tts).
    """
    dur = frames / 24.0
    use_ref = bool(voice_seed_remote_wav)
    tag = "[reference generation + audio reference]" if use_ref else "[reference generation]"
    ref_clause = " referenced from <Audio 1>" if use_ref else ""
    audio_def = f"<Audio 1> is the canonical studio voice reference for <Subject 1> ({voice_desc}).\n" if use_ref else ""
    audio_ret = "<Audio 1>: reference - preserve the exact vocal timbre, breathing, and emotion of <Audio 1>.\n" if use_ref else ""

    prompt_text = (
        f"subject_definitions:\n"
        f"<Subject 1> is {char_name}.\n"
        f"{audio_def}\n"
        f"summary:\n"
        f"{tag} Close-mic cinema voiceover and dialogue studio recording for <Subject 1>.\n\n"
        f"retention_analysis:\n"
        f"<Subject 1>: fully_preserved.\n"
        f"{audio_ret}\n"
        f"detailed_description:\n"
        f"Professional cinema dubbing studio recording. [Shot 1] During 00:00.150–00:{dur - 0.25:06.3f}, "
        f"<Subject 1> speaks in {voice_desc}{ref_clause}, {delivery}: "
        f"<d>[{lang}]{text}</d>\n\n"
        f"overall_soundscape:\n"
        f"Clean, quiet studio close-mic vocal recording with zero background music or noise.\n\n"
        f"non_diegetic_music:\nN/A"
    )

    r2v_inputs = {
        "clip": ["6", 0],
        "vae": ["7", 0],
        "audio_vae": ["8", 0],
        "width": 256,
        "height": 256,
        "length": frames,
        "ref_image_size": "max",
        "ref_images.ref_image_0": ["10", 0],
        "prompt": prompt_text,
    }
    wf = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8.safetensors", "weight_dtype": "default"}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors", "strength_model": 0.75}},
        "5": {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["4", 0], "shift_video": 12.0, "shift_audio": 3.0}},
        "6": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen3vl_32b_heretic_minimax_h3_nvfp4.safetensors", "type": "minimax", "device": "default"}},
        "7": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_video_vae_fp16.safetensors"}},
        "8": {"class_type": "VAELoader", "inputs": {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"}},
        "10": {"class_type": "LoadImage", "inputs": {"image": anchor_remote_img}},
        "20": {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": r2v_inputs},
        "21": {
            "class_type": "BunnyH3ConditioningBridge",
            "inputs": {
                "conditioning": ["20", 0],
                "adapter": "BUNNY_H3_ActionLogic_Bridge_V2.safetensors",
                "alpha": 0.12,
                "magnitude_match": "per_token",
                "enabled": True,
            },
        },
        "22": {"class_type": "BasicScheduler", "inputs": {"model": ["5", 0], "scheduler": "simple", "steps": 8, "denoise": 1.0}},
        "23": {"class_type": "MiniMaxH3SigmasTail", "inputs": {"sigmas": ["22", 0], "tail_steps": 2, "strength": 0.5}},
        "24": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "res_multistep"}},
        "25": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "60": {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": ["21", 0], "vae": ["7", 0], "latent": ["20", 1], "image": ["10", 0], "frame_idx": 0}},
        "26": {"class_type": "BasicGuider", "inputs": {"model": ["5", 0], "conditioning": ["60", 0]}},
        "27": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["25", 0], "guider": ["26", 0], "sampler": ["24", 0], "sigmas": ["23", 0], "latent_image": ["20", 1]}},
        "30": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": ["27", 0]}},
        "31": {"class_type": "VAEDecode", "inputs": {"samples": ["30", 0], "vae": ["7", 0]}},
        "32": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["30", 1], "vae": ["8", 0]}},
        "34": {"class_type": "CreateVideo", "inputs": {"images": ["31", 0], "audio": ["32", 0], "fps": 24.0}},
        "35": {"class_type": "SaveVideo", "inputs": {"video": ["34", 0], "filename_prefix": f"GPUVoice_{seed}", "format": "mp4", "codec": "h264"}},
    }
    if use_ref:
        wf["12"] = {"class_type": "LoadAudio", "inputs": {"audio": voice_seed_remote_wav}}
        r2v_inputs["ref_audios.ref_audio_0"] = ["12", 0]
    return wf


def build_ultrasharp_8k_workflow(remote_img: str, label: str) -> dict:
    """Build fast 4x-UltraSharp workflow outputting WebP (~2.5s download over tunnel)."""
    return {
        "1": {"class_type": "LoadImage", "inputs": {"image": remote_img}},
        "2": {"class_type": "UpscaleModelLoader", "inputs": {"model_name": "4x-UltraSharp.pth"}},
        "3": {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["2", 0], "image": ["1", 0]}},
        "4": {
            "class_type": "SaveAnimatedWEBP",
            "inputs": {
                "images": ["3", 0],
                "filename_prefix": f"UltraSharp4x_{label}",
                "fps": 1.0,
                "lossless": False,
                "quality": 95,
                "method": "default",
            },
        },
    }
