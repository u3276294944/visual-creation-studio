#!/usr/bin/env python3
"""
Project scaffolder and storyboard schema validator for AI Cinema Studio Kit.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

KIT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES_DIR = os.path.join(KIT_ROOT, "examples")

REQUIRED_SUBDIRS = [
    "anchors",
    "keyframes",
    "voice_seeds",
    "audio_lines_gpu",
    "segments",
    "gallery_8k",
    "exports",
]


def list_examples() -> list[str]:
    if not os.path.isdir(EXAMPLES_DIR):
        return []
    return sorted(
        d
        for d in os.listdir(EXAMPLES_DIR)
        if os.path.isdir(os.path.join(EXAMPLES_DIR, d))
    )


def init_project(target_dir: str, example: str | None = None) -> None:
    target = os.path.abspath(target_dir)
    for sub in REQUIRED_SUBDIRS:
        os.makedirs(os.path.join(target, sub), exist_ok=True)

    sb_dst = os.path.join(target, "storyboard.json")
    if not os.path.exists(sb_dst):
        chosen = example or "dad_in_phone_9x16"
        sample_src = os.path.join(EXAMPLES_DIR, chosen, "storyboard.sample.json")
        if os.path.exists(sample_src):
            shutil.copy2(sample_src, sb_dst)
            print(f"[OK] Copied {chosen}/storyboard.sample.json -> {sb_dst}")
        else:
            default_sb = {
                "title": os.path.basename(target),
                "slug": os.path.basename(target).lower().replace(" ", "_"),
                "aspect": "9:16",
                "width": 768,
                "height": 1344,
                "fps": 24,
                "global_style": "3D Pixar/Disney theatrical stylized animation, expressive subsurface scattering, vibrant cinematic contrast",
                "characters": {},
                "shots": [],
            }
            with open(sb_dst, "w", encoding="utf-8") as f:
                json.dump(default_sb, f, ensure_ascii=False, indent=2)
            print(f"[OK] Created empty template -> {sb_dst}")

    print(f"[OK] Project initialized at: {target}")


def validate_storyboard(project_dir: str) -> tuple[bool, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    sb_path = os.path.join(project_dir, "storyboard.json")
    if not os.path.exists(sb_path):
        return False, [f"Missing storyboard.json in {project_dir}"], []

    try:
        with open(sb_path, encoding="utf-8") as f:
            sb = json.load(f)
    except Exception as exc:
        return False, [f"Invalid JSON in storyboard.json: {exc}"], []

    w = int(sb.get("width", 0))
    h = int(sb.get("height", 0))
    if w <= 0 or h <= 0 or (w % 16 != 0) or (h % 16 != 0):
        errors.append(f"width ({w}) and height ({h}) must be positive multiples of 16.")

    chars = sb.get("characters", {})
    if not isinstance(chars, dict) or not chars:
        warnings.append("No characters defined in storyboard.characters.")

    shots = sb.get("shots", [])
    if not isinstance(shots, list) or not shots:
        errors.append("storyboard.shots must be a non-empty list.")
        return False, errors, warnings

    seen_ids: set[str] = set()
    for i, shot in enumerate(shots):
        sid = shot.get("id")
        if not sid:
            errors.append(f"Shot index {i} missing 'id'.")
            continue
        if sid in seen_ids:
            errors.append(f"Duplicate shot id: {sid}")
        seen_ids.add(sid)

        frames = int(shot.get("frames", 121))
        if (frames - 5) % 17 != 0:
            warnings.append(
                f"{sid}: frames={frames} does not obey MiniMax-H3 zero-waste law F = 17k + 5 (nearest: {((frames - 5) // 17) * 17 + 5})."
            )

        mode = shot.get("mode", "spoken")
        if mode not in ("spoken", "monologue"):
            errors.append(f"{sid}: mode must be 'spoken' or 'monologue', got '{mode}'.")
        elif mode == "spoken":
            lines = shot.get("spoken_lines") or []
            if not lines:
                warnings.append(f"{sid}: mode='spoken' has empty spoken_lines (character will not speak on camera).")
            for ln in lines:
                cname = ln.get("char")
                if cname and cname not in chars:
                    errors.append(f"{sid}: spoken line references unknown character '{cname}'.")
        elif mode == "monologue":
            if shot.get("spoken_lines"):
                errors.append(
                    f"{sid}: mode='monologue' must NOT contain spoken_lines (characters would move lips on camera)."
                )
            if not (shot.get("monologue_text") or shot.get("subtitle")):
                warnings.append(f"{sid}: mode='monologue' has no monologue_text/subtitle.")

    return len(errors) == 0, errors, warnings


def main() -> None:
    parser = argparse.ArgumentParser(description="Scaffold and validate AI Cinema Studio projects.")
    parser.add_argument("--init", metavar="DIR", help="Initialize a new project directory")
    parser.add_argument("--example", default="dad_in_phone_9x16", help=f"Template example ({', '.join(list_examples())})")
    parser.add_argument("--validate", metavar="DIR", help="Validate storyboard.json in project directory")
    args = parser.parse_args()

    if args.init:
        init_project(args.init, args.example)
        target_to_check = os.path.abspath(args.init)
    elif args.validate:
        target_to_check = os.path.abspath(args.validate)
    else:
        parser.print_help()
        return

    ok, errs, warns = validate_storyboard(target_to_check)
    for w_msg in warns:
        print(f"[WARN] {w_msg}")
    for e_msg in errs:
        print(f"[FAIL] {e_msg}")
    if ok:
        print("[OK] storyboard.json schema validation passed.")
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
