# Credits & Upstream Attribution

`visual-creation-studio` is an orchestration architecture, Agent Skills collection, workflow playbook, and utility toolkit. To keep this repository lightweight, clean, and license-compliant, **third-party open-source upstream projects are NOT vendored into this repository** — instead, they are documented here and fetched on demand via [`scripts/bootstrap-upstream.sh`](scripts/bootstrap-upstream.sh).

## Referenced Open-Source Upstream Projects

| Project / Recipe | Upstream Repository / Author | License / Usage |
| --- | --- | --- |
| 2D Watercolor Animation Base (`skills/2d-mv`, Recipe 21) | [JohnHeibel/ClaudeAnimationBase](https://github.com/JohnHeibel/ClaudeAnimationBase) | MIT License (Copyright John Heibel) — fetched via `bootstrap-upstream.sh --2d-mv` |
| Google Flow MCP Bridge (`workbenches/ai-cinema-workstation`) | [vynnlee/google-flow-mcp](https://github.com/vynnlee/google-flow-mcp) | Upstream open-source MCP bridge — fetched via `bootstrap-upstream.sh --flow-mcp` |
| Google Flow CLI (`workbenches/video-reverse-workbench`) | [ffroliva/gflow-cli](https://github.com/ffroliva/gflow-cli) | External CLI reference |
| Motion Recipes 01–13, 16–18 | [vibe-motion](https://github.com/vibe-motion) (`skills`, `perspective-illusion`, `ruler-progress`, `claude-typer`, `fisheye-motion`, `procedural-fish`, `threejs-earth`, `colorize`, `remotion-code-motion-explainer`) | Referenced in `recipes/01–18` |
| 3D Chladni Particle Network (Recipe 14) | [nolangz/3D-Chladni](https://github.com/nolangz/3D-Chladni) | Referenced in `recipes/14` |
| WeChat 2D Chat Bubbles (Recipe 15) | [sxhzju/wechat-2d](https://github.com/sxhzju/wechat-2d) | Referenced in `recipes/15` |
| Explainer Video Pipeline (Recipe 19) | [Vincentwei1021/anything2explainer](https://github.com/Vincentwei1021/anything2explainer) | Referenced in `recipes/19` |
| Motion Polishing & Curves (Recipe 20) | [Tejashmakwana/motionmaxxing](https://github.com/Tejashmakwana/motionmaxxing) | Referenced in `recipes/20` |
| Blender Procedural SDF Cinema (Recipe 22) | [awesomeguy2323/keep-warm](https://github.com/awesomeguy2323/keep-warm) | Referenced in `recipes/22` |
| Video Reverse-Engineering Methodology | `@leaf_sanren` (Leaf Yeah!) | Workflow methodology credit in `workbenches/video-reverse-workbench/` |
| Core Rendering Engines | [Manim Community](https://github.com/ManimCommunity/manim), [Remotion](https://github.com/remotion-dev/remotion), [Motion Canvas](https://github.com/motion-canvas/motion-canvas), [Three.js](https://github.com/mrdoob/three.js), [Blender](https://www.blender.org/), [p5.js](https://p5js.org/), [p5.brush](https://github.com/acamposuribe/p5.brush), [FFmpeg](https://ffmpeg.org/) | Installed independently under their respective licenses |

## License Scope

- Original scripts, skills (`skills/`), agent templates (`AGENTS.template.md`), workbench glue code (`workbenches/`), and Chinese curated guides (`recipes/`) in this repository are licensed under the **MIT License** (see [`LICENSE`](LICENSE)).
- Any upstream repository cloned via `scripts/bootstrap-upstream.sh` remains governed by its original author's license.
