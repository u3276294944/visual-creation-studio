#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p out
exec .venv/bin/manim render --resolution 1280,720 --fps 24 --media_dir .media \
  -o "$PWD/out/smoke_manim.mp4" test_scene.py SmokeManim
